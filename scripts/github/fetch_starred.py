"""Fetch every repository starred by the configured user."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

from . import config
from .common import api_get, cache_path, write_gz


def fetch_page(page: int) -> list[dict]:
    cache = cache_path("starred", f"page-{page:04d}.json")
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    payload, _headers = api_get(
        "/user/starred",
        params={"per_page": 100, "page": page, "sort": "created", "direction": "desc"},
        accept="application/vnd.github.star+json",
    )
    if payload is None:
        return []
    cache.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return payload


def normalize(item: dict) -> dict:
    repo = item["repo"]
    return {
        "full_name": repo["full_name"],
        "url": repo["html_url"],
        "description": repo.get("description"),
        "language": repo.get("language"),
        "topics": repo.get("topics") or [],
        "stars": repo.get("stargazers_count", 0),
        "forks": repo.get("forks_count", 0),
        "archived": bool(repo.get("archived")),
        "fork": bool(repo.get("fork")),
        "created_at": repo.get("created_at"),
        "pushed_at": repo.get("pushed_at"),
        "starred_at": item.get("starred_at"),
    }


def main() -> None:
    repos: dict[str, dict] = {}
    page = 1
    while True:
        items = fetch_page(page)
        if not items:
            break
        for item in items:
            record = normalize(item)
            repos[record["full_name"]] = record
        print(f"page {page}: {len(items)} items ({len(repos)} total)", flush=True)
        if len(items) < 100:
            break
        page += 1
        if page > 400:
            raise SystemExit("starred pagination exceeded 40k entries; aborting")

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "user": config.STAR_USER,
        "count": len(repos),
        "repos": dict(sorted(repos.items(), key=lambda kv: kv[1].get("starred_at") or "")),
    }
    target = config.DATA_DIR / "starred.json.gz"
    write_gz(target, payload)
    print(f"wrote {target} with {len(repos)} repos", file=sys.stderr)


if __name__ == "__main__":
    main()
