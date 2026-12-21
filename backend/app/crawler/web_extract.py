"""Turn crawled pages into Documents and a real hyperlink graph (IDX-04/06).

Owner: Tha Bunnaroth (Indexing Engineer).

Input:  data/raw/web/ (written by ``web_crawler``)
Output: data/processed/web_corpus.jsonl       documents in the shared schema
        data/processed/web_stats.json         counts, dropped pages, duplicates
        data/processed/web_link_graph.json    page -> pages it links to
        data/processed/web_graph_report.json  PageRank and HITS on that graph

These files are separate from the shared corpus. They are merged only when
``extract.build_corpus(include_web=True)`` is called.

Run:
    cd backend
    python -m app.crawler.web_extract
"""
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path
from typing import Iterable, Optional
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, Tag
from bs4.element import NavigableString

from .. import config
from ..evaluation.graph import hits, pagerank
from ..models.document import Document
from .web_crawler import EDGES_PATH, HTML_CACHE_DIR, PAGES_PATH, SITES

WEB_CORPUS_PATH = config.PROCESSED_DIR / "web_corpus.jsonl"
WEB_STATS_PATH = config.PROCESSED_DIR / "web_stats.json"
WEB_GRAPH_PATH = config.PROCESSED_DIR / "web_link_graph.json"
WEB_GRAPH_REPORT_PATH = config.PROCESSED_DIR / "web_graph_report.json"

# MDN sections that describe the page rather than the error.
_MDN_SKIP = {"see_also", "feedback", "specifications", "browser_compatibility"}
_SPACE_RE = re.compile(r"\s+")


def _prose(element: Tag) -> str:
    """Readable text of one element; inline code keeps its backticks."""
    parts = []
    for node in element.descendants:
        if type(node) is not NavigableString:  # skip tags and HTML comments
            continue
        in_code = node.find_parent("code")
        text = str(node)
        parts.append(f"`{text}`" if in_code is not None and text.strip() else text)
    return _SPACE_RE.sub(" ", "".join(parts)).strip()


def _code(pre: Tag) -> str:
    """Code of a <pre>, without the lines mdBook hides from readers."""
    return "".join(str(node) for node in pre.descendants
                   if type(node) is NavigableString and node.find_parent(class_="boring") is None
                   ).strip("\n").rstrip()


def _blocks(elements: Iterable[Tag]) -> list[tuple[str, str]]:
    """Flatten elements to ordered ('text' | 'code', content) blocks."""
    out: list[tuple[str, str]] = []
    for element in elements:
        if element.name == "pre":
            out.append(("code", _code(element)))
        elif element.find("pre"):
            out.extend(_blocks(element.find_all(recursive=False)))
        elif element.name in ("ul", "ol"):
            out.extend(("text", "- " + _prose(item)) for item in element.find_all("li", recursive=False))
        elif "example-header" not in (element.get("class") or []):
            out.append(("text", _prose(element)))
    return [(kind, content) for kind, content in out if content.strip()]


def _join(blocks: list[tuple[str, str]], limit: int) -> str:
    """Join whole blocks up to ``limit`` so a code fence is never cut open."""
    out, size = [], 0
    for kind, content in blocks:
        piece = f"```\n{content}\n```" if kind == "code" else content
        if size + len(piece) + 2 > limit:
            break
        out.append(piece)
        size += len(piece) + 2
    return "\n\n".join(out)


def _first_code(blocks: list[tuple[str, str]]) -> Optional[str]:
    code = "\n\n".join(content for kind, content in blocks if kind == "code")
    return code[:8000] or None


def parse_mdn(soup: BeautifulSoup, url: str) -> Optional[dict]:
    main = soup.select_one("main")
    heading = main.select_one("h1") if main else None
    if heading is None:
        return None
    groups: dict[str, list[tuple[str, str]]] = {}
    current = ""
    for section in main.select("section[aria-labelledby]"):
        title = section.find(["h2", "h3", "h4"])
        if title is not None and title.name == "h2":
            current = section["aria-labelledby"]
        body = [child for child in section.find_all(recursive=False) if child is not title]
        blocks = _blocks(body)
        if title is not None and title.name != "h2" and blocks:
            blocks.insert(0, ("text", _prose(title)))
        groups.setdefault(current, []).extend(blocks)

    message = "\n".join(content for _, content in groups.get("message", []))
    error_type = " ".join(content for _, content in groups.get("error_type", [])).replace("`", "")
    examples = [block for name, blocks in groups.items() for block in blocks
                if name not in _MDN_SKIP | {"message", "error_type", "what_went_wrong"}]
    description = _join(groups.get("what_went_wrong", []), 6000)
    solution = _join(examples, 8000)
    if not solution:
        # Some pages have no examples: the explanation is the answer, and the
        # question is simply the message itself.
        description, solution = message, description
    names = re.findall(r"\b[A-Z][A-Za-z]*Error\b", error_type)
    return {
        "doc_id": "mdn-" + urlsplit(url).path.rsplit("/", 1)[-1].lower()[:76],
        "title": _prose(heading).replace("`", "")[:300],
        "error_message": message[:2000] or None,
        "description": description,
        "solution": solution,
        "code_example": _first_code(examples),
        "tags": list(dict.fromkeys(["javascript", *(name.lower() for name in names)]))[:10],
        "language": "javascript",
    }


def parse_rust(soup: BeautifulSoup, url: str) -> Optional[dict]:
    main = soup.select_one("main")
    match = re.search(r"(E\d{4})\.html$", url)
    if main is None or match is None:
        return None
    code = match.group(1)
    blocks = _blocks(child for child in main.find_all(recursive=False) if child.name != "h1")
    retired = any("no longer emitted" in content for kind, content in blocks[:2] if kind == "text")
    if retired:
        blocks = [block for block in blocks if "no longer emitted" not in block[1]]
    first_code = next((i for i, (kind, _) in enumerate(blocks) if kind == "code"), len(blocks))
    summary = next((content for kind, content in blocks if kind == "text"), "").replace("`", "")
    sentence = re.split(r"(?<=[.!?:])\s", summary, maxsplit=1)[0].rstrip(":.")
    sentence = re.sub(r"^This error (?:indicates|suggests|means) that (?=\w)", "", sentence)
    sentence = sentence[:1].upper() + sentence[1:]
    return {
        "doc_id": f"rust-{code.lower()}",
        "title": f"{code}: {sentence}"[:300],
        # rustc prints the code in exactly this form before its message.
        "error_message": f"error[{code}]",
        "description": _join(blocks[:first_code + 1], 6000),
        "solution": _join(blocks[first_code + 1:], 8000),
        "code_example": _first_code(blocks),
        "tags": ["rust", "compiler-error", *(["retired-error-code"] if retired else [])],
        "language": "rust",
    }


_PARSERS = {"mdn": parse_mdn, "rust": parse_rust}


def page_to_document(page: dict, html: str) -> tuple[Optional[Document], str]:
    """Return (document, "") or (None, reason it was dropped)."""
    fields = _PARSERS[page["site"]](BeautifulSoup(html, "html.parser"), page["url"])
    if fields is None:
        return None, "unexpected page layout"
    for name in ("description", "solution"):
        if len(fields[name]) < 10:
            return None, f"no {name} on page"
    site = SITES[page["site"]]
    return Document(**fields, source_url=page["url"], source_site=site.host,
                    license=site.license, retrieved_at=page["fetched_at"]), ""


def read_pages(path: Path = PAGES_PATH) -> list[dict]:
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def build_link_graph(pages: list[dict], edges: Iterable[dict]) -> dict[str, list[str]]:
    """Directed graph: every crawled page plus every page they link to.

    Pages we did not crawl stay as nodes without outgoing links, so shared
    reference pages can still earn authority from the errors that cite them.
    """
    graph: dict[str, list[str]] = {
        page["url"]: [] for page in pages if page["status"] == 200 and "duplicate_of" not in page}
    for edge in edges:
        source, target = edge["source"], edge["target"]
        if source in graph and target != source and target not in graph[source]:
            graph[source].append(target)
    for target in {target for targets in graph.values() for target in targets}:
        graph.setdefault(target, [])
    return dict(sorted(graph.items()))


def weak_components(graph: dict[str, list[str]]) -> list[int]:
    """Sizes of the groups connected when arrow direction is ignored."""
    neighbours: dict[str, set[str]] = {node: set(targets) for node, targets in graph.items()}
    for source, targets in graph.items():
        for target in targets:
            neighbours[target].add(source)
    sizes, seen = [], set()
    for start in graph:
        if start in seen:
            continue
        seen.add(start)
        stack, size = [start], 0
        while stack:
            size += 1
            fresh = neighbours[stack.pop()] - seen
            seen |= fresh
            stack.extend(fresh)
        sizes.append(size)
    return sorted(sizes, reverse=True)


def content_graph(graph: dict[str, list[str]], host: str, listings: set[str]) -> dict[str, list[str]]:
    """One site's graph without its index pages.

    An index links to every page once, so it says nothing about which page
    matters, yet HITS would hand it almost all of the hub score.
    """
    keep = {url for url in graph if url not in listings}
    sources = {url: [t for t in targets if t in keep] for url, targets in graph.items()
               if url in keep and urlsplit(url).netloc == host}
    linked = {target for targets in sources.values() for target in targets}
    return {url: sources.get(url, []) for url in sorted(linked | {u for u, t in sources.items() if t})}


def graph_report(graph: dict[str, list[str]], crawled: set[str], top: int = 10) -> dict:
    ranks = pagerank(graph)
    authority, hub = hits(graph)
    incoming = Counter(target for targets in graph.values() for target in targets)

    def histogram(degrees: Iterable[int]) -> dict[str, int]:
        return {str(degree): total for degree, total in sorted(Counter(degrees).items())}

    def best(scores: dict[str, float], only: Optional[set[str]] = None) -> list[dict]:
        chosen = sorted((url for url in scores if only is None or url in only),
                        key=lambda url: (-scores[url], url))[:top]
        return [{"url": url, "score": round(scores[url], 6), "links_in": incoming[url],
                 "links_out": len(graph[url]), "crawled": url in crawled} for url in chosen]

    return {
        "nodes": len(graph), "crawled_nodes": len(crawled),
        "edges": sum(map(len, graph.values())),
        "edges_between_crawled_pages": sum(target in crawled for targets in graph.values() for target in targets),
        "weak_component_sizes": weak_components(graph),
        # A crawled page with no links really has none; for an unfetched
        # target we simply do not know its links.
        "dangling_crawled": sum(not graph[url] for url in crawled),
        "dangling_unfetched": sum(url not in crawled for url in graph),
        "in_degree_histogram": histogram(incoming[url] for url in graph),
        "out_degree_histogram": histogram(len(targets) for targets in graph.values()),
        "pagerank_top": best(ranks), "pagerank_top_crawled": best(ranks, crawled),
        "authority_top": best(authority), "hub_top": best(hub),
    }


def build_web_corpus() -> dict:
    from .extract import deduplicate  # extract imports this module lazily too

    pages = read_pages()
    documents, dropped = [], []
    for page in pages:
        if page["status"] != 200 or page["kind"] != "document" or "duplicate_of" in page:
            continue
        html = (HTML_CACHE_DIR / page["html_file"]).read_text(encoding="utf-8")
        document, reason = page_to_document(page, html)
        if document is None:
            dropped.append({"url": page["url"], "reason": reason})
        else:
            documents.append(document)
    kept, duplicates = deduplicate(documents)
    with WEB_CORPUS_PATH.open("w", encoding="utf-8", newline="\n") as stream:
        stream.writelines(document.model_dump_json() + "\n" for document in kept)

    with EDGES_PATH.open(encoding="utf-8", newline="") as stream:
        graph = build_link_graph(pages, csv.DictReader(stream))
    crawled = {page["url"] for page in pages if page["status"] == 200}
    WEB_GRAPH_PATH.write_text(json.dumps(graph, indent=1), encoding="utf-8")
    listings = {page["url"] for page in pages if page["kind"] == "listing"}
    report = {"whole_graph": graph_report(graph, crawled)}
    for name in sorted({page["site"] for page in pages}):
        part = content_graph(graph, SITES[name].host, listings)
        report[f"{name}_content_links"] = graph_report(part, crawled & set(part))
    WEB_GRAPH_REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")

    stats = {
        "pages_fetched": len(crawled),
        "pages_failed": sum(page["status"] != 200 for page in pages),
        "total_documents": len(kept),
        "by_source": dict(Counter(document.source_site for document in kept)),
        "with_code_example": sum(bool(document.code_example) for document in kept),
        "dedup": duplicates,
        "dropped": dropped,
        "graph": {"nodes": len(graph), "edges": sum(map(len, graph.values()))},
    }
    WEB_STATS_PATH.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    return stats


if __name__ == "__main__":
    print(json.dumps(build_web_corpus(), indent=2))
