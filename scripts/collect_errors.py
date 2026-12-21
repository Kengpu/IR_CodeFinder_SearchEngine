"""Add well-answered questions about common errors to the raw data.

The first collection took popular questions per tag, so many everyday errors
were missing. For each language or tool this searches question titles for its
common errors, keeps the top-voted answered questions and appends them to the
raw files. Running it again adds only what is not there yet.

Usage (from the project root; about 130 searches out of 300 API requests a day):
    PYTHONPATH=backend python scripts/collect_errors.py
    PYTHONPATH=backend python scripts/collect_errors.py --tags python java
    PYTHONPATH=backend python -m app.crawler.extract
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app import config
from app.crawler.stackexchange import StackExchangeCrawler

# Stack Overflow tag -> words that must be in the question title.
COMMON_ERRORS: dict[str, list[str]] = {
    "python": [
        "IndentationError", "unexpected indent", "invalid syntax", "unexpected EOF while parsing",
        "KeyError", "list index out of range", "NameError", "UnboundLocalError",
        "can only concatenate str", "unsupported operand type", "object is not subscriptable",
        "object is not callable", "object is not iterable", "object has no attribute",
        "missing 1 required positional argument", "unhashable type", "too many values to unpack",
        "invalid literal for int", "could not convert string to float", "ZeroDivisionError",
        "maximum recursion depth exceeded", "UnicodeDecodeError", "FileNotFoundError",
        "ModuleNotFoundError", "cannot import name", "JSONDecodeError",
        "string indices must be integers", "No module named", "StopIteration"],
    "pandas": ["SettingWithCopyWarning", "truth value of a Series"],
    "numpy": ["could not be broadcast together"],
    "django": ["TemplateDoesNotExist", "no such table", "ImproperlyConfigured", "CSRF verification failed"],
    "javascript": [
        "is not defined", "is not a function", "Cannot read property", "Unexpected token",
        "Unexpected end of JSON input", "is not iterable", "Maximum call stack size exceeded",
        "Access-Control-Allow-Origin"],
    "node.js": ["EADDRINUSE", "ENOENT", "Cannot find module", "ECONNREFUSED",
                "Can't set headers after they are sent", "heap out of memory", "EACCES"],
    "reactjs": ["Too many re-renders", "Invalid hook call", "unique key prop",
                "Objects are not valid as a React child", "unmounted component"],
    "typescript": ["is not assignable to type", "does not exist on type", "Object is possibly",
                   "Cannot find name", "implicitly has an 'any' type"],
    "java": ["NullPointerException", "ClassNotFoundException", "NoClassDefFoundError",
             "ArrayIndexOutOfBoundsException", "ConcurrentModificationException", "ClassCastException",
             "OutOfMemoryError", "StackOverflowError", "cannot find symbol", "NumberFormatException"],
    "android": ["NetworkOnMainThreadException", "INSTALL_FAILED", "Execution failed for task"],
    "c#": ["NullReferenceException", "InvalidOperationException", "InvalidCastException",
           "Cannot implicitly convert type", "Could not load file or assembly",
           "does not exist in the current context"],
    "c++": ["undefined reference", "Segmentation fault", "unresolved external symbol",
            "was not declared in this scope", "does not name a type", "multiple definition"],
    "c": ["Segmentation fault", "implicit declaration of function", "undefined reference"],
    "mysql": ["error in your SQL syntax", "Access denied for user", "Duplicate entry",
              "foreign key constraint fails", "Unknown column", "Can't connect to local MySQL server"],
    "postgresql": ["does not exist", "permission denied", "duplicate key value", "authentication failed"],
    "sql-server": ["Conversion failed", "would be truncated", "Invalid object name"],
    "php": ["Undefined index", "Undefined variable", "headers already sent", "Call to undefined function",
            "Allowed memory size", "Call to a member function"],
    "git": ["not a git repository", "failed to push some refs", "Permission denied (publickey)",
            "unrelated histories", "merge conflict", "would be overwritten by merge", "detached HEAD"],
    "docker": ["permission denied", "Cannot connect to the Docker daemon", "port is already allocated",
               "no space left on device", "executable file not found"],
    "kubernetes": ["CrashLoopBackOff", "ImagePullBackOff"],
    "go": ["declared and not used", "nil pointer dereference", "cannot find package",
           "all goroutines are asleep"],
    "ruby-on-rails": ["undefined method", "uninitialized constant", "InvalidAuthenticityToken"],
    "swift": ["unexpectedly found nil", "Use of unresolved identifier", "Index out of range"],
    "flutter": ["setState() called after dispose", "RenderFlex overflowed", "Null check operator"],
}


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
    parser.add_argument("--tags", nargs="+", choices=sorted(COMMON_ERRORS), default=list(COMMON_ERRORS))
    parser.add_argument("--per-error", type=int, default=4)
    parser.add_argument("--min-votes", type=int, default=10)
    args = parser.parse_args()

    questions_path = config.RAW_DIR / "stackexchange_raw.jsonl"
    answers_path = config.RAW_DIR / "stackexchange_answers.jsonl"
    known = {row["question_id"] for row in _read(questions_path)}
    answered = {row["question_id"] for row in _read(answers_path)}

    crawler = StackExchangeCrawler()
    chosen: dict[int, dict] = {}
    for tag in args.tags:
        for phrase in COMMON_ERRORS[tag]:
            try:
                found = crawler.search_questions(tag, phrase)
            except Exception as exc:  # keep what was collected, a later run fills the gap
                print(f"{tag:14s} {phrase:40s} failed: {exc}", flush=True)
                continue
            found = [q for q in found if q.get("answer_count")
                     and q["score"] >= args.min_votes][:args.per_error]
            chosen.update((q["question_id"], q) for q in found)
            print(f"{tag:14s} {phrase:40s} {len(found)}", flush=True)

    _append(questions_path, [q for qid, q in chosen.items() if qid not in known])
    missing = [qid for qid in chosen if qid not in answered]
    for start in range(0, len(missing), 50):
        answers = crawler.fetch_answers(missing[start:start + 50])
        _append(answers_path, [answer for group in answers.values() for answer in group])
        print(f"answers for {min(start + 50, len(missing))}/{len(missing)} questions", flush=True)
    print(f"{len(chosen)} questions chosen, {len(set(chosen) - known)} new, "
          f"{crawler.requests_made} API requests")


if __name__ == "__main__":
    main()
