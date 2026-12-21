"""Offline tests for the web crawler, page extraction, dedup and link graph."""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

from app.crawler.extract import deduplicate
from app.crawler.web_crawler import SITES, PoliteFetcher, SiteConfig, crawl_site, normalize_url
from app.crawler.web_extract import build_link_graph, content_graph, graph_report, page_to_document
from app.models.document import Document

BASE = "https://example.org"
SITE = SiteConfig(name="test", seed=f"{BASE}/errors", host="example.org",
                  listing_re=re.compile(r"/errors"), document_re=re.compile(r"/errors/\w+"),
                  license="test")


def page(body: str) -> str:
    return f"<html><body><nav><a href='/errors/nav'>nav</a></nav><main>{body}</main></body></html>"


class FakeWeb:
    def __init__(self, pages: dict[str, tuple[int, str, dict]]):
        self.pages, self.requests = pages, []

    def __call__(self, url: str) -> tuple[int, str, dict]:
        self.requests.append(url)
        return self.pages.get(url, (404, "", {}))


class CrawlerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.sleeps: list[float] = []

    def fetcher(self, web: FakeWeb, **kwargs) -> PoliteFetcher:
        root = Path(self.tmp.name)
        return PoliteFetcher(delay=1.5, cache_dir=root / "html", robots_dir=root / "robots",
                             transport=web, sleep=self.sleeps.append, **kwargs)

    def web(self, robots: str = "User-agent: *\n") -> FakeWeb:
        return FakeWeb({
            f"{BASE}/robots.txt": (200, robots, {}),
            f"{BASE}/errors": (200, page("<a href='/errors/a'>A</a><a href='/errors/b/'>B</a>"
                                         "<a href='/errors/copy'>C</a><a href='https://other.org/x'>out</a>"), {}),
            f"{BASE}/errors/a": (200, page("Page A <a href='/errors/b#top'>B</a>"), {}),
            f"{BASE}/errors/b": (200, page("Page B"), {}),
            f"{BASE}/errors/copy": (200, page("Page  b"), {}),
        })

    def test_normalize_url(self):
        for href, expected in {
            "b#top": f"{BASE}/errors/b", "/errors/b/": f"{BASE}/errors/b",
            "HTTPS://EXAMPLE.ORG/errors?utm_source=x&p=2": f"{BASE}/errors?p=2",
            "mailto:a@example.org": None, "javascript:void(0)": None, "ftp://example.org/x": None,
        }.items():
            self.assertEqual(normalize_url(href, f"{BASE}/errors/a"), expected, href)

    def test_real_site_scope(self):
        mdn = SITES["mdn"]
        self.assertEqual(mdn.page_kind(mdn.seed), "listing")
        self.assertEqual(mdn.page_kind(mdn.seed + "/Read-only"), "document")
        self.assertIsNone(mdn.page_kind(mdn.seed + "/Read-only/contributors.txt"))
        self.assertEqual(SITES["rust"].page_kind("https://doc.rust-lang.org/error_codes/E0382.html"), "document")
        self.assertIsNone(SITES["rust"].page_kind("https://doc.rust-lang.org/book/index.html"))

    def test_crawl_stays_in_scope_and_skips_duplicate_content(self):
        web = self.web()
        result = crawl_site(SITE, self.fetcher(web))
        self.assertNotIn("https://other.org/x", web.requests)
        self.assertNotIn(f"{BASE}/errors/nav", web.requests)
        self.assertEqual(len(web.requests), len(set(web.requests)))
        self.assertEqual(result.stats["saved_pages"], 3)
        self.assertEqual(result.stats["duplicates_avoided"], 1)
        self.assertEqual(result.skipped, {"https://other.org/x": "out of scope"})
        self.assertIn("https://other.org/x", [edge["target"] for edge in result.edges])

    def test_waits_between_requests(self):
        web = self.web("User-agent: *\nCrawl-delay: 5\n")
        crawl_site(SITE, self.fetcher(web))
        self.assertGreaterEqual(len(self.sleeps), 4)
        self.assertGreater(min(self.sleeps[-4:]), 4)

    def test_robots_rules_apply_even_after_a_blank_line(self):
        web = self.web("User-agent: *\nSitemap: https://example.org/s.xml\n\nDisallow: /errors/a\n")
        crawl_site(SITE, self.fetcher(web))
        self.assertNotIn(f"{BASE}/errors/a", web.requests)
        self.assertIn(f"{BASE}/errors/b", web.requests)

    def test_every_skipped_url_has_a_reason(self):
        web = self.web("User-agent: *\nDisallow: /errors/a\n")
        web.pages[f"{BASE}/errors/b"] = (404, "", {})
        web.pages[f"{BASE}/errors/copy"] = (200, "%PDF", {"Content-Type": "application/pdf"})
        self.assertEqual(crawl_site(SITE, self.fetcher(web)).skipped, {
            "https://other.org/x": "out of scope", f"{BASE}/errors/a": "disallowed by robots.txt",
            f"{BASE}/errors/b": "HTTP 404", f"{BASE}/errors/copy": "not an HTML page"})
        budget = crawl_site(SITE, self.fetcher(self.web()), max_pages=1).skipped
        self.assertEqual(budget[f"{BASE}/errors/a"], "page budget used up")
        depth = crawl_site(SITE, self.fetcher(self.web()), max_depth=0).skipped
        self.assertEqual(depth[f"{BASE}/errors/a"], "depth limit")

    def test_timeouts_are_retried_a_limited_number_of_times(self):
        calls = []

        def broken(url):
            calls.append(url)
            if url.endswith("robots.txt"):
                return 200, "User-agent: *\n", {}
            raise TimeoutError

        self.assertEqual(self.fetcher(broken).fetch(f"{BASE}/errors").status, 0)
        self.assertEqual(calls.count(f"{BASE}/errors"), 3)

    def test_unreadable_robots_blocks_the_host(self):
        web = self.web()
        web.pages[f"{BASE}/robots.txt"] = (500, "", {})
        self.assertEqual(crawl_site(SITE, self.fetcher(web)).stats["saved_pages"], 0)
        self.assertEqual(web.requests, [f"{BASE}/robots.txt"])

    def test_retry_after_is_respected(self):
        web = self.web()
        ok = web.pages[f"{BASE}/errors"]
        replies = [(429, "", {"Retry-After": "7"}), ok]
        original = web.__call__
        fetcher = self.fetcher(web)
        fetcher._transport = lambda url: replies.pop(0) if url == f"{BASE}/errors" else original(url)
        self.assertEqual(fetcher.fetch(f"{BASE}/errors").status, 200)
        self.assertIn(7, self.sleeps)

    def test_offline_replay_makes_no_requests_and_keeps_dates(self):
        crawl_site(SITE, self.fetcher(self.web()))
        web = FakeWeb({})
        dates = {f"{BASE}/errors/a": "2026-01-02T03:04:05+00:00"}
        result = crawl_site(SITE, self.fetcher(web, offline=True, known_dates=dates))
        self.assertEqual(web.requests, [])
        self.assertEqual(result.stats["saved_pages"], 3)
        self.assertEqual({p["url"]: p["fetched_at"] for p in result.pages}[f"{BASE}/errors/a"],
                         "2026-01-02T03:04:05+00:00")


MDN_HTML = """<main><h1>TypeError: "x" is not a function</h1>
<section aria-labelledby="message"><h2>Message</h2><pre>TypeError: x is not a function (V8)</pre></section>
<section aria-labelledby="error_type"><h2>Error type</h2><a><code>TypeError</code></a></section>
<section aria-labelledby="what_went_wrong"><h2>What went wrong?</h2><p>You called <code>x</code>, which is not callable.</p></section>
<section aria-labelledby="examples"><h2>Examples</h2></section>
<section aria-labelledby="typo"><h3><!--lit-node 1-->A typo</h3><div class="code-example"><div class="example-header"><span>js</span></div>
<pre><code>if (y) {
  x();
}</code></pre></div></section>
<section aria-labelledby="see_also"><h2>See also</h2><ul><li>Functions</li></ul></section></main>"""

RUST_HTML = """<main><h1>Error code E0999</h1><h4>Note: this error code is no longer emitted by the compiler.</h4>
<p>This error indicates that a <code>value</code> was moved. More detail.</p><p>Erroneous code example:</p>
<pre><code><span class="boring">fn main() {
</span>let y = x;
<span class="boring">}</span></code></pre><p>Clone it instead:</p><pre><code>let y = x.clone();</code></pre></main>"""


def record(site: str, url: str) -> dict:
    return {"site": site, "url": url, "fetched_at": "2026-12-21T00:00:00+00:00"}


class ExtractionTests(unittest.TestCase):
    def test_mdn_page(self):
        doc, reason = page_to_document(record("mdn", SITES["mdn"].seed + "/Not_a_function"), MDN_HTML)
        self.assertEqual(reason, "")
        self.assertEqual(doc.doc_id, "mdn-not_a_function")
        self.assertEqual(doc.error_message, "TypeError: x is not a function (V8)")
        self.assertEqual(doc.description, "You called `x`, which is not callable.")
        self.assertEqual(doc.solution, "A typo\n\n```\nif (y) {\n  x();\n}\n```")
        self.assertEqual(doc.tags, ["javascript", "typeerror"])
        self.assertEqual(doc.retrieved_at, "2026-12-21T00:00:00+00:00")

    def test_mdn_page_without_examples_uses_the_explanation_as_answer(self):
        html = MDN_HTML.replace('aria-labelledby="typo"', 'aria-labelledby="see_also"').replace("<h3>", "<h2>").replace("</h3>", "</h2>")
        doc, _ = page_to_document(record("mdn", SITES["mdn"].seed + "/Not_a_function"), html)
        self.assertEqual(doc.description, "TypeError: x is not a function (V8)")
        self.assertEqual(doc.solution, "You called `x`, which is not callable.")

    def test_rust_page_hides_boilerplate_and_marks_retired_codes(self):
        doc, _ = page_to_document(record("rust", "https://doc.rust-lang.org/error_codes/E0999.html"), RUST_HTML)
        self.assertEqual(doc.title, "E0999: A value was moved")
        self.assertNotIn("fn main", doc.description)
        self.assertIn("let y = x;", doc.description)
        self.assertIn("x.clone()", doc.solution)
        self.assertIn("retired-error-code", doc.tags)

    def test_page_without_an_answer_is_dropped_with_a_reason(self):
        html = "<main><h1>Error code E0998</h1><p>Only a short description here.</p></main>"
        doc, reason = page_to_document(record("rust", "https://doc.rust-lang.org/error_codes/E0998.html"), html)
        self.assertIsNone(doc)
        self.assertEqual(reason, "no solution on page")


class DeduplicateTests(unittest.TestCase):
    @staticmethod
    def doc(number: int, description: str) -> Document:
        return Document(doc_id=f"so-{number}", title="Import fails", description=description,
                        solution="Install the package first.", source_site="stackoverflow",
                        source_url=f"https://stackoverflow.com/questions/{number}")

    def test_exact_and_near_duplicates_are_removed_but_different_text_stays(self):
        words = " ".join(f"word{i}" for i in range(80))
        kept, stats = deduplicate([
            self.doc(1, words), self.doc(2, words.upper() + "  "), self.doc(3, words + " extra"),
            self.doc(4, " ".join(f"other{i}" for i in range(80)))])
        self.assertEqual([d.doc_id for d in kept], ["so-1", "so-4"])
        self.assertEqual((stats["exact_duplicates_removed"], stats["near_duplicates_removed"]), (1, 1))


class LinkGraphTests(unittest.TestCase):
    def test_most_cited_page_wins_and_index_is_the_hub(self):
        pages = [{"url": u, "status": 200} for u in ("index", "a", "b")] + [{"url": "gone", "status": 404}]
        edges = [{"source": s, "target": t} for s, t in
                 [("index", "a"), ("index", "b"), ("a", "ref"), ("b", "ref"), ("index", "ref"),
                  ("a", "ref"), ("gone", "a")]]
        graph = build_link_graph(pages, edges)
        self.assertEqual(graph, {"a": ["ref"], "b": ["ref"], "index": ["a", "b", "ref"], "ref": []})
        report = graph_report(graph, {"index", "a", "b"})
        self.assertEqual(report["pagerank_top"][0]["url"], "ref")
        self.assertEqual(report["authority_top"][0]["url"], "ref")
        self.assertEqual(report["hub_top"][0]["url"], "index")
        self.assertEqual(report["weak_component_sizes"], [4])
        self.assertEqual((report["dangling_crawled"], report["dangling_unfetched"]), (0, 1))
        self.assertEqual(report["in_degree_histogram"], {"0": 1, "1": 2, "3": 1})


    def test_content_graph_drops_index_pages(self):
        h = "https://example.org"
        graph = {f"{h}/index": [f"{h}/a", f"{h}/b"], f"{h}/a": [f"{h}/b", "https://o.org/x"],
                 f"{h}/b": [f"{h}/index"], "https://o.org/x": []}
        self.assertEqual(content_graph(graph, "example.org", {f"{h}/index"}),
                         {f"{h}/a": [f"{h}/b", "https://o.org/x"], f"{h}/b": [], "https://o.org/x": []})


if __name__ == "__main__":
    unittest.main()
