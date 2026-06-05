# Cross-validation procedure

This phase runs after all scraping is done and before synthesis. Its job is to make sure the final report's confident claims are actually supported by independent evidence.

## What "independent" means

Two sources are independent if they come from **different organisations** with **separate editorial chains**. They are NOT independent if:

- They're two URLs on the same domain (e.g. nytimes.com/a and nytimes.com/b)
- One is a press release and the other is news coverage of that press release
- They're both syndicated copies of the same wire story (Reuters, AP, TASS)
- They share an author byline
- One cites the other as its only source

Rule of thumb: if you removed one and the other would still independently support the claim, they're independent. If removing one makes the other "well actually we got that from them", they're not.

## The procedure

### Step 1: Extract claims from the draft

Before the synthesis prompt runs, build a list of the **key factual claims** that the report would make. A claim is a single declarative sentence: "The market reached $5B in 2024." "The CEO resigned in March." "Regulation X took effect on date Y."

For each claim, list the source IDs that support it.

### Step 2: Score each claim

For each claim, count independent supporting sources:

```
claim_status = {
  validated:    >= --min-sources-per-claim (default 2) independent sources
  single-source: exactly 1 source (or N sources but all non-independent)
  unsupported:  0 sources (must be removed from the synthesis)
}
```

### Step 3: Detect contradictions

Two claims contradict if they're about the same fact but assert different values. Examples:

- "The market is $5B" vs "The market is $12B" — direct contradiction
- "Founded in 2010" vs "Founded in 2008" — contradiction
- "Plans to enter the US market" vs "Has paused US expansion" — contradiction

Build a contradiction map: `{ topic, view_A: {claim, sources}, view_B: {claim, sources} }`.

Do NOT silently resolve contradictions by picking a side. The user needs to know they exist.

### Step 4: Date-bound the report

Check the source pool against `--date-from`:

- Compute the fraction of sources older than the cutoff
- If > 30% are older, the topic may be under-covered in recent press; flag in the report header
- If the freshest source is older than `--date-from` × 2 (e.g. cutoff was 1 year, freshest source is from 2.5 years ago), warn loudly — the topic likely needs different search strategies

### Step 5: Tag claims for the synthesis prompt

The synthesis prompt receives the claim list with statuses:

```json
{
  "claims": [
    {"text": "...", "status": "validated", "supporting": ["src3", "src7"]},
    {"text": "...", "status": "single-source", "supporting": ["src11"]},
    {"text": "...", "status": "unsupported", "supporting": []}
  ],
  "contradictions": [
    {
      "topic": "Market size for fintech Mexico 2024",
      "view_A": {"claim": "$5B TAM", "sources": ["src3"]},
      "view_B": {"claim": "$12B TAM", "sources": ["src9", "src14"]}
    }
  ]
}
```

The synthesis prompt is then required to:
- Include validated claims with normal citations
- Include single-source claims with `[single-source]` after citations
- DROP unsupported claims entirely
- Route all contradictions into the "Contradictions and open questions" section

## Common pitfalls

- **Treating the same outlet as multiple sources.** Two articles on Bloomberg are one organisation, not two. Domain-deduplicate before counting.
- **Treating cross-quotations as independent.** If source B says "according to source A…", A and B are not independent; you have one source (A).
- **Anchoring on the first source.** It's tempting to consider the first source you found as the "ground truth" and judge others against it. Resist — score evenly.
- **Demanding cross-validation for low-stakes facts.** "The CEO's name is Jane Doe" doesn't need two sources — the company's own About page is canonical. Apply cross-validation to contested/numeric/temporal claims, not boring biographical facts.
- **Forgetting that primary sources are special.** A regulator's filing is more authoritative than three news articles about it. If the primary source is in the pool, lean on it even if it's the only source for a specific claim — but still mark `[single-source]` so the reader can decide.
