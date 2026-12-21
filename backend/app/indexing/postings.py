"""Merge algorithms over sorted postings lists (IDX-11).

A postings list is a sorted list of the ids of the documents that contain a
term. Because both inputs are sorted, each operation walks them once with two
pointers: O(m + n) comparisons, without scanning any document text.
"""
from __future__ import annotations


def intersect(a: list[str], b: list[str]) -> list[str]:
    """AND: ids present in both lists."""
    out: list[str] = []
    i = j = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            out.append(a[i])
            i += 1
            j += 1
        elif a[i] < b[j]:
            i += 1
        else:
            j += 1
    return out


def union(a: list[str], b: list[str]) -> list[str]:
    """OR: ids present in either list, each once."""
    out: list[str] = []
    i = j = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            out.append(a[i])
            i += 1
            j += 1
        elif a[i] < b[j]:
            out.append(a[i])
            i += 1
        else:
            out.append(b[j])
            j += 1
    return out + a[i:] + b[j:]


def complement(a: list[str], universe: list[str]) -> list[str]:
    """NOT: ids of the whole (sorted) collection that are missing from ``a``."""
    out: list[str] = []
    i = 0
    for doc_id in universe:
        while i < len(a) and a[i] < doc_id:
            i += 1
        if i == len(a) or a[i] != doc_id:
            out.append(doc_id)
    return out
