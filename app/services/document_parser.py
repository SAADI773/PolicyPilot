from dataclasses import dataclass
import io
from pathlib import Path

ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


class DocumentValidationError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass
class ParsedDocument:
    filename: str
    extension: str
    text: str
    size_bytes: int
    char_count: int
    word_count: int


def _extract_txt_or_md(data: bytes) -> str:
    if b"\x00" in data:
        raise DocumentValidationError(
            "Text file appears to contain binary data", status_code=400
        )
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1", errors="replace")


def _extract_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise DocumentValidationError(
            "PDF parsing library is not installed", status_code=500
        ) from exc

    try:
        reader = PdfReader(io.BytesIO(data))
        pages_text = []
        for page in reader.pages:
            page_text = page.extract_text() or ""
            if page_text.strip():
                pages_text.append(page_text.strip())
        return "\n\n".join(pages_text)
    except Exception as exc:
        raise DocumentValidationError(
            "Failed to read text from uploaded PDF file", status_code=400
        ) from exc


def _extract_docx(data: bytes) -> str:
    try:
        from docx import Document
    except ImportError as exc:
        raise DocumentValidationError(
            "DOCX parsing library is not installed", status_code=500
        ) from exc

    try:
        doc = Document(io.BytesIO(data))
        parts: list[str] = [
            p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()
        ]
        for table in doc.tables:
            for row in table.rows:
                row_cells = [
                    cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()
                ]
                if row_cells:
                    parts.append(" | ".join(row_cells))
        return "\n".join(parts)
    except Exception as exc:
        raise DocumentValidationError(
            "Failed to read text from uploaded DOCX file", status_code=400
        ) from exc


def parse_uploaded_document(filename: str | None, data: bytes) -> ParsedDocument:
    """Validate an uploaded document and extract readable text."""
    if not filename or not filename.strip():
        raise DocumentValidationError("Filename is required", status_code=400)

    safe_name = Path(filename.strip()).name[:255]
    extension = Path(safe_name).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise DocumentValidationError(
            f"Unsupported file type '{extension or 'none'}'. Allowed types: {allowed}",
            status_code=400,
        )

    size_bytes = len(data)
    if size_bytes == 0:
        raise DocumentValidationError("Uploaded file is empty", status_code=400)

    if size_bytes > MAX_UPLOAD_BYTES:
        max_mb = MAX_UPLOAD_BYTES // (1024 * 1024)
        raise DocumentValidationError(
            f"Uploaded file exceeds maximum allowed size of {max_mb} MB",
            status_code=413,
        )

    if extension in {".txt", ".md"}:
        raw_text = _extract_txt_or_md(data)
    elif extension == ".pdf":
        raw_text = _extract_pdf(data)
    else:
        raw_text = _extract_docx(data)

    cleaned_text = raw_text.strip()
    if not cleaned_text:
        raise DocumentValidationError(
            "Uploaded document contains no readable text", status_code=400
        )

    return ParsedDocument(
        filename=safe_name,
        extension=extension,
        text=cleaned_text,
        size_bytes=size_bytes,
        char_count=len(cleaned_text),
        word_count=len(cleaned_text.split()),
    )
