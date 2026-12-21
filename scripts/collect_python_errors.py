"""Add well-answered questions about common Python errors to the raw data.

The first collection took popular questions per tag, so everyday errors such as
KeyError were missing. This searches question titles for each error, keeps the
top-voted answered questions and appends them to the raw files. Running it again
adds only what is not there yet.

Usage (from the project root):
    PYTHONPATH=backend python scripts/collect_python_errors.py
    PYTHONPATH=backend python -m app.crawler.extract
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app import config
from app.crawler.stackexchange import StackExchangeCrawler

PYTHON_ERRORS = [
    "IndentationError", "unexpected indent", "invalid syntax", "unexpected EOF while parsing",
    "KeyError", "list index out of range", "NameError", "UnboundLocalError",
    "can only concatenate str", "unsupported operand type", "object is not subscriptable",
    "object is not callable", "object is not iterable", "object has no attribute",
    "missing 1 required positional argument", "unhashable type", "too many values to unpack",
    "invalid literal for int", "could not convert string to float", "ZeroDivisionError",
    "maximum recursion depth exceeded", "UnicodeDecodeError", "FileNotFoundError",
    "ModuleNotFoundError", "cannot import name", "JSONDecodeError",
]


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def _append(path: Path, rows: list[dict]) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-error", type=int, default=4)
    parser.add_argument("--min-votes", type=int, default=10)
    args = parser.parse_args()

    questions_path = config.RAW_DIR / "stackexchange_raw.jsonl"
    answers_path = config.RAW_DIR / "stackexchange_answers.jsonl"
    known = {row["question_id"] for row in _read(questions_path)}
    answered = {row["question_id"] for row in _read(answers_path)}

    crawler = StackExchangeCrawler()
    chosen: dict[int, dict] = {}
    for phrase in PYTHON_ERRORS:
        found = [q for q in crawler.search_questions("python", phrase)
                 if q.get("answer_count") and q["score"] >= args.min_votes][:args.per_error]
        chosen.update((q["question_id"], q) for q in found)
        print(f"{phrase:40s} {len(found)}")

    missing_answers = [qid for qid in chosen if qid not in answered]
    answers = crawler.fetch_answers(missing_answers) if missing_answers else {}
    new_questions = [q for qid, q in chosen.items() if qid not in known]
    _append(questions_path, new_questions)
    _append(answers_path, [answer for group in answers.values() for answer in group])
    print(f"{len(chosen)} questions chosen, {len(new_questions)} new, answers added for "
          f"{len(answers)}, {crawler.requests_made} API requests")


if __name__ == "__main__":
    main()
