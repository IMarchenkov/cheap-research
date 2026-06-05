# Failure modes and recovery

Read this only when a phase blows up. The SKILL.md `Failure modes` section is a short index — this file is the detailed playbook.

## `dr.py` contract errors

### `ok: false`, `errors[0]` contains `"no_provider"`

The user has no API key yet. Run `references/first-run.md` setup flow.

### `ok: false`, `warnings[]` contains "Only X is configured…"

The user's single provider has hit rate-limits or credit exhaustion. The warning includes a copy-pasteable command to add the other provider as a free backup.

Show the warning to the user verbatim — don't paraphrase the install command, they may want to copy it. Then offer three options:

1. **Add the other provider now** — paste the new key, run `setup_keys.py --<other>-key <key>`, retry the phase
2. **Wait** — note when limits reset (Exa monthly, Firecrawl monthly), tell them to retry then
3. **Ship a partial report** — synthesize from whatever sources got scraped before the limit hit; honest about gaps in "What we couldn't answer"

Default to (3) if the user doesn't respond within one prompt.

### `ok: false`, other errors

Log the error to `outputs/<slug>/run.log`. Retry the same call once with a smaller batch (halve URL count). If that fails too, mark the affected sources as `[scrape-failed]` and continue with the remaining ones.

### `ok: true`, `warnings[]` non-empty

The phase succeeded but the contract is flagging something. If it mentions credit exhaustion, surface the warning at the end of the final report (in the "Methodology" section) so the user knows the next run may need a new key.

### `failover_notes[]` non-empty but `ok: true`

A provider failover happened mid-batch and recovered. Just log to run.log — results are valid.

## Scrape-level issues

### A scrape entry returns `status: blocked`

Paywall, JS-shell, or bot wall. Don't synthesize from it. Mark in `sources.json` and move on.

### All top-K reranked URLs come back blocked

The rerank picked the wrong tier. Re-rerank the remaining candidates with paywall domains down-weighted. If still blocked, try Exa's `find_similar` on one of the few `ok` sources to find similar non-paywalled pages.

### A scrape entry returns `status: failed` with no content

Provider hit a timeout or the URL is dead. If the URL was high-priority (top of rerank), retry once. Otherwise drop.

## Reflection-level issues

### Reflection says all sub-questions are "still_open" after 2 iterations

The plan was probably wrong — sub-questions don't match what the web actually covers. Show the user:

> Two iterations in, none of the sub-questions got good coverage. Either the topic is thinly covered on the web, or my decomposition was off. Want me to (a) re-plan with different angles, (b) ship a partial report with the gaps noted, or (c) widen the date filter?

### Reflection's `new_queries` repeat earlier queries

The reflection LLM is stuck in a loop. Force a different angle: change `--date-from`, switch to a different language for the queries, or jump to Phase 5 with what's collected.

## Cross-validation issues

### Most claims flagged `[single-source]` after Phase 5

Not a failure — the topic is just thinly covered. Ship the report with a header note: "Source diversity was low for this topic; treat single-source claims as preliminary."

### Two key claims contradict each other

Expected — that's what the "Contradictions and open questions" section in the report is for. Don't pick a side; document both with citations.

## Synthesis-level issues

### Synthesis output looks like bullet vomit

The model is hiding from prose. Reject and retry the synthesis prompt with explicit "DO NOT use bullets in Key findings, only in TL;DR".

### Synthesis cites sources that aren't in `sources.json`

The model invented a citation. Reject, list the orphan citations, retry with "use only the source IDs in the provided pool, do not invent new ones".

### Synthesis omits claims that were validated in Phase 5

The model is being too conservative. Provide the validated-claims list in the retry prompt explicitly.

## Pipeline-level issues

### Budget burned before Phase 5

You ran out of scrape budget without completing reflection. Don't give up — run Phase 5–6 in the main chat (or a quick second subagent) using the `sources/` already scraped. The synthesis just won't have everything it could have.

### Subagent timed out

Check `outputs/<slug>/run.log` for the last completed phase. If past Phase 3, spawn a recovery subagent with prompt "resume from `sources/`, skip to Phase 4". If earlier, restart from Phase 1 with a tighter URL budget.

### Subagent returned but report is empty / malformed

Read its `run.log`. Common: it spent all its context window on scraped pages and ran out before synthesis. Re-run with `--depth=quick` or smaller `--max-urls`.

## When to bail out completely

Three things justify "I can't finish this":

1. **Both providers are exhausted** and the user won't add a new key now
2. **Topic returns < 5 useful sources** across all queries and `find_similar`
3. **All scraped pages are paywalled/blocked** with no usable content

In all three: tell the user honestly, summarize what was collected (even if partial), keep the audit trail in `outputs/<slug>/`, suggest one concrete next step (e.g. seed URLs, different date range, switching `--lang=auto`).
