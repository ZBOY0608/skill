---
name: weekly-lit-review
description: Automated weekly literature search via PubMed, Zotero import with deduplication, and generation of a Chinese Q1-Q4 critical review report. Use when the user asks to run a weekly literature search, set up automated paper retrieval, generate a literature review report, or create a recurring literature monitoring workflow. Trigger keywords: weekly literature, literature search, paper review, Zotero import, weekly review, literature report, weekly report, Q1-Q4 review.
---

# Weekly Literature Review

## Overview

Search PubMed for recent high-impact papers across configurable topic sections, import them to Zotero with DOI deduplication, then generate a **Chinese Q1-Q4 critical review report** saved as a Zotero note.

## Prerequisites

Before running, the user must configure:

1. **API keys** in `scripts/search_config.json`: Zotero API key + user ID, Tavily API key (optional; PubMed E-utilities works without it)
2. **Zotero collections**: Create them in Zotero, then copy their keys (visible in Zotero URL when browsing the collection) into the config
3. **Search topics**: Replace the example sections/queries/keywords in `search_config.json`

## Workflow

### Phase 1: Configure

Ask the user for (or read from `scripts/search_config.json`):
- Research background and 3 topic sections
- Zotero API key, user ID, and collection keys
- Tavily key (optional)

If the config is incomplete, fill in what's available and ask for missing values.

### Phase 2: Search & Import

Run the search script:
```bash
cd <skill-dir>/scripts
python weekly_search.py
```

The script will:
1. Fetch existing DOIs from Zotero for deduplication
2. Search PubMed with each query (filtered by high-IF journal list, relevance keywords, and year)
3. Import new papers to their respective Zotero collections
4. Output a `---PAPERS_JSON---` block with all found papers and abstracts

**If fewer than `papers_per_section` are found**: Broaden the queries by removing year/journal constraints, or search Tavily as a supplement.

### Phase 3: Read & Analyze

For each paper in every section:
1. Read the abstract (from the JSON output)
2. Attempt to fetch full text from PubMed Central: `https://www.ncbi.nlm.nih.gov/pmc/utils/idconv/v1.0/?ids={DOI}&format=json`
3. If full text is available, read it; otherwise rely on the detailed PubMed structured abstract
4. Write the Q1-Q4 analysis in Chinese

### Phase 4: Generate Report

Create a Zotero note with this structure (save to the weekly collection):

```html
<h1>[Report Title] YYYY.MM.DD</h1>
<p><b>Generation method:</b> Close reading of PubMed abstracts and full text where available</p>
<p><b>Selection criteria:</b> IF>X, SCI Q1+, within Y years, must have DOI</p>
<hr>

<h2>Section N: Topic Name</h2>

<h3>Paper N: Full English Title</h3>
<p><b>Authors:</b> ... | <b>Journal:</b> ... (Year) | <b>DOI:</b> ...</p>

<p><b>1. What specific scientific problem does this paper try to solve?</b></p>
<p>[Chinese answer - identify the knowledge gap, not just the field]</p>

<p><b>2. Which result is truly innovative?</b></p>
<p>[Chinese answer - specific finding, not generic praise]</p>

<p><b>3. If you were to reject this paper, your strongest reason?</b></p>
<p>[Chinese answer - data/method/logic weaknesses]</p>

<p><b>4. How should a grad student read this in 30 minutes?</b></p>
<p>[Chinese answer - which figures to read, which to skip]</p>
<hr>

... (repeat for each paper)

<h2>Weekly Summary</h2>
<p>[Chinese - 200-300 word synthesis across all 3 topics]</p>
```

### Phase 5: Save

POST the HTML note to Zotero:
```
POST https://api.zotero.org/users/{uid}/items
{
  "itemType": "note",
  "note": "<full HTML>",
  "collections": ["<weekly_collection_key>"],
  "tags": [{"tag": "WeeklyReview"}]
}
```

## Q1-Q4 Writing Standards

See `references/q1q4_standards.md` for detailed writing guidelines.

**Key rules:**
- Q1: Identify the SPECIFIC knowledge gap the paper addresses. Not "this paper studies X field" but "prior work couldn't answer Y, this paper fills that gap"
- Q2: Name the one most novel result with experimental evidence. Not "this paper is innovative" but "they showed for the first time that X, supported by Figure Y"
- Q3: Be a harsh reviewer. Point out real limitations: small sample size, single cell line, lack of in vivo validation, missing controls
- Q4: Give actionable reading instructions: which figures to focus on, which sections to skip, with time allocation

**CRITICAL**: Never use templates or generic language. Every analysis must be specific to that paper. Never copy-paste the abstract — always paraphrase in Chinese.

## Config File Format

See `scripts/search_config.json` for the full template. Key fields:

| Field | Purpose |
|-------|---------|
| `sections[].queries` | PubMed search strings per topic |
| `high_if_journals` | Journal names to whitelist |
| `relevance_keywords` | Keywords for topic relevance filtering |
| `zotero_collections` | Map section keys to Zotero collection keys |
| `papers_per_section` | Target number (default 3) |
| `max_years_back` | Recency filter (default 5) |