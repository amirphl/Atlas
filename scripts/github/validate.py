"""Validate source coverage, assignments, generated membership, and local links."""

from __future__ import annotations

import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta

from . import build_docs, categories as category_registry, config
from .common import load_json, read_gz

LINK_RE = re.compile(r"\[[^\]]+\]\(([^)\s]+)\)")
REPO_LINE_RE = re.compile(r"^- \[([^\]]+)\]\(https://github\.com/[^)]+\)", re.MULTILINE)


def fail(message: str) -> None:
    raise ValueError(message)


def check_daily() -> dict:
    rows: list[dict] = []
    for path in sorted(config.DATA_DIR.glob("daily-*.json.gz")):
        rows.extend(read_gz(path)["rows"])
    if not rows:
        fail("no daily trending data")
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        if row.get("language") not in config.TRENDING_LANGUAGES:
            fail(f"unknown trending language: {row.get('language')}")
        groups[(row["date"], row["language"])].append(row)
    for key, group in groups.items():
        ranks = [row["rank"] for row in group]
        if sorted(ranks) != list(range(1, len(group) + 1)):
            fail(f"non-contiguous ranks for {key}")
        names = [row["repo"].casefold() for row in group]
        if len(names) != len(set(names)):
            fail(f"duplicate trending repository for {key}")
    manifest = read_gz(config.DATA_DIR / "trending-manifest.json.gz")
    missing = {(row["date"], row["language"]) for row in manifest.get("missing", [])}
    expected = set()
    cursor = date.fromisoformat(manifest["window"]["start"])
    end = date.fromisoformat(manifest["window"]["end"])
    while cursor <= end:
        for language in config.TRENDING_LANGUAGES:
            expected.add((cursor.isoformat(), language))
        cursor += timedelta(days=1)
    absent = expected - set(groups)
    if absent != missing:
        fail(f"coverage manifest mismatch: {len(absent)} absent lists versus {len(missing)} recorded")
    print(f"  trending: {len(rows):,} rows, {len(groups):,} daily lists, {len(missing)} missing lists")
    return {"rows": rows, "missing": missing}


def check_catalog(payload: dict, classification: dict, registry: dict[str, dict]) -> None:
    repos = payload["repos"]
    repo_keys = {name.casefold() for name in repos}
    for name, decision in classification.get("repos", {}).items():
        if name.casefold() not in repo_keys:
            if classification.get("schema_version") == 2:
                fail(f"classification references unknown repository {name}")
            continue
        for path in build_docs.classification_paths(decision):
            if path not in registry:
                fail(f"classification for {name} references unknown category {path}")
    _direct, aggregate, categorized = build_docs.collect_assignments(repos, classification, registry)

    for target in registry:
        leaf = build_docs.leaf_path(target)
        index = leaf / "README.md"
        if not index.is_file():
            fail(f"missing repository page {index.relative_to(config.ROOT)}")
        names: list[str] = []
        for page in [index, *sorted(leaf.glob("part-*.md"))]:
            names.extend(REPO_LINE_RE.findall(page.read_text(encoding="utf-8")))
        duplicates = [name for name, count in Counter(name.casefold() for name in names).items() if count > 1]
        if duplicates:
            fail(f"duplicate entries in {target}: {duplicates[:5]}")
        expected = set(aggregate.get(target, {}))
        actual = {name.casefold() for name in names}
        expected_keys = {name.casefold() for name in expected}
        if actual != expected_keys:
            missing = sorted(expected_keys - actual)[:3]
            extra = sorted(actual - expected_keys)[:3]
            fail(f"membership mismatch in {target}: missing={missing}, extra={extra}")
    print(f"  docs: exact membership and deduplication verified for {len(registry)} categories")

    broken = []
    pages = list(config.ROOT.rglob("README.md")) + list(config.ROOT.rglob("part-*.md"))
    for page in pages:
        if ".git" in page.parts:
            continue
        for link in LINK_RE.findall(page.read_text(encoding="utf-8")):
            if link.startswith(("http://", "https://", "#", "mailto:")):
                continue
            link = link.split("#", 1)[0]
            if link and not (page.parent / link).resolve().exists():
                broken.append(f"{page.relative_to(config.ROOT)} -> {link}")
    if broken:
        fail(f"broken internal links ({len(broken)}): " + "; ".join(broken[:5]))
    print("  docs: internal links resolve")

    checkpoint = load_json(config.DATA_DIR / "checkpoint.json", {}) or {}
    for name in checkpoint.get("processed", []):
        decision = classification.get("repos", {}).get(name)
        if not decision or decision.get("source") != "ai":
            fail(f"checkpoint repository lacks a committed AI assignment: {name}")
    if checkpoint:
        print(f"  checkpoint: {len(checkpoint.get('processed', [])):,} committed repositories; {len(categorized):,} categorized overall")


def check_migration() -> None:
    result = subprocess.run(
        [sys.executable, str(config.ROOT / "scripts" / "validate_docs_migration.py")],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        fail(f"migration validator failed:\n{result.stdout}\n{result.stderr}")
    print(f"  migration: {result.stdout.strip()}")


def main() -> None:
    try:
        payload = read_gz(config.DATA_DIR / "repos.json.gz")
        classification = read_gz(config.DATA_DIR / "classification.json.gz")
        registry = category_registry.load()
        check_daily()
        check_catalog(payload, classification, registry)
        check_migration()
    except (ValueError, KeyError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print("OK: catalog validated")


if __name__ == "__main__":
    main()
