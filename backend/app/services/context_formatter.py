"""Context extraction and formatting for RAG prompts (ESSE-8).

Turns raw retrieved Stack Overflow documents into clean, token-budgeted
[Source X] blocks that prioritize error messages, accepted solutions, and
code examples over verbose question prose.
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_TRAILING_WS_RE = re.compile(r"[ \t]+$", re.MULTILINE)


@dataclass(frozen=True)
class ContextSource:
    """Single formatted document block with citation metadata."""

    index: int
    doc_id: str
    title: str
    source_url: str
    language: str | None
    error_message: str | None
    formatted_text: str


@dataclass(frozen=True)
class FormattedContext:
    """Complete RAG context ready to inject into an LLM prompt."""

    context_text: str
    sources: list[ContextSource]
    total_chars: int
    estimated_tokens: int
    truncated: bool


def _clean_text(value: str | None) -> str:
    if not value:
        return ""
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    text = _TRAILING_WS_RE.sub("", text)
    text = _MULTI_NEWLINE_RE.sub("\n\n", text)
    return text.strip()


def _truncate(text: str, limit: int) -> tuple[str, bool]:
    if limit <= 0:
        return "", bool(text)
    if len(text) <= limit:
        return text, False
    if limit <= 3:
        return text[:limit], True
    cut = text[: limit - 3].rstrip()
    return f"{cut}...", True


def format_document_context(
    doc: Mapping[str, Any],
    *,
    index: int,
    max_doc_chars: int = 2400,
) -> tuple[ContextSource, bool]:
    """Format one retrieved document into a [Source X] context block.

    Prioritizes title, error_message, solution, and code_example before
    allocating remaining character budget to the question description.
    """
    doc_id = str(doc.get("doc_id") or f"doc-{index}")
    title = _clean_text(doc.get("title")) or "Untitled"
    source_url = _clean_text(doc.get("source_url"))
    language = _clean_text(doc.get("language")) or None
    error_message = _clean_text(doc.get("error_message")) or None
    solution = _clean_text(doc.get("solution"))
    code_example = _clean_text(doc.get("code_example"))
    description = _clean_text(doc.get("description"))

    header_lines = [f"[Source {index}] {title}"]
    meta_parts = []
    if language:
        meta_parts.append(f"Language: {language}")
    if source_url:
        meta_parts.append(f"URL: {source_url}")
    if meta_parts:
        header_lines.append(" | ".join(meta_parts))
    if error_message:
        err_trimmed, _ = _truncate(error_message, 300)
        header_lines.append(f"Error: {err_trimmed}")

    header = "\n".join(header_lines)
    truncated = False

    # Reserve space for header and keep priority order: solution -> code -> description.
    remaining = max(max_doc_chars - len(header) - 2, 0)
    body_sections: list[str] = []

    if solution and remaining > 40:
        sol_budget = min(len(solution), int(remaining * 0.65)) if code_example else remaining
        sol_text, sol_cut = _truncate(solution, max(sol_budget, 120 if remaining >= 120 else remaining))
        if sol_text:
            section = f"Solution:\n{sol_text}"
            body_sections.append(section)
            remaining = max(remaining - len(section) - 2, 0)
            truncated = truncated or sol_cut

    if code_example and remaining > 60:
        fence_lang = language or ""
        overhead = len(f"Code Example:\n```{fence_lang}\n\n```")
        code_budget = max(remaining - overhead, 0)
        if code_budget > 20:
            code_text, code_cut = _truncate(code_example, code_budget)
            section = f"Code Example:\n```{fence_lang}\n{code_text}\n```"
            body_sections.append(section)
            remaining = max(remaining - len(section) - 2, 0)
            truncated = truncated or code_cut

    if description and remaining > 80:
        desc_budget = max(remaining - len("Question Summary:\n"), 0)
        desc_text, desc_cut = _truncate(description, desc_budget)
        if desc_text:
            body_sections.append(f"Question Summary:\n{desc_text}")
            truncated = truncated or desc_cut
    elif description and remaining <= 80:
        truncated = True

    parts = [header] + body_sections
    formatted_text = "\n\n".join(parts)
    if len(formatted_text) > max_doc_chars:
        formatted_text, hard_cut = _truncate(formatted_text, max_doc_chars)
        truncated = truncated or hard_cut

    source = ContextSource(
        index=index,
        doc_id=doc_id,
        title=title,
        source_url=source_url,
        language=language,
        error_message=error_message,
        formatted_text=formatted_text,
    )
    return source, truncated


def build_rag_context(
    documents: Sequence[Mapping[str, Any]],
    *,
    max_docs: int = 5,
    max_total_chars: int = 8000,
    max_doc_chars: int = 2400,
) -> FormattedContext:
    """Build a bounded multi-document RAG context from retrieved documents."""
    if max_docs <= 0 or max_total_chars <= 0 or not documents:
        return FormattedContext(
            context_text="",
            sources=[],
            total_chars=0,
            estimated_tokens=0,
            truncated=bool(documents),
        )

    sources: list[ContextSource] = []
    blocks: list[str] = []
    seen_ids: set[str] = set()
    used_chars = 0
    truncated = False

    for doc in documents:
        doc_id = str(doc.get("doc_id") or "")
        if doc_id and doc_id in seen_ids:
            continue
        if doc_id:
            seen_ids.add(doc_id)

        if len(sources) >= max_docs:
            truncated = True
            break

        separator_len = 2 if blocks else 0
        remaining_total = max_total_chars - used_chars - separator_len
        if remaining_total < 200:
            truncated = True
            break

        doc_budget = min(max_doc_chars, remaining_total)
        source, doc_truncated = format_document_context(
            doc,
            index=len(sources) + 1,
            max_doc_chars=doc_budget,
        )
        sources.append(source)
        blocks.append(source.formatted_text)
        used_chars += separator_len + len(source.formatted_text)
        truncated = truncated or doc_truncated

    context_text = "\n\n".join(blocks)
    total_chars = len(context_text)
    estimated_tokens = math.ceil(total_chars / 4) if total_chars else 0

    return FormattedContext(
        context_text=context_text,
        sources=sources,
        total_chars=total_chars,
        estimated_tokens=estimated_tokens,
        truncated=truncated,
    )
