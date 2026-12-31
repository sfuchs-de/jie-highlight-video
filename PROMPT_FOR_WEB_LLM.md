# Copy-Paste Prompt for Web LLMs (ChatGPT, Claude.ai, Gemini)

Attach your accepted *Journal of International Economics* PDF (and note which main figure or table you want highlighted, if any), then paste the prompt below. Your AI will first propose a short 4-point storyboard plan so you can confirm or tweak your exhibit and headline results, and then output `spec.json` to paste into **[sfuchs-de.github.io/jie-highlight-video](https://sfuchs-de.github.io/jie-highlight-video/)**.

---

```text
Help me create a content-only `spec.json` for a 30.5-second minimalist Journal of International Economics (JIE) Research Highlight video based strictly on my attached paper.

Step 1 (Short Preference Check — do this FIRST unless I say "just generate it"):
Read my Abstract, Introduction, and main exhibits, then reply with a concise 4-point storyboard proposal using recommended defaults from my paper so I can confirm or tweak in one short reply:
1. Paper flow: empirical, theory, or quantitative (choose quantitative + author_exhibit if the paper combines reduced-form empirics, a strong figure, and structural counterfactuals).
2. Scene 3 centerpiece: propose the best figure/table from my paper (or a 3-node mechanism diagram / directional shift chart) and whether to call out a specific panel/row.
3. Scene 4 headline results: propose the 3 main headline numbers (or 3 propositions for pure theory) and which one gets the featured center card.
4. Byline, DOI & takeaway: confirm author names/affiliations, DOI (if live), and a 1-sentence closing takeaway.

Step 2 (After I confirm or reply with tweaks):
Return ONLY valid JSON matching the exact structure and rules below (no commentary outside the JSON block):
1. Do NOT add layout, color, font, CSS, width/height, fps, duration_s, or timings keys — JIE locks those automatically.
2. Do NOT use any HTML tags (no <span>, <b>, <br>). Wrap at most one short phrase per headline in ==phrase== for olive-gold emphasis.
3. Keep total visible text across all 5 scenes <= 195 words (counting kickers, headlines, labels, marks, captions, and body text) and unique headline numbers <= 10 (years, step numbers 01–03, and Figure/Table/Prop. labels do not count; 0 numbers is fine for pure theory). Avoid unexplained econometric abbreviations or units (OLS, 2SLS, PPML, HS10, log points, Greek symbols).
4. Use ONLY exact surface-form content words that actually appear in the body text of my attached paper (excluding References; match exact singular/plural and verb tense). Do not invent promotional adjectives or buzzwords.
5. Audit my Abstract and Introduction across the four pillars (`data`, `theory`, `empirics`, `quantitative`). Every pillar highlighted as a core contribution must be represented cleanly on screen in Scene 2–4; mark non-applicable pillars `"highlighted_in_paper": false`.
6. Include exact verbatim quotes from my paper in `verification.claims` and `verification.contribution_coverage`.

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
    "layout": "milestone_rail | design_sheet | roadmap_ledger | benchmark_contrast",
    "kicker": "Empirical Design | Model | Contribution",
    "headline": "Core contribution ==in draft words==",
    "steps": [
      { "num": "01", "title": "...", "body": "..." },
      { "num": "02", "title": "...", "body": "..." },
      { "num": "03", "title": "...", "body": "..." }
    ]
  },
  "visual": {
    "mode": "author_exhibit | mechanism_diagram | qualitative_shift | comparison_bars | regime_matrix",
    "frame": "gallery | full_width | borderless",
    "kicker": "Main Evidence | Mechanism | Empirical Pattern",
    "headline": "One clear headline ==in draft words=="
  },
  "findings": {
    "layout": "booktabs_table | dot_tracks | thesis_split | micro_bars | marginalia | vertical_cascade",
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

Scene 3 visual fields by mode:
- author_exhibit (frame: gallery | full_width | borderless): exhibit_label, caption, image_path ("figure1.png"), takeaway_kicker, takeaway_title, takeaway_body, optional highlight_box ({x, y, w, h} in %)
- mechanism_diagram: nodes (array of 3: {tag, title, body, core}), implication_label, implication
- regime_matrix: row_labels (2), col_labels (2), cells (4: {title, body, highlight})
- comparison_bars: bars (2–5: {label, value, display, emphasis: "olive"|"ink"|"muted"}), takeaway_kicker, takeaway_title, takeaway_body
- qualitative_shift: start_label, end_label, left_axis_label, right_axis_label, x_min, x_max, ticks, tick_suffix, rows (each: {label, start, end, stat, note, emphasis: "olive"|"ink"|"muted"})

Scene 4 optional fields for dot_tracks (F6), micro_bars (F1), and thesis_split (F5):
- For dot_tracks or micro_bars, add verified numeric `compare: {a_label, a_value, a_display, b_label, b_value, b_display}` on each item in `findings.items`.
- For thesis_split, optionally add `findings.thesis_title` and `findings.thesis_body`.

Optional preference note (leave blank if you want defaults proposed first):
```
