import re
from dataclasses import dataclass

from app.services.knowledge.parsing import ExtractedBlock

_TOKEN = re.compile(r"\w+|[^\w\s]", re.UNICODE)
_PUNCTUATION = re.compile(r"[^\w\s]", re.UNICODE)


@dataclass
class ChunkDraft:
    content: str
    section: str | None
    page_number: int | None
    token_count: int
    chunk_index: int


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text)


def count_tokens(text: str) -> int:
    return len(tokenize(text))


def detokenize(tokens: list[str]) -> str:
    if not tokens:
        return ""
    text = tokens[0]
    for token in tokens[1:]:
        if _PUNCTUATION.fullmatch(token):
            text += token
        else:
            text += " " + token
    return text


def chunk_blocks(
    blocks: list[ExtractedBlock],
    *,
    chunk_size_tokens: int,
    chunk_overlap_tokens: int,
) -> list[ChunkDraft]:
    """Split extracted blocks into citation-sized chunks.

    Headings and pages stay apart: overlap is applied only inside one section
    and one page. Paragraphs are packed whole until the token budget is full.
    A paragraph that is larger than the budget is split into a token window.
    """
    if chunk_size_tokens < 1:
        raise ValueError("Chunk size must be at least 1 token.")
    if chunk_overlap_tokens < 0 or chunk_overlap_tokens >= chunk_size_tokens:
        raise ValueError("Chunk overlap must be smaller than the chunk size.")

    drafts: list[ChunkDraft] = []
    for (section, page_number), paragraphs in _groups(blocks):
        for content, token_count in _pack(paragraphs, chunk_size_tokens, chunk_overlap_tokens):
            drafts.append(
                ChunkDraft(
                    content=content,
                    section=section,
                    page_number=page_number,
                    token_count=token_count,
                    chunk_index=len(drafts),
                )
            )
    return drafts


def _groups(blocks: list[ExtractedBlock]) -> list[tuple[tuple[str | None, int | None], list[str]]]:
    groups: list[tuple[tuple[str | None, int | None], list[str]]] = []
    for block in blocks:
        text = block.text.strip()
        if not text:
            continue
        key = (block.section, block.page_number)
        if not groups or groups[-1][0] != key:
            groups.append((key, []))
        groups[-1][1].append(text)
    return groups


def _pack(paragraphs: list[str], chunk_size: int, overlap: int) -> list[tuple[str, int]]:
    chunks: list[tuple[str, int]] = []
    current: list[str] = []
    current_tokens = 0

    def emit() -> str:
        nonlocal current, current_tokens
        text = "\n\n".join(part for part in current if part).strip()
        current = []
        current_tokens = 0
        if not text:
            return ""
        chunks.append((text, count_tokens(text)))
        return text

    for paragraph in paragraphs:
        piece_tokens = count_tokens(paragraph)
        if piece_tokens > chunk_size:
            emit()
            chunks.extend(_windows(paragraph, chunk_size, overlap))
            continue
        if current and current_tokens + piece_tokens > chunk_size:
            previous = emit()
            if previous and overlap:
                prefix = _tail(previous, overlap)
                prefix_tokens = count_tokens(prefix)
                if prefix and prefix_tokens + piece_tokens <= chunk_size:
                    current = [prefix]
                    current_tokens = prefix_tokens
        current.append(paragraph)
        current_tokens += piece_tokens
    emit()
    return chunks


def _windows(text: str, chunk_size: int, overlap: int) -> list[tuple[str, int]]:
    tokens = tokenize(text)
    if not tokens:
        return []
    step = max(chunk_size - overlap, 1)
    windows: list[tuple[str, int]] = []
    start = 0
    while start < len(tokens):
        window = tokens[start : start + chunk_size]
        windows.append((detokenize(window), len(window)))
        if start + chunk_size >= len(tokens):
            break
        start += step
    return windows


def _tail(text: str, count: int) -> str:
    tokens = tokenize(text)
    if count <= 0 or not tokens:
        return ""
    return detokenize(tokens[-count:])
