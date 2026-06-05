# cheap-research

A Claude skill for iterative deep research with full-page scraping, rerank, freshness filtering, cross-validation, and footnote-cited Markdown + minimal HTML output.

Calls **Firecrawl** and/or **Exa** directly via REST through a bundled Python CLI — **no MCP server install, no provider tool schemas in any context window**, hence "cheap". Runs in a subagent by default so scraped pages stay out of the main chat.

## Why

`WebFetch` returns the raw HTML of a single URL — on JS-heavy pages it grabs a shell with no content. `WebSearch` returns snippet previews. The combination misses 60–90% of what's actually on a page.

This skill orchestrates the iterative loop a human researcher runs: decompose the question into sub-questions → search broadly → rerank for relevance/authority/freshness → scrape full pages → reflect on gaps → iterate → cross-validate claims → synthesize with citations → render a clean reader view.

## Install

1. Download [`cheap-research.skill`](./cheap-research.skill) (or build one yourself: `zip -r cheap-research.skill cheap-research/ -x outputs/* -x scripts/.env`)
2. In Claude Desktop (Cowork mode) or Claude Code, open the file. Click **Save skill**.
3. Trigger by asking: *"do deep research on X"*, *"investigate Y"*, *"cheap research Z"* — in any language.

First time the skill runs, it'll prompt you to drop an API key into `scripts/.env`. Either provider works on its own:

- **Exa** (recommended, easier signup, 1000 free requests/month): [dashboard.exa.ai/api-keys](https://dashboard.exa.ai/api-keys)
- **Firecrawl** (better on paywalled pages, 500 free credits/month): [firecrawl.dev/app/api-keys](https://www.firecrawl.dev/app/api-keys)

If both are set, Firecrawl is primary and Exa is the failover for rate limits / credit exhaustion.

## Usage

Once the key is set, just ask:

```
do deep research on best electric kettles under $100 in 2026
investigate the EU AI Act and how it affects small startups
сделай ресерч по платёжным системам в Юго-Восточной Азии
```

Optional flags parsed from the prompt:

| Flag | Default | Meaning |
|---|---|---|
| `--depth` | `standard` | `quick` (≤8 URLs, 1 reflection), `standard` (≤15, 3), `deep` (≤30, 5) |
| `--model` | from depth | `fast` / `balanced` / `smart` model tier for the research subagent |
| `--date-from` | `1y` | Freshness cutoff: `30d`, `6m`, `1y`, `3y`, `none` |
| `--lang` | auto | `ru`, `en`, `auto` — query + report language |
| `--region` | auto | Geo: `us`, `ru`, `de`, `global` |
| `--output` | `both` | `md`, `html`, `both`, `json` |
| `--seed-urls` | none | CSV URLs to always scrape |
| `--exclude-domains` | none | CSV domains to drop |
| `--min-sources-per-claim` | 2 | Cross-validation threshold |

Example: `cheap research GLP-1 weight maintenance studies --depth=deep --date-from=6m`.

## What you get

```
outputs/<slug>/
├── plan.md              # the sub-questions Claude investigated
├── sources.json         # url → file → metadata index
├── sources/             # full scraped Markdown per source
├── report.md            # synthesised findings with footnote citations
├── report.html          # Obsidian-style reader view
└── run.log              # one line per phase
```

`report.md` + `report.html` are the deliverables. The rest is audit trail — you can verify any claim against the raw scraped source.

## Architecture (the "cheap" bit)

```
Main chat            Subagent context             User's filesystem
─────────            ────────────────             ─────────────────

cheap-research       Run phases 1–7 of            scripts/.env       ← API keys
SKILL.md (8KB)       the skill. Inside:           outputs/<slug>/    ← audit trail
   │                  - bash dr.py search                            ← deliverables
   │                  - LLM rerank                                       
   │                  - bash dr.py scrape
   │                  - LLM reflect / cross-validate
   │                  - LLM synthesize
   │                  - bash render_html.py
   ▼
Spawn Agent({         Returns: report paths
  model: <tier>,      + 3-line summary
  prompt: ...})
   ▼
present_files
```

- **Why no MCP?** Firecrawl and Exa REST APIs are 4 lines of Python each. Wrapping them in MCP would add ~3KB of tool schemas to every message in the session, even when the skill isn't being used. With REST + a bundled CLI (`scripts/dr.py`), there's zero schema overhead.
- **Why subagent by default?** Each scraped page is 5–10KB. With 15–30 sources, that's 100–300KB of raw markdown that would otherwise live in the main chat. The subagent absorbs it and returns only the final report paths + a short summary.
- **Why tier-based model selection?** Different phases need different smarts. Rerank is mechanical (small model is fine). Synthesis benefits from a stronger model. By passing `model: fast|balanced|smart` to the Agent spawn instead of inheriting the parent's model, a `--depth=quick` run on Haiku-class costs ~10× less than the same run inheriting Sonnet/Opus.

## Repo layout

```
cheap-research/
├── SKILL.md                          # always loaded when skill triggers
├── references/                       # loaded on demand
│   ├── first-run.md                  #   only when no API key
│   ├── subagent-mode.md              #   before Phase 0 in subagent mode
│   ├── failures.md                   #   when a phase blows up
│   ├── prompts.md                    #   exact prompts for Plan/Rerank/Reflect/Synthesize
│   ├── cross-validation.md           #   Phase 5 details
│   └── output-format.md              #   Phase 6 skeleton
├── assets/
│   └── report-template.html          # Obsidian-style HTML template
└── scripts/
    ├── dr.py                         # search / scrape / find-similar CLI
    ├── setup_keys.py                 # interactive key setup (GUI + TUI)
    ├── render_html.py                # md → html
    └── launchers/                    # double-clickable setup helpers
        ├── setup_cheap_research.bat
        ├── setup_cheap_research.command
        └── setup_cheap_research.sh
```

Total: ~12 files, ~100KB. Only `SKILL.md` (~9KB ≈ 2k tokens) is loaded into context when the skill triggers; references load on demand.

## Requirements

- Python 3.10+ (stdlib only — no `pip install`)
- For setup GUI on Linux: `python3-tk` (`sudo apt install python3-tk`)
- A free Firecrawl or Exa API key (links above)

## License

MIT
