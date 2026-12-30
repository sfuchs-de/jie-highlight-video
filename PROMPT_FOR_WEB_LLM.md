# Copy-Paste Prompt for Web LLMs (ChatGPT, Claude.ai, Gemini)

Attach your accepted *Journal of International Economics* PDF (and note which main figure or table you want highlighted, if any), then paste the prompt below. Paste the resulting JSON directly into the **JIE Browser Previewer** ([sfuchs-de.github.io/jie-highlight-video](https://sfuchs-de.github.io/jie-highlight-video/) or `docs/index.html` locally) to inspect it live and download `spec.json`.

---

```text
Create a content-only `spec.json` for a 30.5-second minimalist Journal of International Economics (JIE) Research Highlight video based strictly on my attached paper.

Follow these exact rules:
1. Return ONLY valid JSON matching the structure below (no markdown commentary outside the JSON block).
2. Do NOT add layout, color, font, CSS, width/height, fps, duration_s, or timings keys — JIE locks those automatically.
3. Do NOT use any HTML tags (no <span>, <b>, <br>). Wrap at most one short phrase per headline in ==phrase== for olive-gold emphasis.
4. Keep total visible text across all 5 scenes <= 195 words and headline numbers <= 10 (0 numbers is fine for pure theory papers). Avoid unexplained abbreviations or econometric jargon (no OLS, 2SLS, PPML, HS10, Greek symbols).
5. Use ONLY content words that actually appear in the body text of my attached paper (excluding References). Do not invent promotional adjectives or buzzwords.
6. Choose `meta.paper_type`:
   - "empirical" (preferred visual.mode: "author_exhibit" centered on my chosen figure/table)
   - "theory" (preferred visual.mode: "mechanism_diagram" with 3 nodes + equilibrium implication, or "author_exhibit")
   - "quantitative" (visual.mode: "author_exhibit" or "qualitative_shift")
7. Audit my Abstract and Introduction across the four pillars (`data`, `theory`, `empirics`, `quantitative`). Every pillar highlighted as a core contribution must be represented cleanly on screen in Scene 2–4; mark non-applicable pillars `"highlighted_in_paper": false`.
8. Include exact verbatim quotes from my paper in `verification.claims` and `verification.contribution_coverage`.

Target JSON structure:
{
  "meta": {
    "slug": "short-kebab-slug",
    "paper_type": "empirical | theory | quantitative",
    "short_title": "Short Paper Title",
    "authors": "Author One · Author Two",
    "affiliations": "University A · University B",
    "doi_bare": "10.1016/j.jinteco.2026.XXXXXX",
    "source_note": "Authors, Journal of International Economics (2026)."
  },
  "cover": {
    "kicker": "New Research",
    "title": "Short title with ==one accented phrase==",
    "question": "Verbatim or closely draft-worded motivating question.",
    "meta_strip": "Sample, period, or model environment"
  },
  "idea": {
    "kicker": "Empirical Design | Model | Contribution",
    "headline": "Core contribution ==in draft words==",
    "steps": [
      { "num": "01", "title": "...", "body": "..." },
      { "num": "02", "title": "...", "body": "..." },
      { "num": "03", "title": "...", "body": "..." }
    ]
  },
  "visual": {
    "mode": "author_exhibit | mechanism_diagram | qualitative_shift",
    "kicker": "Main Evidence | Mechanism | Empirical Pattern",
    "headline": "One clear headline ==in draft words=="
    // For author_exhibit: exhibit_label, caption, image_path ("figure1.png"), takeaway_kicker, takeaway_title, takeaway_body
    // For mechanism_diagram: nodes (array of 3: {tag, title, body, core}), implication_label, implication
    // For qualitative_shift: start_label, end_label, left_axis_label, right_axis_label, x_min, x_max, ticks, tick_suffix, rows
  },
  "findings": {
    "kicker": "Empirical Findings | Main Results | Quantitative Results",
    "headline": "Main takeaway ==in draft words==",
    "items": [
      { "mark": "...", "label": "...", "title": "...", "body": "...", "featured": false },
      { "mark": "...", "label": "...", "title": "...", "body": "...", "featured": true },
      { "mark": "...", "label": "...", "title": "...", "body": "...", "featured": false }
    ]
  },
  "outro": {
    "thesis": "Core takeaway ==from abstract.==",
    "subtitle": "Paper subtitle — Journal of International Economics."
  },
  "verification": {
    "strict_draft_vocabulary": true,
    "sources": {
      "paper_draft": { "path": "paper.pdf", "authority": "accepted_manuscript", "label": "Accepted JIE Manuscript" }
    },
    "contribution_coverage": {
      "data": { "highlighted_in_paper": true, "covered_in_scene": "...", "summary": "...", "source_id": "paper_draft", "verbatim_quote": "...", "required_terms": ["..."] },
      "theory": { "highlighted_in_paper": false, "reason": "..." },
      "empirics": { "highlighted_in_paper": true, "covered_in_scene": "...", "summary": "...", "source_id": "paper_draft", "verbatim_quote": "...", "required_terms": ["..."] },
      "quantitative": { "highlighted_in_paper": false, "reason": "..." }
    },
    "claims": [
      { "scene": "Scene 4", "rendered_claim": "...", "numbers_used": ["..."], "source_id": "paper_draft", "verbatim_quotes": ["..."] }
    ]
  }
}

My chosen main exhibit (if any): [e.g., Figure 1 / none (pure theory paper)]
```
