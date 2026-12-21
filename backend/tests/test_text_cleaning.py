from __future__ import annotations

import unittest

from app.crawler.extract import extract_document
from app.utils.text import html_to_text


class HtmlToTextTests(unittest.TestCase):
    def test_code_that_looks_like_html_is_kept(self):
        html = ("<p>Include <code>&lt;vector&gt;</code> or use <b>this</b>:</p>"
                "<pre><code>#include &lt;vector&gt;\nstd::vector&lt;int&gt; v;\n</code></pre>")
        text = html_to_text(html)
        self.assertIn("Include `<vector>` or use this", text.replace("  ", " "))
        self.assertIn("```\n#include <vector>\nstd::vector<int> v;\n```", text)

    def test_code_keeps_its_indentation_and_blank_lines(self):
        code = "def f():\n    if x:\n        return 1\n\n\n    return 2"
        self.assertEqual(html_to_text(f"<pre><code>{code}\n</code></pre>"), f"```\n{code}\n```")

    def test_prose_is_still_cleaned(self):
        self.assertEqual(html_to_text("<p>a &amp;  b</p><script>x()</script><p>a &lt; b</p>").split(), ["a", "&", "b", "a", "<", "b"])


class AnswerChoiceTests(unittest.TestCase):
    def choose(self, accepted_score):
        body = "<p>This is the {} answer, long enough to keep.</p>"
        question = {"question_id": 1, "title": "KeyError in a dictionary", "tags": ["python"],
                    "body": "<p>I get a KeyError from my dictionary.</p>"}
        return extract_document(question, [
            {"score": accepted_score, "is_accepted": True, "body": body.format("accepted")},
            {"score": 90, "body": body.format("popular")}]).solution

    def test_accepted_answer_wins_unless_voted_below_zero(self):
        self.assertIn("accepted", self.choose(0))
        self.assertIn("popular", self.choose(-18))


if __name__ == "__main__":
    unittest.main()
