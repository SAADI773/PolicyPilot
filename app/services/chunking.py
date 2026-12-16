from dataclasses import dataclass
import re

SECTION_HEADING_PATTERN = re.compile(
    r"^(?:#{1,6}\s+(.+)|(?:section|article|clause|rule)\s+[\w.\-]+(?:\s*[:\-–]\s*.+)?)$",
    re.IGNORECASE,
)


@dataclass
class ChunkData:
    chunk_index: int
    section_ref: str | None
    content: str


def _split_long_paragraph(paragraph: str, max_chars: int) -> list[str]:
    """Split a single long paragraph into pieces of at most max_chars."""
    if len(paragraph) <= max_chars:
        return [paragraph]

    sentences = re.split(r"(?<=[.!?])\s+", paragraph)
    parts: list[str] = []
    current = ""

    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                parts.append(current)
                current = ""
            words = sentence.split()
            word_buf = ""
            for word in words:
                if len(word) > max_chars:
                    if word_buf:
                        parts.append(word_buf)
                        word_buf = ""
                    for i in range(0, len(word), max_chars):
                        parts.append(word[i : i + max_chars])
                elif not word_buf:
                    word_buf = word
                elif len(word_buf) + 1 + len(word) <= max_chars:
                    word_buf = f"{word_buf} {word}"
                else:
                    parts.append(word_buf)
                    word_buf = word
            if word_buf:
                parts.append(word_buf)
        elif not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= max_chars:
            current = f"{current} {sentence}"
        else:
            parts.append(current)
            current = sentence

    if current:
        parts.append(current)

    return parts


def split_policy_text(text: str, max_chars: int = 800) -> list[ChunkData]:
    """Split policy text into ordered, manageable chunks with optional section refs."""
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("Policy content cannot be empty")
    if max_chars < 100:
        raise ValueError("max_chars must be at least 100")

    raw_blocks = [b.strip() for b in re.split(r"\n\s*\n", cleaned) if b.strip()]
    chunks: list[ChunkData] = []
    current_section: str | None = None
    buffer = ""
    buffer_section: str | None = None

    def flush_buffer() -> None:
        nonlocal buffer, buffer_section
        if buffer:
            chunks.append(
                ChunkData(
                    chunk_index=len(chunks),
                    section_ref=buffer_section,
                    content=buffer,
                )
            )
            buffer = ""

    for block in raw_blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        first_line = lines[0]
        heading_match = SECTION_HEADING_PATTERN.match(first_line)

        if heading_match:
            flush_buffer()
            heading_text = (heading_match.group(1) or first_line).strip()
            current_section = heading_text[:100]
            remaining = "\n".join(lines[1:]).strip()
            if not remaining:
                continue
            block_text = remaining
        else:
            block_text = "\n".join(lines)

        for piece in _split_long_paragraph(block_text, max_chars):
            if not buffer:
                buffer = piece
                buffer_section = current_section
            elif buffer_section == current_section and len(buffer) + 2 + len(piece) <= max_chars:
                buffer = f"{buffer}\n\n{piece}"
            else:
                flush_buffer()
                buffer = piece
                buffer_section = current_section

    flush_buffer()

    if not chunks:
        # Fallback if input only contained headings
        chunks.append(
            ChunkData(
                chunk_index=0,
                section_ref=current_section,
                content=cleaned[:max_chars],
            )
        )

    return chunks
