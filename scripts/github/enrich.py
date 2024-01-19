"""Deduplicate starred and trending sources into one repository dataset."""

from __future__ import annotations

import sys
from datetime import datetime, timezone

from . import config
from .common import clean_text, read_gz, write_gz

LANGUAGE_NAMES = {"python": "Python", "go": "Go", "rust": "Rust", "cpp": "C++"}


def load_daily() -> list[dict]:
    rows: list[dict] = []
    for path in sorted(config.DATA_DIR.glob("daily-*.json.gz")):
        rows.extend(read_gz(path)["rows"])
    rows.sort(key=lambda row: (row["date"], row["language"], row["rank"]))
    return rows


def trending_stats(rows: list[dict]) -> dict[str, dict]:
    stats: dict[str, dict] = {}
    for row in rows:
        key = row["repo"].casefold()
        current = stats.setdefault(key, {
            "full_name": row["repo"],
            "description": None,
            "language": row["language"],
            "dates": set(),
            "languages": {},
        })
        current["full_name"] = row["repo"]
        current["language"] = row["language"]
        if row.get("description"):
            current["description"] = row["description"]
        current["dates"].add(row["date"])
        language = current["languages"].setdefault(row["language"], {
            "days": 0,
            "best_rank": row["rank"],
            "best_date": row["date"],
            "last_date": row["date"],
        })
        language["days"] += 1
        language["last_date"] = max(language["last_date"], row["date"])
        if (row["rank"], row["date"]) < (language["best_rank"], language["best_date"]):
            language["best_rank"] = row["rank"]
            language["best_date"] = row["date"]
    for current in stats.values():
        dates = sorted(current.pop("dates"))
        current["days"] = len(dates)
        current["first_date"] = dates[0]
        current["last_date"] = dates[-1]
        best_rank, best_date, best_language = min(
            (language["best_rank"], language["best_date"], name)
            for name, language in current["languages"].items()
        )
        current["best_rank"] = best_rank
        current["best_date"] = best_date
        current["best_language"] = best_language
    return stats


def main() -> None:
    starred_payload = read_gz(config.DATA_DIR / "starred.json.gz")
    rows = load_daily()
    if not rows:
        raise SystemExit("No trending data. Run `python3 -m scripts.github.fetch_trending` first.")
    starred = {name.casefold(): record for name, record in starred_payload["repos"].items()}
    trending = trending_stats(rows)
    print(f"Merging {len(starred)} starred and {len(trending)} trending repositories", flush=True)

    repos: dict[str, dict] = {}
    for key in sorted(set(starred) | set(trending)):
        star = starred.get(key)
        trend = trending.get(key)
        canonical = (star or trend)["full_name"]
        trend_evidence = None
        if trend:
            trend_evidence = {
                key: value for key, value in trend.items()
                if key not in {"full_name", "description", "language"}
            }
        repos[canonical] = {
            "full_name": canonical,
            "url": star["url"] if star else f"https://github.com/{canonical}",
            "description": clean_text((star or {}).get("description") or (trend or {}).get("description"), 500) or None,
            "language": (star or {}).get("language") or (LANGUAGE_NAMES[trend["language"]] if trend else None),
            "topics": (star or {}).get("topics") or [],
            "stars": star.get("stars") if star else None,
            "archived": bool((star or {}).get("archived", False)),
            "created_at": (star or {}).get("created_at"),
            "starred_at": (star or {}).get("starred_at"),
            "trend": trend_evidence,
        }

    ordered = {repo["full_name"]: repo for repo in sorted(repos.values(), key=lambda repo: repo["full_name"].casefold())}
    payload = {
        "schema_version": 2,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "window": {"start": rows[0]["date"], "end": rows[-1]["date"]},
        "counts": {
            "starred": len(starred),
            "trending_rows": len(rows),
            "trending_repos": len(trending),
            "repositories": len(ordered),
        },
        "repos": ordered,
    }
    write_gz(config.DATA_DIR / "repos.json.gz", payload)
    print(f"Wrote {len(ordered)} deduplicated repositories", file=sys.stderr)


if __name__ == "__main__":
    main()
