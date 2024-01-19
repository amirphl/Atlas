"""Generate idempotent, multi-category repository pages and navigation."""

from __future__ import annotations

import os
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from . import categories as category_registry
from . import config
from .common import clean_text, read_gz, stars_label, write_text

INDEX_START = "<!-- index:start -->"
INDEX_END = "<!-- index:end -->"
REPOS_START = "<!-- repos:start -->"
REPOS_END = "<!-- repos:end -->"
CATALOG_START = "<!-- catalog:start -->"
CATALOG_END = "<!-- catalog:end -->"

INTROS = {
    "finance": "Quantitative finance, derivatives pricing, and algorithmic trading: libraries, research, and production systems.",
    "finance/quant-finance": "Quantitative research, portfolio and risk tooling, option pricing, algorithmic trading, and market data.",
    "finance/option-pricing": "Derivatives and option pricing, stochastic models, implied volatility, Greeks, and pricing libraries.",
    "finance/algorithmic-trading": "Automated trading, execution engines, strategies, exchange connectivity, and backtesting frameworks.",
    "ai/agentic-coding": "AI coding agents, code assistants, agent frameworks, and tools that autonomously change software.",
    "ai/github-todo-organize/llm": "Large language models, generative AI, inference, retrieval-augmented generation, and prompt tooling.",
    "productivity": "Tools and systems for personal and team productivity.",
    "engineering-practice/software-engineering-productivity": "Developer experience, engineering effectiveness, workflow automation, and software delivery productivity.",
    config.FALLBACK_PATH: "Repositories awaiting a more specific subject assignment.",
}


def leaf_path(target: str) -> Path:
    if target == config.FALLBACK_PATH:
        return config.ROOT / target
    directory = "all-repositories" if target == "github-collections" else "repositories"
    return config.ROOT / target / directory


def classification_paths(decision: dict) -> list[str]:
    if "categories" in decision:
        return list(dict.fromkeys(decision["categories"]))
    return list(dict.fromkeys([decision["primary"], *decision.get("secondary", [])]))


def collect_assignments(repos: dict[str, dict], classification: dict, registry: dict[str, dict]):
    by_key = {name.casefold(): name for name in repos}
    direct: dict[str, dict[str, tuple[str, dict]]] = defaultdict(dict)
    categorized: set[str] = set()
    for classified_name, decision in classification.get("repos", {}).items():
        name = by_key.get(classified_name.casefold())
        if not name:
            continue
        paths = classification_paths(decision)
        if not paths:
            continue
        categorized.add(name)
        for path in paths:
            if path not in registry:
                raise ValueError(f"{name} references unknown category {path}")
            direct[path][name] = (name, repos[name])

    aggregate: dict[str, dict[str, tuple[str, dict]]] = defaultdict(dict)
    for path, items in direct.items():
        for ancestor in category_registry.ancestors(path, registry):
            aggregate[ancestor].update(items)
    return direct, aggregate, categorized


def entry(repo: dict, name: str) -> str:
    bits: list[str] = []
    if repo.get("language"):
        bits.append(repo["language"])
    if repo.get("stars") is not None:
        bits.append(f"★{stars_label(repo.get('stars'))}")
    if repo.get("starred_at"):
        bits.append(f"starred {repo['starred_at'][:7]}")
    trend = repo.get("trend") or {}
    if trend:
        if trend.get("languages"):
            evidence = sorted(
                trend["languages"].items(),
                key=lambda item: (item[1]["best_rank"], item[1]["best_date"], item[0]),
            )[:2]
            details = ", ".join(
                f"{language} #{info['best_rank']} {info['best_date']}" for language, info in evidence
            )
            bits.append(f"trending {details}")
        elif trend.get("best_rank"):
            bits.append(f"trending {trend.get('best_topic', '')} #{trend['best_rank']} {trend.get('best_date', '')}".strip())
        if trend.get("days", 0) > 1:
            bits.append(f"{trend['days']} days")
    description = clean_text(repo.get("description"), 180)
    suffix = f" ({' · '.join(bits)})" if bits else ""
    if description:
        return f"- [{name}]({repo['url']}) — {description}{suffix}"
    return f"- [{name}]({repo['url']}){suffix}"


def sort_key(item: tuple[str, dict]) -> tuple:
    name, repo = item
    trend = repo.get("trend") or {}
    return (
        0 if repo.get("starred_at") else 1,
        trend.get("best_rank") or 999,
        -(repo.get("stars") or 0),
        name.casefold(),
    )


def render_entries(items: list[tuple[str, dict]]) -> str:
    return "\n".join(entry(repo, name) for name, repo in sorted(items, key=sort_key))


def replace_block(text: str, start: str, end: str, body: str) -> str:
    block = f"{start}\n{body.rstrip()}\n{end}"
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.DOTALL)
    if pattern.search(text):
        return pattern.sub(lambda _match: block, text, count=1)
    return text.rstrip() + "\n\n" + block + "\n"


def ensure_category_readme(target: str, registry: dict[str, dict]) -> None:
    readme = config.ROOT / target / "README.md"
    if readme.exists():
        return
    title = registry[target]["title"]
    intro = registry[target].get("description") or INTROS.get(target, f"Repositories and references for {title.lower()}.")
    if target == config.FALLBACK_PATH:
        write_text(readme, f"# {title}\n\n## Overview\n\n{intro}\n")
        return
    write_text(
        readme,
        f"# {title}\n\n<!-- navigation:start -->\n## Browse\n\n"
        f"- [repositories](repositories/README.md)\n\n<!-- navigation:end -->\n\n"
        f"## Overview\n\n{intro}\n",
    )


def add_nav_bullet(target: str, count: int) -> None:
    if target == config.FALLBACK_PATH:
        return
    path = config.ROOT / target / "README.md"
    text = path.read_text(encoding="utf-8")
    href = os.path.relpath(leaf_path(target) / "README.md", path.parent).replace(os.sep, "/")
    bullet = f"- [repositories ({count})]({href})"
    pattern = r"^- \[repositories[^\]]*\]\((?:repositories|all-repositories)/README\.md\)$"
    if re.search(pattern, text, re.MULTILINE):
        text = re.sub(pattern, bullet, text, count=1, flags=re.MULTILINE)
    elif "<!-- navigation:end -->" in text:
        text = text.replace("<!-- navigation:end -->", bullet + "\n\n<!-- navigation:end -->", 1)
    else:
        text = text.rstrip() + "\n\n<!-- navigation:start -->\n## Browse\n\n" + bullet + "\n\n<!-- navigation:end -->\n"
    write_text(path, text)


def insert_nav_bullet(readme: Path, bullet: str, href: str) -> None:
    text = readme.read_text(encoding="utf-8")
    if f"]({href})" in text:
        return
    if "<!-- navigation:end -->" in text:
        text = text.replace("<!-- navigation:end -->", bullet + "\n\n<!-- navigation:end -->", 1)
    else:
        block = f"<!-- navigation:start -->\n## Browse\n\n{bullet}\n\n<!-- navigation:end -->"
        marker = text.find("\n## ")
        text = text.rstrip() + "\n\n" + block + "\n" if marker == -1 else text[:marker] + "\n\n" + block + text[marker:]
    write_text(readme, text)


def sync_navigation(registry: dict[str, dict]) -> None:
    children: dict[str | None, list[str]] = defaultdict(list)
    for path, category in registry.items():
        children[category["parent"]].append(path)
    for path in registry:
        readme = config.ROOT / path / "README.md"
        for child in sorted(children.get(path, []), key=lambda item: registry[item]["title"].casefold()):
            href = os.path.relpath(config.ROOT / child / "README.md", readme.parent).replace(os.sep, "/")
            insert_nav_bullet(readme, f"- [{registry[child]['title']}]({href})", href)
    root = config.ROOT / "README.md"
    for path in sorted(children.get(None, []), key=lambda item: registry[item]["title"].casefold()):
        insert_nav_bullet(root, f"- [{registry[path]['title']}]({path}/README.md)", f"{path}/README.md")
    insert_nav_bullet(root, "- [Repository catalog](#repository-catalog)", "#repository-catalog")


def write_leaf(target: str, items: list[tuple[str, dict]], direct_count: int, registry: dict[str, dict]) -> int:
    directory = leaf_path(target)
    directory.mkdir(parents=True, exist_ok=True)
    readme = directory / "README.md"
    title = registry[target]["title"]
    starred = sum(1 for _name, repo in items if repo.get("starred_at"))
    trending_only = len(items) - starred
    pages = [items[index:index + config.MAX_ENTRIES_PER_PAGE] for index in range(0, len(items), config.MAX_ENTRIES_PER_PAGE)] or [[]]
    summary = [
        f"- {len(items)} unique repositories ({direct_count} assigned directly, {len(items) - direct_count} included from subcategories)",
        f"- Sources: {starred} starred, {trending_only} trending only",
    ]
    if len(pages) == 1:
        summary.append("- [All entries](#all-repositories)")
        body = f"## All repositories\n\n{render_entries(items) or '_No repositories yet._'}"
    else:
        summary.append("- Parts:")
        for index, page in enumerate(pages, 1):
            page_file = f"part-{index}.md"
            summary.append(f"  - [Part {index}]({page_file}) — {len(page)} entries")
            nav = "[Index](README.md)"
            if index > 1:
                nav += f" · [← Part {index - 1}](part-{index - 1}.md)"
            if index < len(pages):
                nav += f" · [Part {index + 1} →](part-{index + 1}.md)"
            write_text(directory / page_file, f"# {title} repositories — part {index}/{len(pages)}\n\n{nav}\n\n{render_entries(page)}\n")
        body = "\n".join(summary)
    for stale in directory.glob("part-*.md"):
        match = re.fullmatch(r"part-(\d+)\.md", stale.name)
        if match and (len(pages) == 1 or int(match.group(1)) > len(pages)):
            stale.unlink()
    text = (
        f"# {title} repositories\n\n"
        "> Each repository appears once per category. Parent categories include all repositories assigned to their subcategories.\n\n"
        f"{INDEX_START}\n## Contents\n\n" + "\n".join(summary) + f"\n\n{INDEX_END}\n\n"
        f"{REPOS_START}\n{body}\n{REPOS_END}\n"
    )
    write_text(readme, text)
    return len(items)


def normalize_nav(text: str) -> str:
    def fix(match: re.Match[str]) -> str:
        body = re.sub(r"\n{3,}", "\n\n", match.group(1))
        while re.search(r"\n- [^\n]+\n\n(?=- )", body):
            body = re.sub(r"\n- [^\n]+\n\n(?=- )", lambda match: match.group(0)[:-1], body)
        body = re.sub(r"(\n#{1,6} [^\n]+)\n(?=- )", r"\1\n\n", body)
        return f"<!-- navigation:start -->{body.rstrip()}\n\n<!-- navigation:end -->"
    return re.sub(r"<!-- navigation:start -->(.*?)<!-- navigation:end -->", fix, text, flags=re.DOTALL)


def write_root_catalog(counts: dict[str, int], categorized: int, total: int, registry: dict[str, dict]) -> None:
    lines = [
        "## Repository catalog",
        "",
        f"{categorized:,} of {total:,} collected repositories categorized. "
        "Categories include repositories from all of their subcategories. "
        "[Data, commands, and methodology](docs/github/README.md).",
        "",
    ]
    children: dict[str | None, list[str]] = defaultdict(list)
    for path, category in registry.items():
        children[category["parent"]].append(path)

    def add_tree(path: str, depth: int) -> None:
        indent = "  " * depth
        target = leaf_path(path).relative_to(config.ROOT).as_posix()
        lines.append(f"{indent}- [{registry[path]['title']}]({target}/README.md) — {counts.get(path, 0):,}")
        for child in sorted(children.get(path, []), key=lambda item: registry[item]["title"].casefold()):
            add_tree(child, depth + 1)

    for root in sorted(children.get(None, []), key=lambda item: registry[item]["title"].casefold()):
        lines.extend([f"### {registry[root]['title']}", ""])
        add_tree(root, 0)
        lines.append("")
    block = f"{CATALOG_START}\n" + "\n".join(lines).rstrip() + f"\n{CATALOG_END}"
    root_readme = config.ROOT / "README.md"
    text = replace_block(root_readme.read_text(encoding="utf-8"), CATALOG_START, CATALOG_END, "\n".join(lines))
    write_text(root_readme, text)


def write_methodology(payload: dict, classification: dict, categorized: int, registry: dict[str, dict]) -> None:
    manifest = {}
    manifest_path = config.DATA_DIR / "trending-manifest.json.gz"
    if manifest_path.exists():
        manifest = read_gz(manifest_path)
    window = manifest.get("window", payload.get("window", {}))
    counts = payload.get("counts", {})
    missing = manifest.get("missing", [])
    ai_processed = sum(1 for decision in classification.get("repos", {}).values() if decision.get("source") == "ai")
    source = manifest.get("source", f"https://github.com/{config.TRENDING_SOURCE}")
    rows = [
        "# GitHub repository catalog",
        "",
        f"Generated {datetime.now().astimezone().strftime('%Y-%m-%d')}. "
        "Repositories are searchable through the nested category pages linked from the root README. "
        "A repository can appear in multiple categories, and every parent includes all descendants.",
        "",
        "## Sources and coverage",
        "",
        f"- **Starred repositories:** all repositories returned by authenticated GitHub REST `/user/starred` for `{config.STAR_USER}`; {counts.get('starred', 0):,} in this snapshot.",
        f"- **Daily GitHub Trending:** [{config.TRENDING_SOURCE}]({source}), with gaps filled from [{config.TRENDING_FALLBACK_SOURCE}](https://github.com/{config.TRENDING_FALLBACK_SOURCE}), using the Python, Go, Rust, and C++ lists for {window.get('start', '?')} through {window.get('end', '?')}.",
        f"- **Deduplicated input:** {len(payload.get('repos', {})):,} repositories; {counts.get('trending_rows', 0):,} archived trending entries before deduplication.",
        f"- **Assigned in the catalog:** {categorized:,}; **AI processed:** {ai_processed:,}; **remaining for AI:** {max(0, len(payload.get('repos', {})) - ai_processed):,} repositories.",
        f"- **Missing upstream day/language lists:** {len(missing):,}. The complete list is in `data/trending-source.json`.",
        "",
        "No daily index is generated. Dates and ranks are retained as evidence on repository entries.",
        "",
        "## Initial setup",
        "",
        "Run from the repository root. GitHub CLI authentication is required for starred repositories:",
        "",
        "```bash",
        "gh auth login",
        "python3 -m scripts.github.fetch_starred",
        "python3 -m scripts.github.fetch_trending",
        "python3 -m scripts.github.enrich",
        "codex login",
        "```",
        "",
        "The trending collector uses cached source archives. Set `ATLAS_GITHUB_USER` to override the configured account label.",
        "",
        "## Run one resumable AI batch",
        "",
        "```bash",
        "python3 -m scripts.github.categorize --batch-size 50",
        "```",
        "",
        "Repeat that exact command until it reports zero remaining. Increase `--batch-size` if desired. "
        "Each run selects the next unprocessed repositories, sends them to `codex exec`, applies all returned categories, regenerates and validates the README pages, and only then saves the checkpoint.",
        "",
        "To inspect progress without calling the AI:",
        "",
        "```bash",
        "python3 -m scripts.github.categorize --status",
        "python3 -m scripts.github.validate",
        "```",
        "",
        "An interrupted run leaves `data/pending-batch.json` and, when available, its validated AI response. "
        "The next command reuses that response and reapplies the same batch. Generated pages are rebuilt from the full assignment map, so retries do not duplicate entries or skip repositories.",
        "",
        "## Categories",
        "",
        "`categories.json` stores titles and logical parents. The AI is instructed to reuse these categories and may propose new nested subcategories. "
        "Option Pricing and Algorithmic Trading roll up into Quantitative Finance; Agentic Coding, Large Language Models, Productivity, and Software Engineering Productivity are predefined.",
        "",
        "## Data files",
        "",
        "- `data/starred.json.gz`: starred repository snapshot.",
        "- `data/daily-<year>.json.gz`: normalized daily language/rank rows.",
        "- `data/repos.json.gz`: one record per deduplicated repository.",
        "- `data/classification.json.gz`: all direct category assignments.",
        "- `data/checkpoint.json`: processed repository IDs and last committed batch.",
        "- `data/pending-batch.json`: active batch and saved AI output, if a run is interrupted.",
        "- `categories.json`: editable category registry.",
        "",
        "Raw downloads and starred pages are cached in `~/.cache/atlas-github/` (override with `ATLAS_GITHUB_CACHE`).",
        "",
    ]
    write_text(config.ROOT / "docs" / "github" / "README.md", "\n".join(rows))


def build(repo_payload: dict | None = None, classification: dict | None = None, registry: dict[str, dict] | None = None) -> dict:
    repo_payload = repo_payload or read_gz(config.DATA_DIR / "repos.json.gz")
    classification = classification or read_gz(config.DATA_DIR / "classification.json.gz")
    registry = registry or category_registry.load()
    repos = repo_payload["repos"]
    direct, aggregate, categorized = collect_assignments(repos, classification, registry)
    for target in registry:
        ensure_category_readme(target, registry)
    counts: dict[str, int] = {}
    for target in registry:
        items = list(aggregate.get(target, {}).values())
        counts[target] = write_leaf(target, items, len(direct.get(target, {})), registry)
        add_nav_bullet(target, counts[target])
    sync_navigation(registry)
    for readme in config.ROOT.rglob("README.md"):
        if ".git" in readme.parts:
            continue
        original = readme.read_text(encoding="utf-8")
        updated = normalize_nav(original)
        updated = re.sub(r"\n{3,}", "\n\n", updated)
        if updated != original:
            write_text(readme, updated)
    write_root_catalog(counts, len(categorized), len(repos), registry)
    write_methodology(repo_payload, classification, len(categorized), registry)
    print(f"Wrote {len(registry)} category pages covering {sum(counts.values()):,} category assignments over {len(categorized):,} repositories")
    return {"counts": counts, "categorized": len(categorized), "total": len(repos)}


def main() -> None:
    build()


if __name__ == "__main__":
    main()
