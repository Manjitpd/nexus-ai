from app.services.knowledge.chunking import chunk_blocks, count_tokens, tokenize
from app.services.knowledge.parsing import ExtractedBlock


def _paragraph(words: int, label: str) -> str:
    return " ".join(f"{label}{index}" for index in range(words))


def test_chunks_respect_size_overlap_and_section_boundaries():
    blocks = [
        ExtractedBlock("Casual leave", "Leave / Casual", None),
        ExtractedBlock(_paragraph(25, "casual"), "Leave / Casual", None),
        ExtractedBlock(_paragraph(25, "notice"), "Leave / Casual", None),
        ExtractedBlock("Lock the workstation.", "IT / Accounts", None),
        ExtractedBlock("Page one fact.", None, 1),
        ExtractedBlock("Page two fact.", None, 2),
    ]

    chunks = chunk_blocks(blocks, chunk_size_tokens=40, chunk_overlap_tokens=10)

    assert chunks
    assert all(chunk.token_count <= 40 for chunk in chunks)
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))

    casual = [chunk for chunk in chunks if chunk.section == "Leave / Casual"]
    assert len(casual) >= 2
    assert tokenize(casual[1].content)[:10] == tokenize(casual[0].content)[-10:]
    assert all(chunk.section != "IT / Accounts" or count_tokens(chunk.content) < 10 for chunk in chunks)
    assert {chunk.page_number for chunk in chunks if chunk.section is None} == {1, 2}
    assert all(chunk.page_number != 2 or "Page one" not in chunk.content for chunk in chunks)
