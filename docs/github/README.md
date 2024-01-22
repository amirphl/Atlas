# GitHub repository catalog

Generated 2026-12-12. Repositories are searchable through the nested category pages linked from the root README. A repository can appear in multiple categories, and every parent includes all descendants.

## Sources and coverage

- **Starred repositories:** all repositories returned by authenticated GitHub REST `/user/starred` for `amirphl`; 5,672 in this snapshot.
- **Daily GitHub Trending:** [larsbijl/trending_archive](https://github.com/larsbijl/trending_archive), with gaps filled from [antonkomarev/github-trending-archive](https://github.com/antonkomarev/github-trending-archive), using the Python, Go, Rust, and C++ lists for 2021-12-12 through 2026-12-11.
- **Deduplicated input:** 16,182 repositories; 161,377 archived trending entries before deduplication.
- **Assigned in the catalog:** 9,660; **AI processed:** 2; **remaining for AI:** 16,180 repositories.
- **Missing upstream day/language lists:** 24. The complete list is in `data/trending-source.json`.

No daily index is generated. Dates and ranks are retained as evidence on repository entries.

## Initial setup

Run from the repository root. GitHub CLI authentication is required for starred repositories:

```bash
gh auth login
python3 -m scripts.github.fetch_starred
python3 -m scripts.github.fetch_trending
python3 -m scripts.github.enrich
codex login
```

The trending collector uses cached source archives. Set `ATLAS_GITHUB_USER` to override the configured account label.

## Run one resumable AI batch

```bash
python3 -m scripts.github.categorize --batch-size 50
```

Repeat that exact command until it reports zero remaining. Increase `--batch-size` if desired. Each run selects the next unprocessed repositories, sends them to `codex exec`, applies all returned categories, regenerates and validates the README pages, and only then saves the checkpoint.

To inspect progress without calling the AI:

```bash
python3 -m scripts.github.categorize --status
python3 -m scripts.github.validate
```

An interrupted run leaves `data/pending-batch.json` and, when available, its validated AI response. The next command reuses that response and reapplies the same batch. Generated pages are rebuilt from the full assignment map, so retries do not duplicate entries or skip repositories.

## Categories

`categories.json` stores titles and logical parents. The AI is instructed to reuse these categories and may propose new nested subcategories. Option Pricing and Algorithmic Trading roll up into Quantitative Finance; Agentic Coding, Large Language Models, Productivity, and Software Engineering Productivity are predefined.

## Data files

- `data/starred.json.gz`: starred repository snapshot.
- `data/daily-<year>.json.gz`: normalized daily language/rank rows.
- `data/repos.json.gz`: one record per deduplicated repository.
- `data/classification.json.gz`: all direct category assignments.
- `data/checkpoint.json`: processed repository IDs and last committed batch.
- `data/pending-batch.json`: active batch and saved AI output, if a run is interrupted.
- `categories.json`: editable category registry.

Raw downloads and starred pages are cached in `~/.cache/atlas-github/` (override with `ATLAS_GITHUB_CACHE`).
