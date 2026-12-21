from __future__ import annotations

import unittest

from app.services.context_formatter import build_rag_context, format_document_context


def _sample_doc(
    doc_id: str = "so-1001",
    *,
    title: str = "Python TypeError unsupported operand",
    error_message: str | None = "TypeError: unsupported operand type(s) for +: 'int' and 'str'",
    solution: str = "Convert the string to an integer using int(value) before adding.",
    code_example: str | None = "total = 5 + int('10')",
    description: str = "I tried adding an int and str in Python and got a TypeError.",
    language: str | None = "python",
    source_url: str = "https://stackoverflow.com/questions/1001",
) -> dict:
    return {
        "doc_id": doc_id,
        "title": title,
        "error_message": error_message,
        "solution": solution,
        "code_example": code_example,
        "description": description,
        "language": language,
        "source_url": source_url,
    }


class ContextFormatterTests(unittest.TestCase):
    def test_empty_documents_returns_empty_context(self):
        ctx = build_rag_context([])
        self.assertEqual(ctx.context_text, "")
        self.assertEqual(ctx.sources, [])
        self.assertEqual(ctx.total_chars, 0)
        self.assertEqual(ctx.estimated_tokens, 0)
        self.assertFalse(ctx.truncated)

    def test_formats_single_document_with_citation_header_and_code_fence(self):
        doc = _sample_doc()
        ctx = build_rag_context([doc])
        self.assertEqual(len(ctx.sources), 1)
        src = ctx.sources[0]
        self.assertEqual(src.index, 1)
        self.assertEqual(src.doc_id, "so-1001")
        self.assertIn("[Source 1] Python TypeError unsupported operand", ctx.context_text)
        self.assertIn("Language: python | URL: https://stackoverflow.com/questions/1001", ctx.context_text)
        self.assertIn("Error: TypeError: unsupported operand", ctx.context_text)
        self.assertIn("Solution:\nConvert the string to an integer", ctx.context_text)
        self.assertIn("```python\ntotal = 5 + int('10')\n```", ctx.context_text)
        self.assertGreater(ctx.estimated_tokens, 0)
        self.assertFalse(ctx.truncated)

    def test_prioritizes_solution_and_code_when_trimmed(self):
        doc = _sample_doc(
            description="Verbose background prose. " * 200,
            solution="Use int(x) to parse the input string safely.",
            code_example="x = int(raw_input)",
        )
        source, truncated = format_document_context(doc, index=1, max_doc_chars=450)
        self.assertTrue(truncated)
        self.assertLessEqual(len(source.formatted_text), 450)
        self.assertIn("Use int(x)", source.formatted_text)
        self.assertIn("x = int(raw_input)", source.formatted_text)

    def test_deduplicates_and_respects_max_docs_and_total_budget(self):
        docs = [
            _sample_doc("so-1", title="First error"),
            _sample_doc("so-1", title="Duplicate first error"),
            _sample_doc("so-2", title="Second error", solution="Check null reference. " * 40),
            _sample_doc("so-3", title="Third error", solution="Restart worker pool. " * 40),
        ]
        ctx = build_rag_context(docs, max_docs=2, max_total_chars=700, max_doc_chars=500)
        self.assertEqual([s.doc_id for s in ctx.sources], ["so-1", "so-2"])
        self.assertEqual([s.index for s in ctx.sources], [1, 2])
        self.assertLessEqual(ctx.total_chars, 700)
        self.assertTrue(ctx.truncated)
