import re
from dataclasses import dataclass
from pathlib import Path


class DocumentTextError(Exception):
    """A document could not be turned into text."""


class EmptyDocumentError(DocumentTextError):
    """The file opened, but it contains no extractable text."""


class ExtractionError(DocumentTextError):
    """The file could not be parsed."""


@dataclass(frozen=True)
class ExtractedBlock:
    text: str
    section: str | None
    page_number: int | None


def extract_file(path: Path) -> list[ExtractedBlock]:
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            blocks = extract_pdf(path)
        elif suffix == ".docx":
            blocks = extract_docx(path)
        elif suffix == ".txt":
            blocks = extract_plain_text(path.read_text(encoding="utf-8"))
        elif suffix in {".md", ".markdown"}:
            blocks = extract_markdown(path.read_text(encoding="utf-8"))
        else:
            raise ExtractionError("Unsupported file type.")
    except DocumentTextError:
        raise
    except UnicodeDecodeError as exc:
        raise ExtractionError("The text file is not valid UTF-8.") from exc
    except Exception as exc:
        raise ExtractionError("The document could not be read.") from exc

    if not any(block.text.strip() for block in blocks):
        raise EmptyDocumentError("Document has no extractable text.")
    return blocks


def extract_plain_text(text: str) -> list[ExtractedBlock]:
    paragraphs = _paragraphs(text)
    if not paragraphs:
        raise EmptyDocumentError("Document has no extractable text.")
    return [ExtractedBlock(paragraph, None, None) for paragraph in paragraphs]


def extract_markdown(text: str) -> list[ExtractedBlock]:
    heading_stack: list[str] = []
    paragraph: list[str] = []
    blocks: list[ExtractedBlock] = []

    def section_name() -> str | None:
        return " / ".join(heading_stack) or None

    def flush() -> None:
        if not paragraph:
            return
        body = " ".join(paragraph).strip()
        paragraph.clear()
        if body:
            blocks.append(ExtractedBlock(body, section_name(), None))

    for line in text.splitlines():
        heading = re.match(r"^(#{1,6})\s+(.*?)\s*$", line)
        if heading:
            flush()
            level = len(heading.group(1))
            title = heading.group(2).strip()
            if not title:
                continue
            del heading_stack[level - 1 :]
            heading_stack.append(title)
            blocks.append(ExtractedBlock(title, section_name(), None))
            continue
        if not line.strip():
            flush()
            continue
        paragraph.append(line.strip())
    flush()
    if not blocks:
        raise EmptyDocumentError("Document has no extractable text.")
    return blocks


def extract_pdf(path: Path) -> list[ExtractedBlock]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    if getattr(reader, "is_encrypted", False):
        raise ExtractionError("Encrypted PDF files are not supported.")
    blocks: list[ExtractedBlock] = []
    for index, page in enumerate(reader.pages, start=1):
        raw = page.extract_text() or ""
        for paragraph in _paragraphs(raw):
            blocks.append(ExtractedBlock(paragraph, None, index))
    if not blocks:
        raise EmptyDocumentError("Document has no extractable text.")
    return blocks


def extract_docx(path: Path) -> list[ExtractedBlock]:
    from docx import Document

    document = Document(str(path))
    heading_stack: list[tuple[int, str]] = []
    blocks: list[ExtractedBlock] = []

    def section_name() -> str | None:
        return " / ".join(title for _, title in heading_stack) or None

    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style_name = paragraph.style.name if paragraph.style is not None else ""
        level = _heading_level(style_name)
        if level is not None:
            heading_stack = [item for item in heading_stack if item[0] < level]
            heading_stack.append((level, text))
        blocks.append(ExtractedBlock(text, section_name(), None))

    for table in document.tables:
        for row in table.rows:
            cells: list[str] = []
            for cell in row.cells:
                value = " ".join(cell.text.split())
                if value and value not in cells:
                    cells.append(value)
            if cells:
                blocks.append(ExtractedBlock(" | ".join(cells), section_name(), None))

    if not blocks:
        raise EmptyDocumentError("Document has no extractable text.")
    return blocks


def _heading_level(style_name: str) -> int | None:
    if style_name == "Title":
        return 1
    match = re.fullmatch(r"Heading ([1-6])", style_name)
    if match is None:
        return None
    return int(match.group(1))


def _paragraphs(text: str) -> list[str]:
    paragraphs: list[str] = []
    for part in re.split(r"\n\s*\n", text):
        lines = [line.strip() for line in part.splitlines() if line.strip()]
        if lines:
            paragraphs.append(" ".join(lines))
    return paragraphs
