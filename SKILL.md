---
name: cheap-research
description: >-
  Iterative deep research with full-page scraping, rerank, freshness filtering,
  cross-validation, footnote-cited Markdown + minimal HTML output. Uses
  Firecrawl and/or Exa via a bundled REST CLI — no MCP install, no provider
  schemas in any context, hence "cheap". Triggers on "deep research",
  "cheap research", "deep dive", "investigate X", "research with sources", or
  any multi-source synthesis where WebFetch returns shallow/stale data. Any
  language. Runs in a SUBAGENT by default so scraped pages stay out of the
  main chat. Not for one-shot single-page summaries — use WebFetch for that.
---

# Cheap Research

Iterative Perplexity-Deep-Research-style loop: plan → search → rerank → scrape full pages → reflect on gaps → cross-validate → synthesize with citations → render HTML. Search/scrape goes through `scripts/dr.py` (stdlib, REST under the hood), so there's no MCP install and no provider tool schemas in any context. Runs in a subagent by default.

## Use it when

- The user asks for "deep research", "deep dive", "investigate this", "report on X with sources" (any language)
- The answer needs multiple sources cross-checked and synthesized
- WebFetch / WebSearch returned shallow snippets or stale data

Don't use for single-page summaries (use WebFetch), questions answerable from training, or topics with < 5 useful sources (ask for seed URLs first).

## First-run setup (before Phase 0)

Check status:

```bash
python scripts/dr.py status
```

If `firecrawl_configured` or `exa_configured` is true → Phase 0.

If both false:

```bash
python scripts/setup_keys.py --init-env
```

This creates `scripts/.env` with placeholder lines. Then present that file to the user:

```
present_files([{"file_path": "<host absolute path to scripts/.env>"}])
```

Then send this chat message (translate language; keep URLs verbatim):

> Open the file I just sent, paste your key after `EXA_API_KEY=` (or `FIRECRAWL_API_KEY=` if it starts with `fc-`), save. Say "done" when ready.
>
> No key yet? Get a free one — only need ONE:
> - Exa: https://dashboard.exa.ai/api-keys (1000 free/mo)
> - Firecrawl: https://www.firecrawl.dev/app/api-keys (500 free/mo, starts with `fc-`)

Wait for "done", then verify with `python scripts/dr.py status`. If configured → Phase 0.

Fallback paths (chat-paste, launcher) live in `references/first-run.md` for when the user explicitly refuses the file flow.

## Run mode

**Subagent (default for `--depth=standard` / `--depth=deep`):** main Claude does Phase 0 only, gets thumbs-up on sub-questions via `AskUserQuestion`, spawns an `Agent` for Phase 1–7. Main chat sees only report paths + 3-line summary. See `references/subagent-mode.md`.

**Inline:** for `--depth=quick`, when the user says "in this chat", when already inside a subagent, or when `Agent` isn't available.

## Skill arguments

| Flag | Default | Meaning |
|---|---|---|
| `--depth` | `standard` | `quick` (1 iter, ~8 URLs), `standard` (3, ~15), `deep` (5, ~30) |
| `--model` | from depth | `fast` / `balanced` / `smart` tier for the research subagent. See Model selection below. |
| `--iterations` | from depth | Explicit override |
| `--max-urls` | from depth | URL budget |
| `--date-from` | `1y` | `30d`, `6m`, `1y`, `3y`, `none` |
| `--lang` | auto | `ru`, `en`, `auto` |
| `--region` | auto | `us`, `ru`, `de`, `global` |
| `--output` | `both` | `md`, `html`, `both`, `json` |
| `--seed-urls` | none | CSV URLs to always scrape |
| `--exclude-domains` | none | CSV domains to drop |
| `--min-sources-per-claim` | 2 | Cross-validation threshold |

### Model selection (the "cheap" lever)

Don't inherit the main chat's model — explicitly pick a model tier for the research subagent. The subagent runs all LLM-heavy phases (rerank, reflect, cross-validate, synthesize), so model choice dominates cost and latency.

Tier language — not specific model names — because users run this on many harnesses (Anthropic, OpenAI, Chinese providers, local). Whoever spawns the subagent maps the tier to whatever model lineup the harness exposes.

| Tier | What to map it to | Use for |
|---|---|---|
| `fast` | smallest/fastest available (e.g. Anthropic Haiku, OpenAI mini-tier, Qwen-Turbo, DeepSeek-Lite, Llama-8B) | Mechanical work — rerank, source-digest summaries, single-batch reflection |
| `balanced` | mid-tier (Anthropic Sonnet, OpenAI gpt-4o-class, DeepSeek-V3, Qwen-72B) | Default for most research; synthesis quality is good, cost is bearable |
| `smart` | flagship (Anthropic Opus, OpenAI o-series / GPT-5, DeepSeek-R1) | When the user explicitly asks for top quality or topic is highly technical |

Defaults per `--depth`:

| Depth | Default tier | Rationale |
|---|---|---|
| `quick` | `fast` | Truly cheap. Synthesis is short (400–800w), fewer sources, simpler reasoning. |
| `standard` | `balanced` | Synthesis (800–1500w) benefits from stronger reasoning. |
| `deep` | `balanced` | `smart` rarely justifies the cost increment for this pipeline. |

Heuristics for overriding:
- Technical / contested / jargon-heavy → bump up one tier
- Easy consumer-grade topic, well-covered → drop one tier
- User explicitly says "best quality" / "money no object" → `smart`

If `--lang` or `--region` is unclear, ask one short clarifier — no more.

## The pipeline

### Phase 0 — Plan
Decompose into 3–7 sub-questions, draft 1–3 queries each (vary phrasing, vary language if `--lang=auto`). Save to `outputs/<slug>/plan.md`. See planning prompt in `references/prompts.md`.

### Phase 1 — Search
For each query:

```bash
python scripts/dr.py search --query "..." --date-from 1y --limit 10 --json-out /tmp/s.json
```

Each result: `{url, title, snippet, published_date, domain, score}`. Collect into a deduplicated pool tagged with `(sub_question_id, search_query, provider_used)`.

Optional: if `exa_configured`, call `dr.py find-similar --url <authoritative-seed> --limit 5` once per sub-question to widen the pool.

### Phase 2 — Rerank
Don't scrape everything. Feed candidates (URL + title + snippet + date) to the LLM, score `relevance × recency × authority × specificity`, take top K = `min(max-urls / iterations, 15)`. Drop `--exclude-domains` first. See rerank prompt.

### Phase 3 — Scrape full content
```bash
python scripts/dr.py scrape --urls "url1,url2,..." --json-out /tmp/scraped.json
```

Each entry: `{url, title, markdown, published_date, char_count, status, provider}`. `status` ∈ `{ok, blocked, failed}`. `provider_used` field at top of contract reveals failover (`mixed` if providers switched mid-batch).

Extract publication date from markdown/metadata. Flag sources older than `--date-from` but don't discard. Store as `outputs/<slug>/sources/<n>-<domain>.md`. Maintain `sources.json` index. Failover handled automatically by `dr.py` — copy `failover_notes` from contract into `outputs/<slug>/run.log`.

### Phase 4 — Reflect
Feed the LLM: question, sub-questions, 200-word summaries of every scraped source. Ask: "what's still unanswered, what contradictions exist, what new queries close the biggest gap". Output `{closed, still_open, new_queries}`. If gaps remain and iterations left, loop to Phase 1 with new queries. Reflection is the core of "deep" — skipping it makes the skill a bulk-scraper.

### Phase 5 — Cross-validate
Each key claim needs `--min-sources-per-claim` independent sources (different organizations — not URL duplicates, not press release + repost). Mark `[single-source]` for solo-supported. Build a contradiction map. Warn if > 30% of sources older than `--date-from`. See `references/cross-validation.md`.

### Phase 6 — Synthesize
Write Markdown per `references/output-format.md`: H1 title, meta blockquote, TL;DR (3–5 bullets with citations), Key findings (one H3 per sub-question, **prose paragraphs** with footnote citations after every factual claim), Contradictions and open questions, What we couldn't answer, Methodology, Sources. Forbid: bullet vomit in Key findings, "experts say" without naming, unsupported claims, marketing language.

### Phase 7 — Render HTML
If `--output` is `html` or `both`:

```bash
python scripts/render_html.py --md outputs/<slug>/report.md \
    --sources outputs/<slug>/sources.json \
    --out outputs/<slug>/report.html --title "<title>"
```

Template `assets/report-template.html`: white background, serif body, ~720px column, sticky TOC, footnotes-on-hover, source cards.

## Cost guard

Stop at budget, ship a partial honest report. Better than spinning forever.

- `quick`: ≤ 8 scrapes, ≤ 1 reflection, ≤ 50 search results inspected
- `standard`: ≤ 15 scrapes, ≤ 3 reflections, ≤ 100 search results
- `deep`: ≤ 30 scrapes, ≤ 5 reflections, ≤ 200 search results

## Communication

After Phase 0: show sub-questions, wait for ok. During Phase 3: brief progress notes only. At end: file paths + one-paragraph summary via `present_files`. Don't dump scrapes into chat.

## Failure modes

Quick index — full playbook in `re
