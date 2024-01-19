"""Collect the four daily GitHub Trending lists from larsbijl/trending_archive."""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import tarfile
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import PurePosixPath

from . import config
from .common import api_get, cache_path, write_gz, write_text

ENTRY_RE = re.compile(r"^\s*[*-]\s+\[[^\]]+\]\((https://github\.com/[^)]+)\)\s*:?[ \t]*(.*)$")
REPO_RE = re.compile(r"^https://github\.com/\s*([^/\s]+)\s*/\s*([^/\s]+?)\s*$")
DATE_RE = re.compile(r"^20\d\d-\d\d-\d\d$")


def window(today: date | None = None) -> tuple[date, date]:
    today = today or datetime.now().astimezone().date()
    try:
        start = today.replace(year=today.year - config.WINDOW_YEARS)
    except ValueError:
        start = today.replace(year=today.year - config.WINDOW_YEARS, day=28)
    return start, today - timedelta(days=1)


def parse_day(text: str, day: str) -> list[dict]:
    language = None
    seen: set[tuple[str, str]] = set()
    rows: list[dict] = []
    for line in text.splitlines():
        if line.startswith("#### "):
            heading = line[5:].strip().lower()
            language = {"c++": "cpp"}.get(heading, heading)
            continue
        if language not in config.TRENDING_LANGUAGES:
            continue
        match = ENTRY_RE.match(line)
        if not match:
            continue
        repo_match = REPO_RE.match(match.group(1).removesuffix("/"))
        if not repo_match:
            continue
        owner, name = repo_match.groups()
        full_name = f"{owner}/{name.removesuffix('.git')}"
        key = (language, full_name.casefold())
        if key in seen:
            continue
        seen.add(key)
        rows.append({
            "date": day,
            "language": language,
            "rank": sum(1 for row in rows if row["language"] == language) + 1,
            "repo": full_name,
            "description": match.group(2).strip() or None,
        })
    return rows


def download_archive(source: str, commit: str) -> bytes:
    path = cache_path("trending-archive", source.replace("/", "__"), f"{commit}.tar.gz")
    if path.is_file():
        return path.read_bytes()
    url = f"https://codeload.github.com/{source}/tar.gz/{commit}"
    request = urllib.request.Request(url, headers={"User-Agent": "atlas-catalog"})
    temporary = path.with_suffix(".tmp")
    try:
        with urllib.request.urlopen(request, timeout=300) as response, temporary.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
        temporary.replace(path)
    except (urllib.error.URLError, OSError):
        temporary.unlink(missing_ok=True)
        raise
    return path.read_bytes()


def read_archive(archive: bytes, start: date, end: date) -> tuple[list[dict], list[dict]]:
    rows: list[dict] = []
    observed: set[tuple[str, str]] = set()
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as bundle:
        for member in bundle:
            if not member.isfile():
                continue
            day = PurePosixPath(member.name).name.removesuffix(".md")
            if not DATE_RE.match(day) or not start.isoformat() <= day <= end.isoformat():
                continue
            extracted = bundle.extractfile(member)
            if extracted is None:
                continue
            day_rows = parse_day(extracted.read().decode("utf-8"), day)
            rows.extend(day_rows)
            observed.update((day, row["language"]) for row in day_rows)

    missing = []
    cursor = start
    while cursor <= end:
        for language in config.TRENDING_LANGUAGES:
            if (cursor.isoformat(), language) not in observed:
                missing.append({"date": cursor.isoformat(), "language": language})
        cursor += timedelta(days=1)
    rows.sort(key=lambda row: (row["date"], row["language"], row["rank"], row["repo"].casefold()))
    return rows, missing


def fill_missing(archive: bytes, missing: list[dict]) -> tuple[list[dict], list[dict]]:
    needed = {(item["date"], item["language"]) for item in missing}
    rows: list[dict] = []
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as bundle:
        for member in bundle:
            if not member.isfile() or "/archive/repository/" not in member.name:
                continue
            path = PurePosixPath(member.name)
            language = {"c++": "cpp"}.get(path.stem, path.stem)
            day = path.parent.name
            if (day, language) not in needed:
                continue
            extracted = bundle.extractfile(member)
            if extracted is None:
                continue
            payload = json.loads(extracted.read().decode("utf-8"))
            seen: set[str] = set()
            rank = 0
            for full_name in payload.get("list", []):
                if full_name.casefold() in seen:
                    continue
                seen.add(full_name.casefold())
                rank += 1
                rows.append({
                    "date": day,
                    "language": language,
                    "rank": rank,
                    "repo": full_name,
                    "description": None,
                })
            needed.discard((day, language))
    remaining = [item for item in missing if (item["date"], item["language"]) in needed]
    return rows, remaining


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="fail if the upstream archive has any missing day/language")
    args = parser.parse_args(argv)
    start, end = window()
    commit_payload, _ = api_get(f"/repos/{config.TRENDING_SOURCE}/commits/master")
    commit = commit_payload["sha"]
    print(f"Reading {config.TRENDING_SOURCE}@{commit[:12]}", flush=True)
    archive = download_archive(config.TRENDING_SOURCE, commit)
    rows, missing = read_archive(archive, start, end)
    fallback_rows: list[dict] = []
    fallback_commit = None
    if missing:
        fallback_payload, _ = api_get(f"/repos/{config.TRENDING_FALLBACK_SOURCE}/commits/master")
        fallback_commit = fallback_payload["sha"]
        print(f"Filling gaps from {config.TRENDING_FALLBACK_SOURCE}@{fallback_commit[:12]}", flush=True)
        fallback_archive = download_archive(config.TRENDING_FALLBACK_SOURCE, fallback_commit)
        fallback_rows, missing = fill_missing(fallback_archive, missing)
        rows.extend(fallback_rows)
        rows.sort(key=lambda row: (row["date"], row["language"], row["rank"], row["repo"].casefold()))
    if not rows:
        raise SystemExit("No trending entries found in the requested five-year window")

    expected_years = {str(year) for year in range(start.year, end.year + 1)}
    for year in sorted(expected_years):
        year_rows = [row for row in rows if row["date"].startswith(year + "-")]
        write_gz(config.DATA_DIR / f"daily-{year}.json.gz", {"year": int(year), "rows": year_rows})
    for path in config.DATA_DIR.glob("daily-*.json.gz"):
        if path.name.removeprefix("daily-").removesuffix(".json.gz") not in expected_years:
            path.unlink()

    manifest = {
        "source": f"https://github.com/{config.TRENDING_SOURCE}",
        "commit": commit,
        "fallback_source": f"https://github.com/{config.TRENDING_FALLBACK_SOURCE}",
        "fallback_commit": fallback_commit,
        "fallback_rows": len(fallback_rows),
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "languages": list(config.TRENDING_LANGUAGES),
        "rows": len(rows),
        "unique_repositories": len({row["repo"].casefold() for row in rows}),
        "entries_by_language": dict(Counter(row["language"] for row in rows)),
        "missing": missing,
    }
    write_gz(config.DATA_DIR / "trending-manifest.json.gz", manifest)
    write_text(config.DATA_DIR / "trending-source.json", json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"Collected {len(rows)} ranked entries and {manifest['unique_repositories']} unique repositories")
    print(f"Window: {start} through {end}; missing day/language lists: {len(missing)}")
    if missing and args.strict:
        raise SystemExit("The upstream archive has missing lists; see trending-source.json")


if __name__ == "__main__":
    main()
