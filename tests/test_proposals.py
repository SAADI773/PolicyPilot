import io
from uuid import uuid4

from docx import Document
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import Proposal, User
from app.security import hash_password

client = TestClient(app)


def _build_sample_pdf_bytes(text: str) -> bytes:
    """Create a minimal valid single-page PDF containing the given ASCII text."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT\n/F1 12 Tf\n72 720 Td\n({escaped}) Tj\nET\n".encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        (
            f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1")
            + stream
            + b"endstream\nendobj\n"
        ),
        (
            b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
        ),
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_start = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))

    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_start}\n%%EOF\n".encode("latin-1")
    )
    return bytes(pdf)


def _build_sample_docx_bytes(paragraph_text: str) -> bytes:
    doc = Document()
    doc.add_paragraph(paragraph_text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _create_user(email: str, password: str, role: str) -> User:
    db = SessionLocal()
    try:
        user = User(
            email=email,
            password_hash=hash_password(password),
            role=role,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


def _login(email: str, password: str) -> str:
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def _cleanup(proposal_ids: list[str], user_emails: list[str]) -> None:
    db = SessionLocal()
    try:
        if proposal_ids:
            db.query(Proposal).filter(Proposal.id.in_(proposal_ids)).delete(
                synchronize_session=False
            )
        if user_emails:
            db.query(User).filter(User.email.in_(user_emails)).delete(
                synchronize_session=False
            )
        db.commit()
    finally:
        db.close()


def test_proposals_create_upload_validation_and_permissions():
    rev_a_email = f"prop_reva_{uuid4().hex[:10]}@example.com"
    rev_b_email = f"prop_revb_{uuid4().hex[:10]}@example.com"
    admin_email = f"prop_adm_{uuid4().hex[:10]}@example.com"
    password = "StrongPassword123!"

    created_proposal_ids: list[str] = []

    try:
        _create_user(rev_a_email, password, role="reviewer")
        _create_user(rev_b_email, password, role="reviewer")
        _create_user(admin_email, password, role="admin")

        rev_a_headers = {"Authorization": f"Bearer {_login(rev_a_email, password)}"}
        rev_b_headers = {"Authorization": f"Bearer {_login(rev_b_email, password)}"}
        admin_headers = {"Authorization": f"Bearer {_login(admin_email, password)}"}

        # 1. Unauthenticated requests return 401
        assert client.get("/proposals").status_code == 401
        assert (
            client.post(
                "/proposals",
                json={"title": "No Auth", "raw_text": "Should fail"},
            ).status_code
            == 401
        )

        # 2. Direct text proposal creation
        text_res = client.post(
            "/proposals",
            headers=rev_a_headers,
            json={
                "title": "Cloud Migration Proposal",
                "raw_text": "We will store analytics logs in an encrypted S3 bucket.",
            },
        )
        assert text_res.status_code == 201
        text_data = text_res.json()
        created_proposal_ids.append(text_data["id"])
        assert text_data["title"] == "Cloud Migration Proposal"
        assert text_data["source_filename"] is None
        assert text_data["structured_data"]["source_type"] == "text"

        # 3. Upload .txt, .md, .docx, and .pdf documents
        txt_res = client.post(
            "/proposals/upload",
            headers=rev_a_headers,
            data={"title": "TXT Vendor Proposal"},
            files={"file": ("vendor.txt", b"Plain text vendor data handling.", "text/plain")},
        )
        assert txt_res.status_code == 201
        created_proposal_ids.append(txt_res.json()["id"])
        assert txt_res.json()["source_filename"] == "vendor.txt"
        assert "Plain text vendor data handling." in txt_res.json()["raw_text"]

        md_res = client.post(
            "/proposals/upload",
            headers=rev_a_headers,
            files={"file": ("architecture.md", b"# Plan\nUses TLS 1.3 everywhere.", "text/markdown")},
        )
        assert md_res.status_code == 201
        created_proposal_ids.append(md_res.json()["id"])
        assert md_res.json()["title"] == "architecture"
        assert "Uses TLS 1.3 everywhere." in md_res.json()["raw_text"]

        docx_bytes = _build_sample_docx_bytes("DOCX proposal requires MFA for all admins.")
        docx_res = client.post(
            "/proposals/upload",
            headers=rev_a_headers,
            files={
                "file": (
                    "security_plan.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        assert docx_res.status_code == 201
        created_proposal_ids.append(docx_res.json()["id"])
        assert "MFA for all admins" in docx_res.json()["raw_text"]

        pdf_bytes = _build_sample_pdf_bytes("PDF proposal enforces AES-256 encryption.")
        pdf_res = client.post(
            "/proposals/upload",
            headers=rev_a_headers,
            files={"file": ("compliance_brief.pdf", pdf_bytes, "application/pdf")},
        )
        assert pdf_res.status_code == 201
        created_proposal_ids.append(pdf_res.json()["id"])
        assert "AES-256 encryption" in pdf_res.json()["raw_text"]

        # Reviewer B creates one proposal
        rev_b_res = client.post(
            "/proposals",
            headers=rev_b_headers,
            json={"title": "Reviewer B Proposal", "raw_text": "Separate reviewer work."},
        )
        assert rev_b_res.status_code == 201
        rev_b_prop_id = rev_b_res.json()["id"]
        created_proposal_ids.append(rev_b_prop_id)

        # 4. File validation checks
        bad_ext = client.post(
            "/proposals/upload",
            headers=rev_a_headers,
            files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        )
        assert bad_ext.status_code == 400

        empty_file = client.post(
            "/proposals/upload",
            headers=rev_a_headers,
            files={"file": ("empty.txt", b"", "text/plain")},
        )
        assert empty_file.status_code == 400

        blank_file = client.post(
            "/proposals/upload",
            headers=rev_a_headers,
            files={"file": ("blank.md", b"   \n\t  ", "text/markdown")},
        )
        assert blank_file.status_code == 400

        oversized = client.post(
            "/proposals/upload",
            headers=rev_a_headers,
            files={"file": ("huge.txt", b"a" * (5 * 1024 * 1024 + 1), "text/plain")},
        )
        assert oversized.status_code == 413

        blank_json = client.post(
            "/proposals",
            headers=rev_a_headers,
            json={"title": "   ", "raw_text": "Valid body"},
        )
        assert blank_json.status_code == 422

        # 5. Ownership and admin visibility checks
        rev_a_list = client.get("/proposals", headers=rev_a_headers)
        assert rev_a_list.status_code == 200
        rev_a_ids = {p["id"] for p in rev_a_list.json()}
        assert text_data["id"] in rev_a_ids
        assert rev_b_prop_id not in rev_a_ids

        # Reviewer B cannot view Reviewer A's proposal (403)
        assert (
            client.get(f"/proposals/{text_data['id']}", headers=rev_b_headers).status_code
            == 403
        )

        # Admin can list and view all proposals
        admin_list = client.get("/proposals", headers=admin_headers)
        assert admin_list.status_code == 200
        admin_ids = {p["id"] for p in admin_list.json()}
        assert text_data["id"] in admin_ids
        assert rev_b_prop_id in admin_ids

        assert (
            client.get(f"/proposals/{text_data['id']}", headers=admin_headers).status_code
            == 200
        )

        # Verify database persistence directly
        db = SessionLocal()
        try:
            persisted = db.query(Proposal).filter(Proposal.id == pdf_res.json()["id"]).first()
            assert persisted is not None
            assert persisted.source_filename == "compliance_brief.pdf"
            assert "AES-256 encryption" in (persisted.raw_text or "")
        finally:
            db.close()
    finally:
        _cleanup(created_proposal_ids, [rev_a_email, rev_b_email, admin_email])
