#!/usr/bin/env python3
"""Verify a paper's bibliographic identity against Crossref metadata."""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


API = "https://api.crossref.org/works"
TIMEOUT_SECONDS = 20
USER_AGENT = "FlyBrain-research-sources/1.0 (citation identity verification)"


def normalized(value: object) -> str:
    if not isinstance(value, str):
        return ""
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join("".join(character if character.isalnum() else " " for character in value).split())


def normalized_doi(value: object) -> str:
    if not isinstance(value, str):
        return ""
    result = value.strip().casefold()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if result.startswith(prefix):
            result = result[len(prefix):]
            break
    return result.strip()


def first_text(record: dict, field: str) -> str | None:
    value = record.get(field)
    if isinstance(value, list) and value and isinstance(value[0], str) and value[0].strip():
        return value[0].strip()
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def publication_year(record: dict) -> int | None:
    for field in ("published-print", "published-online", "published", "issued"):
        parts = record.get(field, {}).get("date-parts") if isinstance(record.get(field), dict) else None
        if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
            year = parts[0][0]
            if isinstance(year, int) and not isinstance(year, bool):
                return year
    return None


def canonical(record: dict) -> dict:
    authors = []
    for author in record.get("author", []) if isinstance(record.get("author"), list) else []:
        if isinstance(author, dict):
            authors.append({
                "given": author.get("given") if isinstance(author.get("given"), str) else None,
                "family": author.get("family") if isinstance(author.get("family"), str) else None,
            })
    doi = record.get("DOI") if isinstance(record.get("DOI"), str) else None
    return {
        "title": first_text(record, "title"),
        "authors": authors,
        "year": publication_year(record),
        "journal": first_text(record, "container-title"),
        "volume": record.get("volume") if isinstance(record.get("volume"), str) else None,
        "issue": record.get("issue") if isinstance(record.get("issue"), str) else None,
        "pages": record.get("page") if isinstance(record.get("page"), str) else None,
        "doi": doi,
        "metadata_url": record.get("URL") if isinstance(record.get("URL"), str)
                        else (f"https://doi.org/{doi}" if doi else None),
    }


def compare(record: dict, expected: dict) -> tuple[dict, list[dict]]:
    actual = canonical(record)
    fields = []

    def check(name: str, wanted: object, found: object, transform=normalized) -> None:
        fields.append({
            "field": name,
            "expected": wanted,
            "actual": found,
            "match": bool(transform(wanted) and transform(found) and transform(wanted) == transform(found)),
        })

    check("title", expected["title"], actual["title"])
    if expected.get("doi"):
        check("doi", expected["doi"], actual["doi"], normalized_doi)
    if expected.get("authors"):
        wanted = expected["authors"]
        found = [item["family"] for item in actual["authors"] if item["family"]]
        found_set = {normalized(value) for value in found}
        fields.append({
            "field": "authors",
            "expected": wanted,
            "actual": found,
            "match": bool(found) and all(normalized(value) in found_set for value in wanted),
        })
    for field in ("year", "journal", "pages"):
        if expected.get(field) is not None:
            if field == "year":
                matched = isinstance(actual[field], int) and actual[field] == expected[field]
                fields.append({"field": field, "expected": expected[field], "actual": actual[field], "match": matched})
            else:
                check(field, expected[field], actual[field])
    return actual, fields


def fetch_json(url: str) -> dict:
    request = Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read(8 * 1024 * 1024))


def verify(expected: dict, fetch=fetch_json) -> dict:
    supplied_doi = normalized_doi(expected.get("doi"))
    url = (f"{API}/{quote(supplied_doi, safe='')}" if supplied_doi else
           f"{API}?{urlencode({'query.title': expected['title'], 'rows': 5})}")
    base = {
        "status": "unresolved",
        "query": expected,
        "canonical_metadata": None,
        "fields_checked": [],
        "scope": "fulltext_unread",
        "source": "Crossref",
        "request_url": url,
    }
    try:
        payload = fetch(url)
        message = payload.get("message") if isinstance(payload, dict) else None
        records = [message] if supplied_doi and isinstance(message, dict) else (
            message.get("items", []) if isinstance(message, dict) else []
        )
        records = [item for item in records if isinstance(item, dict)]
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as error:
        return {**base, "error": f"{type(error).__name__}: {error}"}
    if not records:
        return {**base, "error": "Crossref returned no candidate metadata"}

    compared = [(record, *compare(record, expected)) for record in records]
    if supplied_doi:
        chosen = compared[0]
    else:
        exact_titles = [item for item in compared if item[2][0]["match"]]
        identity_matches = [item for item in exact_titles if all(check["match"] for check in item[2])]
        identified = [item for item in identity_matches if normalized_doi(item[1].get("doi"))]
        distinct_dois = sorted({normalized_doi(item[1]["doi"]) for item in identified})
        if len(distinct_dois) > 1:
            return {**base, "error": "multiple distinct Crossref DOIs match every supplied identity field",
                    "candidate_dois": distinct_dois, "candidates_considered": len(records)}
        if identity_matches and not identified:
            _, metadata, checks = identity_matches[0]
            checks.append({"field": "canonical_doi", "expected": "present", "actual": None, "match": False})
            return {**base, "canonical_metadata": metadata, "fields_checked": checks,
                    "error": "matching Crossref metadata has no canonical DOI",
                    "candidates_considered": len(records)}
        chosen = identified[0] if identified else (exact_titles[0] if exact_titles else compared[0])
    _, metadata, checks = chosen
    if not supplied_doi:
        checks.append({"field": "canonical_doi", "expected": "present", "actual": metadata.get("doi"),
                       "match": bool(normalized_doi(metadata.get("doi")))})
    matched = all(check["match"] for check in checks)
    return {
        **base,
        "status": "metadata_match" if matched else "metadata_mismatch",
        "canonical_metadata": metadata,
        "fields_checked": checks,
        "candidates_considered": len(records),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", required=True, help="Exact expected paper title")
    parser.add_argument("--doi")
    parser.add_argument("--author", action="append", default=[], help="Expected author family name; repeatable")
    parser.add_argument("--year", type=int)
    parser.add_argument("--journal")
    parser.add_argument("--pages")
    args = parser.parse_args(argv)
    if not args.title.strip():
        parser.error("--title must not be empty")
    if args.year is not None and not 1000 <= args.year <= 9999:
        parser.error("--year must be a four-digit year")
    if args.doi is not None and not normalized_doi(args.doi):
        parser.error("--doi must not be empty")
    if any(not name.strip() for name in args.author):
        parser.error("--author must not be empty")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    expected = {"title": args.title.strip(), "doi": args.doi, "authors": args.author,
                "year": args.year, "journal": args.journal, "pages": args.pages}
    result = verify(expected)
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    return 0 if result["status"] == "metadata_match" else (2 if result["status"] == "metadata_mismatch" else 3)


if __name__ == "__main__":
    raise SystemExit(main())
