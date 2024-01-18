"""Shared helpers for the GitHub catalog pipeline."""

from __future__ import annotations

import gzip
import http.client
import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Iterator

from . import config

API = "https://api.github.com"
CLICKHOUSE = "https://play.clickhouse.com/"


def github_token() -> str:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token
    try:
        return subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:  # pragma: no cover
        raise SystemExit("No GitHub token. Run `gh auth login` or set GITHUB_TOKEN.") from exc


def _request(url: str, *, data: bytes | None = None, headers: dict[str, str] | None = None,
             timeout: int = 120) -> tuple[int, dict[str, str], bytes]:
    req = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), exc.read()
    except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:  # network blip
        return 0, {}, str(exc).encode()


def api_get(path: str, *, params: dict[str, Any] | None = None, accept: str = "application/vnd.github+json",
            retries: int = 6) -> tuple[Any, dict[str, str]]:
    """GET a GitHub API path, honouring rate limits. Returns (json, headers)."""
    url = f"{API}{path}"
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    headers = {
        "Accept": accept,
        "Authorization": f"Bearer {github_token()}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "atlas-catalog",
    }
    for attempt in range(retries):
        status, resp_headers, body = _request(url, headers=headers)
        if status == 200:
            return json.loads(body), resp_headers
        if status in (403, 429):
            reset = resp_headers.get("X-RateLimit-Reset") or resp_headers.get("Retry-After")
            wait = 60.0
            if reset and str(reset).isdigit():
                wait = max(5.0, float(reset) - time.time() + 2)
            print(f"  rate limited ({status}); sleeping {wait:.0f}s", flush=True)
            time.sleep(min(wait, 3600))
            continue
        if status == 404:
            return None, resp_headers
        if status == 0 or status >= 500:
            time.sleep(2 ** attempt)
            continue
        raise RuntimeError(f"GitHub API {status} for {url}: {body[:300]!r}")
    raise RuntimeError(f"GitHub API exhausted retries for {url}")


def clickhouse(query: str, *, retries: int = 5, timeout: int = 300) -> bytes:
    """Run a read-only query on the public ClickHouse playground."""
    url = f"{CLICKHOUSE}?user=play"
    for attempt in range(retries):
        status, _headers, body = _request(
            url,
            data=query.encode(),
            headers={"User-Agent": "atlas-catalog"},
            timeout=timeout,
        )
        if status == 200:
            return body
        if status == 0 or status >= 500:
            time.sleep(3 * (attempt + 1))
            continue
        raise RuntimeError(f"ClickHouse {status}: {body[:500]!r}")
    raise RuntimeError("ClickHouse query exhausted retries")


def clickhouse_json(query: str) -> Any:
    return json.loads(clickhouse(query))


def iter_tsv(body: bytes) -> Iterator[list[str]]:
    for line in body.decode().splitlines():
        if line:
            yield line.split("\t")


def read_gz(path: Path) -> Any:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def write_gz(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    tmp.replace(path)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def cache_path(*parts: str) -> Path:
    path = config.CACHE.joinpath(*parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def is_spam(full_name: str, description: str | None) -> bool:
    if full_name.lower() in config.SPAM_ALLOWLIST:
        return False
    name = full_name.split("/", 1)[-1]
    if config.SPAM_NAME_PATTERN.search(name):
        return True
    blob = f"{name} {description or ''}"
    return any(pattern.search(blob) for pattern in config.SPAM_PATTERNS)


def stars_label(count: int | None) -> str:
    if not count:
        return "0"
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}M"
    if count >= 10_000:
        return f"{count / 1000:.0f}k"
    if count >= 1000:
        return f"{count / 1000:.1f}k"
    return str(count)


def clean_text(value: str | None, limit: int = 140) -> str:
    if not value:
        return ""
    text = " ".join(value.split())
    text = text.replace("|", "/")
    if len(text) > limit:
        cutoff = text[:limit].rsplit(" ", 1)[0]
        text = f"{cutoff}…"
    return text


def partial_months(monthly: dict[str, int]) -> set[str]:
    """Months whose WatchEvent volume is well below the recent normal coverage.

    GitHub's public event archive loses `WatchEvent` coverage in bursts, so a
    month is flagged when its daily star-event rate falls below 70% of the
    median of the six busiest months in the preceding two years.
    """
    import calendar

    per_day: dict[str, float] = {}
    for month, count in monthly.items():
        year, mon = (int(part) for part in month[:7].split("-"))
        per_day[month] = count / calendar.monthrange(year, mon)[1]

    months = sorted(per_day)
    partial: set[str] = set()
    for index, month in enumerate(months):
        history = [per_day[m] for m in months[max(0, index - 24):index]]
        if len(history) < 3:
            continue
        top = sorted(history)[-6:]
        reference = top[len(top) // 2]
        if per_day[month] < reference * 0.7:
            partial.add(month)
    return partial
