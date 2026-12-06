from pathlib import Path

import pytest
from docx import Document

from app.services.knowledge.parsing import (
    EmptyDocumentError,
    ExtractionError,
    extract_docx,
    extract_file,
    extract_markdown,
    extract_plain_text,
)


def _pdf_bytes(pages: list[str]) -> bytes:
    objects: dict[int, bytes] = {}
    next_id = 4
    page_ids: list[int] = []
    content_ids: list[int] = []
    for _page in pages:
        page_ids.append(next_id)
        content_ids.append(next_id + 1)
        next_id += 2
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[2] = f"<< /Type /Pages /Count {len(pages)} /Kids [{kids}] >>".encode("latin-1")
    objects[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    for text, page_id, content_id in zip(pages, page_ids, content_ids, strict=True):
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 700 Td ({escaped}) Tj ET".encode("latin-1")
        objects[content_id] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {content_id} 0 R /Resources << /Font << /F1 3 0 R >> >> >>"
        ).encode("latin-1")

    chunks = [b"%PDF-1.4\n"]
    cursor = len(chunks[0])
    offsets = [0]
    blobs: list[bytes] = []
    for number in range(1, max(objects) + 1):
        blob = f"{number} 0 obj\n".encode("latin-1") + objects[number] + b"\nendobj\n"
        offsets.append(cursor)
        cursor += len(blob)
        blobs.append(blob)
    xref = [f"xref\n0 {max(objects) + 1}\n".encode("latin-1"), b"0000000000 65535 f \n"]
    xref.extend(f"{offset:010d} 00000 n \n".encode("latin-1") for offset in offsets[1:])
    trailer = (
        f"trailer << /Size {max(objects) + 1} /Root 1 0 R >>\nstartxref\n{cursor}\n%%EOF\n".encode("latin-1")
    )
    return b"".join(chunks + blobs + xref + [trailer])


def test_pdf_extraction_keeps_page_numbers(tmp_path: Path):
    path = tmp_path / "policy.pdf"
    path.write_bytes(
        _pdf_bytes(
            [
                "Casual leave allowance is 12 days per year.",
                "Hotel ceiling is Rs 5000 per night.",
            ]
        )
    )

    blocks = extract_file(path)

    assert [block.page_number for block in blocks] == [1, 2]
    assert "12 days" in blocks[0].text
    assert "5000" in blocks[1].text


def test_docx_extraction_keeps_heading_sections(tmp_path: Path):
    path = tmp_path / "travel.docx"
    document = Document()
    document.add_heading("Travel", level=1)
    document.add_heading("Lodging", level=2)
    document.add_paragraph("Hotel ceiling is Rs 5000 per night.")
    document.save(path)

    blocks = extract_docx(path)
    lodging = next(block for block in blocks if "5000" in block.text)

    assert lodging.section == "Travel / Lodging"
    assert lodging.page_number is None
    assert any(block.text == "Lodging" and block.section == "Travel / Lodging" for block in blocks)


def test_plain_text_and_markdown_extraction():
    plain = extract_plain_text("First paragraph.\n\nSecond paragraph.")
    assert [block.text for block in plain] == ["First paragraph.", "Second paragraph."]
    assert all(block.section is None and block.page_number is None for block in plain)

    markdown = extract_markdown("# Leave\n\n## Casual leave\n\nThe allowance is 12 days.\n")
    assert markdown[0].section == "Leave"
    casual = next(block for block in markdown if "12 days" in block.text)
    assert casual.section == "Leave / Casual leave"


def test_empty_text_and_markdown_are_rejected():
    with pytest.raises(EmptyDocumentError):
        extract_plain_text("  \n\n  ")
    with pytest.raises(EmptyDocumentError):
        extract_markdown("# \n\n")


def test_corrupt_pdf_fails_extraction(tmp_path: Path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"this is not a pdf")
    with pytest.raises(ExtractionError):
        extract_file(path)
