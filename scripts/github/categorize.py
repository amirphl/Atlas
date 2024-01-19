"""Categorize the next unprocessed repository batch with Codex and commit it safely."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import build_docs, categories, config
from .common import load_json, read_gz, write_gz, write_text

PENDING = config.DATA_DIR / "pending-batch.json"
CHECKPOINT = config.DATA_DIR / "checkpoint.json"
SCHEMA = {
    "type": "object",
    "properties": {
        "assignments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "repository": {"type": "string"},
                    "categories": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["repository", "categories"],
                "additionalProperties": False,
            },
        },
        "new_categories": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                },
                "required": ["path", "title", "description"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["assignments", "new_categories"],
    "additionalProperties": False,
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_json(path: Path, payload: dict) -> None:
    write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def batch_id(names: list[str]) -> str:
    return hashlib.sha256("\n".join(name.casefold() for name in names).encode()).hexdigest()[:20]


def load_checkpoint(repo_names: list[str]) -> dict:
    saved = load_json(CHECKPOINT, {}) or {}
    current = {name.casefold(): name for name in repo_names}
    processed = sorted(
        (current[name.casefold()] for name in saved.get("processed", []) if name.casefold() in current),
        key=str.casefold,
    )
    return {**saved, "processed": processed}


def load_classification(repo_names: list[str]) -> dict:
    path = config.DATA_DIR / "classification.json.gz"
    if not path.exists():
        return {"schema_version": 2, "repos": {}}
    saved = read_gz(path)
    canonical = {name.casefold(): name for name in repo_names}
    result: dict[str, dict] = {}
    for name, decision in saved.get("repos", {}).items():
        current_name = canonical.get(name.casefold())
        if not current_name:
            continue
        paths = build_docs.classification_paths(decision)
        result[current_name] = {
            "categories": paths,
            "source": decision.get("source", "legacy" if "primary" in decision else "ai"),
            "categorized_at": decision.get("categorized_at") or saved.get("generated_at"),
        }
    return {"schema_version": 2, "repos": result}


def prompt_for(pending: dict) -> str:
    registry = pending["category_snapshot"]
    category_lines = "\n".join(
        f"- {path}: {category['title']}" + (f" (parent: {category['parent']})" if category.get("parent") else "")
        for path, category in sorted(registry.items())
    )
    inputs = [{"repository": name, **pending["input"][name]} for name in pending["repositories"]]
    return f"""Classify each GitHub repository into every relevant category. Use the metadata only; do not use tools or edit files.

Rules:
- Return one assignment for every input repository, with no extra repositories.
- Reuse existing category paths whenever they fit. Multiple categories are encouraged when genuinely relevant.
- Create a new nested subcategory only when no existing category fits well. Put its definition in new_categories with a clear title and short description. New paths must be lowercase slugs beneath an existing category.
- Use github-collections/repositories (Uncategorized) when no subject category is supportable.
- Language categories are added automatically, so focus on subject, purpose, and domain.
- Return JSON matching the supplied schema. Do not wrap it in Markdown.

Existing categories:
{category_lines}

Repositories:
{json.dumps(inputs, ensure_ascii=False)}
"""


def call_codex(pending: dict, model: str | None) -> dict:
    executable = os.environ.get("ATLAS_CODEX", "codex")
    if not shutil.which(executable):
        raise SystemExit("Codex CLI is required. Install it and run `codex login`, or set ATLAS_CODEX to its path.")
    config.CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="categorize-", dir=config.CACHE) as directory:
        schema_path = Path(directory) / "schema.json"
        output_path = Path(directory) / "response.json"
        schema_path.write_text(json.dumps(SCHEMA), encoding="utf-8")
        command = [
            executable, "exec", "--ephemeral", "--sandbox", "read-only",
            "--cd", str(config.ROOT), "--output-schema", str(schema_path),
            "--output-last-message", str(output_path),
        ]
        selected_model = model or os.environ.get("ATLAS_CODEX_MODEL")
        if selected_model:
            command.extend(["--model", selected_model])
        command.append("-")
        print(f"Sending {len(pending['repositories'])} repositories to Codex", flush=True)
        result = subprocess.run(command, input=prompt_for(pending), text=True)
        if result.returncode != 0:
            raise RuntimeError(f"Codex exited with status {result.returncode}; batch {pending['batch_id']} is still pending")
        if not output_path.is_file():
            raise RuntimeError("Codex did not write its final response")
        return json.loads(output_path.read_text(encoding="utf-8"))


def validate_response(pending: dict, response: dict) -> tuple[dict[str, list[str]], dict[str, dict]]:
    if not isinstance(response, dict) or set(response) != {"assignments", "new_categories"}:
        raise ValueError("AI response must contain only assignments and new_categories")
    expected = {name.casefold(): name for name in pending["repositories"]}
    registry = pending["category_snapshot"]
    additions: dict[str, dict] = {}
    for item in response["new_categories"]:
        path = item["path"]
        if path in registry or path in additions:
            raise ValueError(f"New category already exists: {path}")
        addition = categories.new_category(path, item["title"], item.get("description", ""))
        if addition["parent"] not in registry and addition["parent"] not in additions:
            raise ValueError(f"New category {path} needs an existing parent")
        additions[path] = addition
    combined = categories.load(additions)

    assignments: dict[str, list[str]] = {}
    for item in response["assignments"]:
        key = item["repository"].casefold()
        if key not in expected:
            raise ValueError(f"AI returned unexpected repository {item['repository']}")
        if key in assignments:
            raise ValueError(f"AI returned duplicate assignment for {item['repository']}")
        paths = list(dict.fromkeys(item["categories"]))
        if not paths:
            raise ValueError(f"No category returned for {item['repository']}")
        unknown = [path for path in paths if path not in combined]
        if unknown:
            raise ValueError(f"Unknown categories for {item['repository']}: {unknown}")
        assignments[key] = paths
    missing = sorted(set(expected) - set(assignments))
    if missing:
        raise ValueError(f"AI omitted repositories: {missing[:5]}")
    return assignments, additions


def automatic_language(repo: dict) -> str | None:
    return config.LANG_PATHS.get((repo.get("language") or "").lower())


def save_pending(pending: dict) -> None:
    write_json(PENDING, pending)


def run_batch(size: int, model: str | None = None, response_file: str | None = None) -> None:
    if size < 1:
        raise SystemExit("--batch-size must be positive")
    payload = read_gz(config.DATA_DIR / "repos.json.gz")
    repos = payload["repos"]
    names = sorted(repos, key=str.casefold)
    checkpoint = load_checkpoint(names)
    processed = set(checkpoint["processed"])
    pending = load_json(PENDING)

    if pending and pending.get("batch_id") == checkpoint.get("last_batch") and set(pending["repositories"]).issubset(processed):
        PENDING.unlink()
        pending = None
        print(f"Recovered completed batch {checkpoint['last_batch']}")
    if pending is None:
        remaining = [name for name in names if name not in processed]
        if not remaining:
            print(f"Complete: {len(processed)} processed, 0 remaining")
            return
        selected = remaining[:size]
        registry = categories.load()
        pending = {
            "version": 1,
            "batch_id": batch_id(selected),
            "created_at": now(),
            "repositories": selected,
            "category_snapshot": registry,
            "input": {
                name: {
                    "description": repos[name].get("description"),
                    "language": repos[name].get("language"),
                    "topics": repos[name].get("topics") or [],
                    "starred": bool(repos[name].get("starred_at")),
                    "trending": repos[name].get("trend"),
                }
                for name in selected
            },
            "response": None,
        }
        save_pending(pending)
        print(f"Prepared batch {pending['batch_id']}: {len(selected)} repositories; {len(remaining) - len(selected)} remain after it")
    else:
        print(f"Resuming pending batch {pending['batch_id']} ({len(pending['repositories'])} repositories)")

    response = pending.get("response")
    if response is None:
        if response_file:
            response = json.loads(Path(response_file).read_text(encoding="utf-8"))
        else:
            response = call_codex(pending, model)
        assignments, additions = validate_response(pending, response)
        pending["response"] = response
        save_pending(pending)
    else:
        assignments, additions = validate_response(pending, response)
        print("Reusing the saved AI response")

    classification = load_classification(names)
    timestamp = now()
    for name in pending["repositories"]:
        paths = assignments[name.casefold()]
        language = automatic_language(repos[name])
        if language:
            paths.append(language)
        classification["repos"][name] = {
            "categories": list(dict.fromkeys(paths)),
            "source": "ai",
            "categorized_at": timestamp,
        }
    classification["generated_at"] = timestamp
    prospective_categories = categories.load(additions)

    build_docs.build(payload, classification, prospective_categories)
    from . import validate
    validate.check_catalog(payload, classification, prospective_categories)

    write_gz(config.DATA_DIR / "classification.json.gz", classification)
    categories.save(prospective_categories)
    completed = sorted(processed | set(pending["repositories"]), key=str.casefold)
    write_json(CHECKPOINT, {
        "version": 1,
        "updated_at": now(),
        "last_batch": pending["batch_id"],
        "processed": completed,
        "processed_count": len(completed),
        "remaining": len(names) - len(completed),
    })
    PENDING.unlink()
    print(f"Committed batch {pending['batch_id']}: {len(completed)} processed, {len(names) - len(completed)} remaining")


def status() -> None:
    payload = read_gz(config.DATA_DIR / "repos.json.gz")
    names = sorted(payload["repos"], key=str.casefold)
    checkpoint = load_checkpoint(names)
    processed = set(checkpoint["processed"])
    print(f"Repositories: {len(names)}")
    print(f"Processed: {len(processed)}")
    print(f"Remaining: {len(names) - len(processed)}")
    print(f"Last committed batch: {checkpoint.get('last_batch') or 'none'}")
    pending = load_json(PENDING)
    if pending:
        print(f"Pending batch: {pending['batch_id']} ({len(pending['repositories'])} repositories; AI response {'saved' if pending.get('response') else 'not saved'})")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--model", help="Codex model override (or set ATLAS_CODEX_MODEL)")
    parser.add_argument("--response-file", help=argparse.SUPPRESS)
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args(argv)
    if args.status:
        status()
        return
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    lock_path = config.DATA_DIR / "categorize.lock"
    with lock_path.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SystemExit("Another categorization batch is already running") from exc
        run_batch(args.batch_size, args.model, args.response_file)


if __name__ == "__main__":
    main()
