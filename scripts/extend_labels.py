"""Label documents that were added after the test queries were made.

A document without a label counts as wrong, so a growing corpus lowers the
scores even when the search is as good as before. This applies the original
labelling rule (``create_qrels``) to the added documents only. The queries and
every existing label stay as they are. ``labelled_documents.txt`` lists the
documents already covered, so running it again changes nothing.

Usage (from the project root):
    PYTHONPATH=backend python scripts/extend_labels.py
"""
from __future__ import annotations

from app import config
from app.evaluation.dataset import create_qrels, load_documents, load_qrels, read_jsonl, save_qrels

LABELLED_PATH = config.EVAL_DIR / "labelled_documents.txt"


def main() -> None:
    documents = load_documents()
    labelled = LABELLED_PATH.read_text(encoding="utf-8").split()
    covered = set(labelled)
    kept = [{"query_id": query_id, "doc_id": doc_id, "relevance": relevance}
            for query_id, labels in load_qrels(config.QRELS_PATH).items()
            for doc_id, relevance in labels.items()]
    added = [row for row in create_qrels(read_jsonl(config.EVAL_QUERIES_PATH), documents)
             if row["doc_id"] not in covered]
    save_qrels(config.QRELS_PATH, kept + added)
    new = [document.doc_id for document in documents if document.doc_id not in covered]
    LABELLED_PATH.write_text("\n".join(labelled + new) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(new)} documents checked, {len(kept)} labels kept, {len(added)} added")


if __name__ == "__main__":
    main()
