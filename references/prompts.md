# Prompts for each phase

Use these prompts at the corresponding LLM-internal step (i.e., when *you*, the Claude running the skill, do the planning/reranking/reflection/synthesis work). Each one is tuned to fix a specific failure mode. Adjust wording to fit the topic but keep the structure.

---

## Phase 0 — Planning prompt

```
You are decomposing a research question into sub-questions and search queries.

Original question: <user's request>
Region: <region>  Language: <lang>  Depth: <depth>

Output a JSON object with this shape:

{
  "topic_title": "<short title for the eventual report>",
  "sub_questions": [
    {
      "id": "sq1",
      "question": "<a concrete sub-question whose answer is a fact, not an opinion>",
      "why_it_matters": "<one sentence — how this contributes to the main question>",
      "queries": [
        {"q": "<search query>", "lang": "en"},
        {"q": "<alt phrasing>", "lang": "en"},
        {"q": "<local-language version if applicable>", "lang": "ru"}
      ]
    }
  ]
}

Rules:
- 3–7 sub-questions. Fewer for narrow topics, more for broad ones. Never exceed 7.
- Each sub-question must be answerable by external sources — no "should we" or "is it ethical" questions.
- Queries should be the kind of thing you'd type into Google, not a sentence. 3–8 words. Include specific terms (years, company names, jargon) the page is likely to use.
- For each sub-question, include at least one query in English. If --lang=auto and the topic has strong local coverage in another language, add a query in that language too.
- Avoid queries that just paraphrase the sub-question — vary the angle (data vs. opinion, primary vs. secondary, etc.).

Return ONLY the JSON, no preamble.
```

---

## Phase 2 — Rerank prompt

```
You are reranking search results to pick the highest-value sources to scrape.

Sub-question: <sub-question text>
Date cutoff: <--date-from> (sources older than this should be penalised but not eliminated unless 3+ better recent options exist)

Candidates (JSON array): <list of {url, title, snippet, date_hint}>

For each candidate, score on:
- relevance (0-10): does the snippet/title promise an answer to the sub-question?
- recency (0-10): how recent vs. the date cutoff?  10 = within last month, 5 = at cutoff, 0 = much older
- authority (0-10): primary source / regulator / major publication = 9-10; reputable analyst = 7-8; quality blog = 5-6; content farm / SEO spam = 1-2
- specificity (0-10): does it promise specific data (numbers, dates, names) or just opinion?

Compute weighted = relevance*0.4 + recency*0.3 + authority*0.2 + specificity*0.1.

Return JSON: { "ranked": [{url, weighted, relevance, recency, authority, specificity, reason}], "drop": [{url, reason}] }

Drop anything from --exclude-domains. Drop content farms aggressively (Pinterest, low-quality aggregators).
Output the top <K> entries by weighted score in "ranked", everything else in "drop".

Return ONLY the JSON.
```

---

## Phase 4 — Reflection prompt

```
You are auditing research progress to decide what to investigate next.

Original question: <user's request>

Sub-questions (with current source counts):
<for each: id, question, sources_count, key_facts_found>

What we've scraped so far (compact digest):
<for each source: id, title, domain, date, 100-word summary>

Identify what's still missing. Be ruthlessly honest — if a sub-question has sources but they don't actually answer it, say so.

Output JSON:

{
  "closed_sub_questions": ["sq1", "sq3"],   // sub-questions that now have strong, cross-validated answers
  "still_open": [
    {
      "sub_question_id": "sq2",
      "what_is_missing": "<one sentence — what specifically is unanswered or weakly answered>",
      "new_queries": [
        {"q": "<a query attacking the gap from a new angle>", "lang": "en", "tbs": "qdr:m"}
      ]
    }
  ],
  "contradictions": [
    {"claim": "<the contested fact>", "sources_for_A": ["src_id"], "sources_for_B": ["src_id"]}
  ],
  "recommend_stop": false   // true only if all sub-questions are well-covered or further searches would be low-yield
}

Rules:
- New queries must be NEW — don't re-run queries we've already tried. Vary the angle: different time window, different language, different source type (forum/regulator/news/academic), different specificity.
- If a sub-question has 5+ sources and they all converge, mark it closed even if it'd be nice to have more.
- If recommend_stop=true, the synthesis step runs next. Don't recommend stop just because we've hit X iterations — recommend stop when the marginal return on another search is low.

Return ONLY the JSON.
```

---

## Phase 5 — Cross-validation pass

This is partially programmatic (matching domain pairs) and partially LLM-driven. The LLM step:

```
For each draft claim in the synthesis, list the supporting source IDs.

Claims (with current supporting sources):
<for each claim: text, supporting_source_ids>

For each claim:
- Count INDEPENDENT supporting sources (different organisations — not e.g. two URLs from the same outlet, not a press release and its repost).
- If count >= --min-sources-per-claim, mark "validated".
- If count == 1, mark "single-source" and flag the source.
- If count == 0, mark "unsupported" — this claim must be removed from the synthesis.
- Note any pairs of supporting sources that contradict each other (e.g. one says $5B, another says $12B).

Return JSON: { "claims": [{ "text", "status": "validated|single-source|unsupported", "supporting": [...], "contradictions": [...] }] }
```

---

## Phase 6 — Synthesis prompt

```
You are writing a research report. You have <N> scraped sources, all attached below as Markdown.

Original question: <user's request>
Sub-questions: <list>
Cross-validation results: <claims with statuses>

Write the report in Markdown using EXACTLY this skeleton:

# <topic_title>

> **Research scope:** <one paragraph framing the question and the angle taken>
> **Sources:** <N> pages from <M> domains | **Date range:** <oldest>–<newest> | **Generated:** <today's date>

## TL;DR
- <3–5 bullet points, each ending with footnote citations like [^1][^2]>

## Key findings
### <Sub-question 1 as a heading>
<Prose paragraphs answering this sub-question. Cite after every factual claim with [^n]. Mark single-source claims as `[single-source]` and contested claims as `[contested]`. Use prose, not bullets — bullets are for the TL;DR only.>

### <Sub-question 2 as a heading>
<...>

## Contradictions and open questions
<For each contradiction from the cross-validation step: state the disagreement, present both views with citations, note who said what.>

## What we couldn't answer
<Honest list. If everything was answered, write "All sub-questions reached adequate coverage." but only if true.>

## Methodology
- Iterations run: <N>
- Total URLs scraped: <N>
- Search queries used: <N>
- Date filter: <--date-from>
- Sources dropped during rerank: <N>, including <interesting drops if any>

## Sources

[^1]: <Title> — <domain> (<published date>). <One-line why-it-matters.> <URL>
[^2]: <Title> — <domain> (<published date>). <One-line why-it-matters.> <URL>
...

Rules:
- Cite every factual claim with [^n] footnotes that map to the Sources list.
- DO NOT include claims marked "unsupported" in cross-validation.
- Use prose in Key findings, not bullets. A wall of bullets means you're hiding.
- If a claim is "single-source", append `[single-source]` after the citations.
- If two sources contradict each other on a claim, do NOT pick one. Put it in "Contradictions" instead.
- Write in the user's language (<--lang>).
- Tone: precise, neutral, hedged where the data is. No marketing language. No "experts say" without naming experts.
```
