"""Category registry and logical hierarchy for the repository catalog."""

from __future__ import annotations

import json
import re

from . import config
from .common import load_json, write_text

REGISTRY = config.DATA_DIR.parent / "categories.json"
PATH_RE = re.compile(r"^[a-z0-9][a-z0-9-]*(?:/[a-z0-9][a-z0-9-]*)*$")
ROOT_TITLES = {
    "ai": "AI",
    "finance": "Finance",
    "blockchain": "Blockchain",
    "data": "Data",
    "languages": "Languages",
    "software-architecture": "Software Architecture",
    "security": "Security",
    "web-and-runtime": "Web & Runtime",
    "engineering-practice": "Engineering Practice",
    "algorithms-and-competitive-programming": "Algorithms & Competitive Programming",
    "learning-library": "Learning Library",
    "github-collections": "GitHub Collections",
    "career": "Career",
    "business": "Business",
    "people": "People",
    "research": "Research",
    "locomotive": "Locomotive",
    "vpn": "VPN",
    "productivity": "Productivity",
}
PARENT_OVERRIDES = {
    "finance/option-pricing": "finance/quant-finance",
    "finance/algorithmic-trading": "finance/quant-finance",
    "ai/agentic-coding": "ai/github-todo-organize",
    "ai/github-todo-organize/code-assistant": "ai/agentic-coding",
}


def valid_path(path: str) -> bool:
    return bool(PATH_RE.fullmatch(path)) and "repositories" not in path.split("/")[:-1]


def default_parent(path: str) -> str | None:
    if "/" not in path:
        return None
    return PARENT_OVERRIDES.get(path, path.rsplit("/", 1)[0])


def defaults() -> dict[str, dict]:
    result: dict[str, dict] = {}
    for path, title in config.TARGETS.items():
        result[path] = {"path": path, "title": title, "parent": default_parent(path), "description": ""}
    for path in list(result):
        parent = result[path]["parent"]
        while parent:
            if parent not in result:
                result[parent] = {
                    "path": parent,
                    "title": ROOT_TITLES.get(parent, parent.rsplit("/", 1)[-1].replace("-", " ").title()),
                    "parent": default_parent(parent),
                    "description": "",
                }
            parent = result[parent]["parent"]
    return result


def validate(registry: dict[str, dict]) -> None:
    for path, category in registry.items():
        if not valid_path(path) or category.get("path") != path:
            raise ValueError(f"Invalid category path: {path!r}")
        if not category.get("title"):
            raise ValueError(f"Category {path} needs a title")
        parent = category.get("parent")
        if parent is not None and parent not in registry:
            raise ValueError(f"Category {path} has unknown parent {parent}")
        seen = {path}
        while parent:
            if parent in seen:
                raise ValueError(f"Category cycle involving {path}")
            seen.add(parent)
            parent = registry[parent]["parent"]


def load(extra: dict[str, dict] | None = None) -> dict[str, dict]:
    registry = defaults()
    saved = load_json(REGISTRY, {"categories": []})
    for category in saved.get("categories", []):
        path = category["path"]
        base = registry.get(path, {"path": path, "parent": default_parent(path), "description": ""})
        registry[path] = {**base, **category}
    for path, category in (extra or {}).items():
        base = registry.get(path, {"path": path, "parent": default_parent(path), "description": ""})
        registry[path] = {**base, **category, "path": path}
    validate(registry)
    return dict(sorted(registry.items()))


def save(registry: dict[str, dict]) -> None:
    validate(registry)
    ordered = [registry[path] for path in sorted(registry)]
    write_text(REGISTRY, json.dumps({"version": 1, "categories": ordered}, indent=2, ensure_ascii=False) + "\n")


def ancestors(path: str, registry: dict[str, dict]):
    current: str | None = path
    while current:
        yield current
        current = registry[current]["parent"]


def new_category(path: str, title: str, description: str = "") -> dict:
    if not valid_path(path):
        raise ValueError(f"Invalid new category path: {path}")
    parent = default_parent(path)
    if parent is None:
        raise ValueError("New top-level categories must be added to the registry manually")
    return {"path": path, "title": title.strip(), "parent": parent, "description": description.strip()}
