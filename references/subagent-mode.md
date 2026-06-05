# Subagent mode — dispatch protocol

Read before Phase 1 in subagent mode (the default for `--depth=standard` / `--depth=deep`).

## When NOT to use

- `--depth=quick` — overhead isn't worth it for ≤8 scrapes
- User said "in this chat" / "don't spawn a subagent"
- Already inside a subagent (no recursion)
- `Agent` tool isn't available
- Phase 0 needs back-and-forth (subagents can't `AskUserQuestion`)

## Protocol

```
PHASE 0 (main chat)
  1. Decompose to 3–7 sub-questions per references/prompts.md.
  2. Write plan to outputs/<slug>/plan.md.
  3. AskUserQuestion: "Investigate these N sub-questions?" (yes / edit / change scope)
  4. On approval, save plan and spawn.

SPAWN
  5. Agent({
       description,
       subagent_type: "general-purpose",
       model: <map the tier (per --model flag or --depth default) to a concrete
               model name the current harness recognises — see SKILL.md
               § Model selection for the tier→family mapping>,
       prompt: <template below>,
     })
     CRITICAL: always pass `model` explicitly. Inheriting the parent's model
     defeats the "cheap" point — chat sessions often run on big models, and a
     quick-depth run should cost fast-tier rates.

ON RETURN
  6. Subagent's final message: report paths + 3-line summary + failover/gap notes.
  7. Call present_files(report.md, report.html).
  8. Echo the 3-line summary. Don't re-summarise.
```

Before spawning, tell the user:

> Spinning up a research subagent. 2–10 minutes depending on depth. Can't stream progress — the report lands here when done. Queue any follow-ups.

## Subagent prompt template

The subagent has no memory of the main chat. Include everything it needs:

```
You are a research subagent. Run phases 1–7 of the deep-research skill.

SKILL: <absolute path to SKILL.md>
Also read on demand: references/prompts.md, references/cross-validation.md,
                     references/output-format.md, references/failures.md.

PROVIDER CLI: <absolute path to scripts/dr.py>
  Call via bash: `python <path>/dr.py <search|scrape|find-similar|status> ...`
  Always use --json-out so results land in files, not your context.

INPUTS
  plan_path: <abs path to outputs/<slug>/plan.md>
  output_dir: <abs path to outputs/<slug>/>
  flags: --depth=<...> --date-from=<...> --lang=<...> --region=<...>
         --max-urls=<...> --min-sources-per-claim=<...>
         --exclude-domains=<...> --seed-urls=<...>

DELIVERABLE
  - outputs/<slug>/report.md
  - outputs/<slug>/report.html
  - outputs/<slug>/sources.json
  - outputs/<slug>/sources/<n>-<domain>.md (one per scraped source)
  - outputs/<slug>/run.log (one line per phase + failover notes)

RETURN (your final message, kept SHORT)
  - Absolute path to report.md
  - Absolute path to report.html
  - 3-line plain-language summary of headline findings
  - Provider failover notes if any
  - Honest mention of any sub-questions that didn't get adequate coverage

CONSTRAINTS
  - Do NOT dump scraped page contents into your final message.
  - Do NOT ask the user clarifying questions (you can't). Pick the safer
    default and note it in run.log.
  - Stay within the cost budget for the depth (SKILL.md § Cost guard).
    Ship an honest partial report rather than spinning forever.
```

## Failure handling (subagent-specific)

- **"blocked" / "stuck"** — re-spawn with adjusted flags, switch provider, or bail to user.
- **Timeout** — check `outputs/<slug>/run.log` for last completed phase. Past Phase 3 → recovery subagent that resumes from `sources/`. Earlier → restart with tighter URL budget.
- **Budget burned, no Phase 5–7** — run Phase 5–6 in the main chat using already-scraped `sources/` files.

Everything else is in `references/failures.md`.

## Parallel pattern (optional, `--depth=deep` only)

Sub-questions are independent. Fan out: N parallel subagents (one per sub-question), each returns `{findings, sources, gaps}` as JSON. Then one synthesis subagent merges into a report. Costs N× per-subagent overhead — use only when speed matters or one subagent would burn its context.

When fanning out, the per-sub-question subagents do mostly mechanical work (search, rerank, scrape, summarize per source) — those can run at `fast` tier even on `--depth=deep`. The final synthesis subagent that merges everything needs `balanced` (or `smart` if the user asked for it). This is the cleanest way to get a genuinely cheap deep-research run regardless of which model family is available.
