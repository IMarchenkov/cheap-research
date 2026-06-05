# Output format — the exact Markdown skeleton

The synthesis prompt produces a Markdown report following this skeleton. The render script then converts it to HTML using `assets/report-template.html`. Both must stay in sync — if you change the skeleton, update the template.

## The skeleton

```markdown
# <Title — short, descriptive, no marketing fluff>

> **Research scope:** <one paragraph: what was asked, how it was approached, what's in/out of scope>
> **Sources:** N pages from M domains | **Date range:** YYYY-MM-DD – YYYY-MM-DD | **Generated:** YYYY-MM-DD

## TL;DR

- Bullet 1 with citation [^1][^4]
- Bullet 2 with citation [^2]
- Bullet 3 with citation [^3][^5][^7]
- (3–5 bullets total, no more)

## Key findings

### <Sub-question 1 verbatim, as a heading>

Prose paragraph answering the sub-question. Cite after every factual claim with [^n]. If a claim is supported by only one source, write `[single-source]` after the citations [^1] [single-source]. If two sources disagree, route this to the Contradictions section instead.

Another paragraph for nuance, alternative views, or context. Keep paragraphs tight — two to four sentences each.

### <Sub-question 2 verbatim, as a heading>

Same pattern. Prose, not bullets. Citations after every factual claim.

(Repeat for each sub-question. If a sub-question got zero useful sources, mention it briefly here and route the detail to "What we couldn't answer".)

## Contradictions and open questions

For each contradiction:

**On <topic>:** Source A reports X [^3][^7]. Source B reports Y [^4]. The disagreement appears to stem from <reasoning if discernible: methodology, time window, scope definition>. Reader should treat this as unresolved.

If there are no contradictions, skip this section.

## What we couldn't answer

- <Sub-question id and a sentence on what coverage was missing>
- If everything was answered well, write: "All sub-questions reached adequate coverage in this run."

## Methodology

- Iterations: N
- Total URLs scraped: N
- Search queries used: N (in <languages>)
- Date filter: <e.g. "past 12 months">
- Sources excluded during rerank: N
- Notable scrape failures: <list if any, with reason>

## Sources

[^1]: **<Title>** — <domain> (<published date>). <One-line why-it-matters>. [URL](https://example.com/article)
[^2]: **<Title>** — <domain> (<published date>). <One-line why-it-matters>. [URL](https://example.com/article)
[^3]: ...
```

## Style requirements

**Citations.** Every factual claim has at least one footnote-style citation `[^n]`. The numbers map to the Sources list at the bottom. If you have multiple supporting sources, list them all `[^1][^2][^3]`, no spaces, no commas.

**Tone.** Precise, neutral, hedged where the underlying data is hedged. No marketing language ("revolutionary", "leading", "innovative"). No vague attributions ("experts believe", "many say") — if you can't name the source, you can't make the claim.

**Voice.** Third-person, declarative, present tense for current facts, past tense for historical events. Avoid "we" and "I". Avoid rhetorical questions.

**Length.** Aim for 600–1500 words in Key findings depending on `--depth`. Quick: 400–800. Standard: 800–1500. Deep: 1500–3000.

**Bullets vs. prose.** Bullets ONLY in TL;DR, the "What we couldn't answer" list, and the Methodology line items. The Key findings sections must be prose paragraphs. A wall of bullets in Key findings is a sign that the model is hiding from synthesis — reject and retry if it happens.

**Hedge language.** Use "approximately", "around", "as of <date>", "based on <source-type>" to be honest about precision. Avoid false precision ("the market is exactly $5.237B").

**Numbers.** Spell out units always (USD, EUR, RUB). Include the date the number was measured. Distinguish between "TAM as of 2024" and "projected TAM for 2027" explicitly.

**Headings.** H1 for the title, H2 for the major sections (TL;DR, Key findings, etc.), H3 for sub-questions inside Key findings. Don't go deeper than H3.

## What NOT to include

- A "Conclusion" or "Recommendations" section. The report is meant to be evidence; the user draws conclusions. (If they explicitly ask for recommendations, that's a follow-up, not the report.)
- A "Disclaimer" boilerplate. The Methodology section already covers limitations.
- Inline links in body prose. All links live in the Sources section as footnotes. The body just references `[^n]`.
- Headers like "Introduction" or "Background" — those are filler. Start with TL;DR.
- Empty sections. If a section has nothing to say, omit it (except the standard skeleton above, which always has something even if it's a one-liner).

## The Sources section in detail

Each source entry follows this template:

```
[^N]: **<Title — as printed on the page, not your rewording>** — <domain.tld> (<YYYY-MM-DD or "n.d." if unknown>). <One-line "why this matters for this question">. [Open](https://full.url/here)
```

Keep titles verbatim — the user will recognise them. The "why it matters" line should be specific to *this* research, not a generic description of the source ("Bloomberg is a financial news outlet" — not useful; "Reports Q4 funding figures cited in §2" — useful).

Sort by footnote number, not by quality or date — that's what the inline citations do.
