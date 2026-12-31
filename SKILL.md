---
name: jie-highlight-video
description: Generate, verify, and preview a 30.5-second minimalist Journal of International Economics (JIE) Research Highlight video (`spec.json` + browser `preview.html` + optional MP4) strictly within JIE's locked print layout, colors, duration, draft-only vocabulary, and 4-pillar contribution checks. Use when an author or editor asks to build a JIE highlight video from an accepted manuscript PDF and exhibit.
---

# JIE Research Highlight Video Skill

Create a verified, locked-format **30.5-second** *Journal of International Economics* (JIE) Research Highlight from an accepted manuscript (PDF or text) and optional main figure/table PNG.

## Hard Formatting Constraints (Locked by JIE)

Do not attempt to modify layout, colors, fonts, resolution, or duration — `scripts/jie_reel.py` hard-locks all of them and rejects override keys:
- **Canvas & runtime:** `1920×1080`, `30 fps`, **`30.5s`**, silent-first, 5 scenes.
- **Colors & bookends:** Paper white (`#FFFFFF`), JIE olive-gold (`#9E9018` / `#6E6410`), warm charcoal (`#181711`), with locked `C1` Classic Olive Spine opening and closing bookends (Scenes 1 & 5). No dark mode, no extra colors, no blow-up KPI numbers.
- **Curated JIE layout presets (no custom CSS):** Authors may choose only from JIE-approved structural layouts validated by `verify`:
  - **Scene 2 (`idea.layout`):** `milestone_rail` *(default)* · `design_sheet` *(2-zone empirical)* · `roadmap_ledger` *(left title + 3 ruled rows)* · `benchmark_contrast` *(standard vs. departure for theory)*
  - **Scene 3 (`visual.mode` / `visual.frame`):** `author_exhibit` with `frame` in `gallery` (`V1`), `full_width` (`V2`), or `borderless` (`V3`); plus `qualitative_shift`, `comparison_bars`, `mechanism_diagram`, and `regime_matrix`
  - **Scene 4 (`findings.layout`):** `booktabs_table` (`F2`, default for empirical/quantitative) · `dot_tracks` (`F6`, paired Tufte dot-shift tracks) · `thesis_split` (`F5`, core takeaway left + 3 calm evidence lines right) · `micro_bars` (`F1`, scaled comparison bars + prose) · `marginalia` (`F3`, default for pure theory, numbered `i. ii. iii.`) · `vertical_cascade` (`F4`, vertical Evidence → Payoff spine).
  *(Graphical integrity: `dot_tracks` and `micro_bars` require verified numeric `compare` pairs `{a_label, a_value, a_display, b_label, b_value, b_display}` on each item so bars and dots remain strictly true-to-scale.)*
- **Plain text + `==accent==` only:** Never include raw HTML tags (`<span>`, `<b>`, etc.) in `spec.json`. Wrap at most one short phrase per headline in `==...==` for olive-gold emphasis.
- **Minimalism budgets:** At most **195 visible words** across all 5 scenes — counting kickers, headlines, labels, marks, captions, and body text (per-scene targets: Scene 1 `≤ 28w`, each Scene 2 step `≤ 22w`, each Scene 4 item `≤ 28w`; `verify` prints per-scene counts `S1..S5` so trimming is transparent). Scene 4 `mark` strings `≤ 7` chars render at `64px`; longer marks automatically render at `46px` compact.
- **Headline number budget:** At most **10 unique headline numbers** across the video. Years/date ranges (`1910–1920`), step indices (`01`–`03`), figure/table/proposition labels (`Figure 1`, `Prop. 1`), and demographic age cutoffs (`under 30`) are treated as context and do **not** count toward the 10-number limit.
- **Plain language (no unexplained jargon):** Avoid unexplained econometric abbreviations or units (`OLS`, `2SLS`, `PPML`, `GMM`, `CES`, `HS10`, `HS6`, `log points`). If a table reports `log points`, use draft-printed magnitudes/variances or before→after comparisons cleanly without inventing unverified conversions.
- **Exact surface-form draft-only wording:** `verify` matches every on-screen content word as an **exact un-lemmatized surface token** against the paper's body text (`References` and working-paper disclaimers are automatically excluded). Tense and number must match a form actually present in the draft (e.g., `break` fails if only `breaks` appears; `driving` fails if only `driven` appears). Do not invent editorial buzzwords or glue adjectives.

## Choose the Paper Type (`meta.paper_type`)

1. **`empirical`** (reduced-form / measurement without structural counterfactuals):
   - Scene 2 (`Empirical Design`): Setting & data · Identification · Outcomes
   - Scene 3 (`Main Evidence`): Prefers `author_exhibit` (central figure/table PNG), or `qualitative_shift`
   - Scene 4 (`Empirical Findings`): 3 headline empirical estimates
   - Required highlighted pillars: `data`, `empirics` (`theory`/`quantitative` marked `highlighted_in_paper: false` unless claimed in Abstract/Intro).
2. **`theory`** (pure theory / analytical):
   - Scene 2 (`Model`): 3 concise columns describing environment, channel, equilibrium in the paper's words
   - Scene 3 (`Mechanism`): `mechanism_diagram` (3-node causal chain + equilibrium strip) or `author_exhibit`
   - Scene 4 (`Main Results`): `Prop. 1` / `Prop. 2` / `Prop. 3` serif cards (`0` headline numbers allowed)
   - Required highlighted pillar: `theory`.
3. **`quantitative`** (structural / quantitative model + counterfactuals):
   - Scene 2 (`Contribution`): Data · Model & estimation · Counterfactuals
   - Scene 3 (`Empirical Pattern`): `author_exhibit` or `qualitative_shift`
   - Scene 4 (`Quantitative Results`): 3 headline quantitative magnitudes
   - Required highlighted pillar: `quantitative` (+ whichever of `data`/`theory`/`empirics` the Abstract/Intro highlight).
   - **Hybrid reduced-form + structural rule:** If a paper combines reduced-form empirics, a flagship figure PNG, and structural calibration/counterfactuals, choose `--type quantitative --visual author_exhibit`.

## Step-by-Step Workflow

0. **Get the repository (if not already inside a local clone):**
   ```bash
   git clone https://github.com/sfuchs-de/jie-highlight-video.git
   cd jie-highlight-video
   ```
   *(Requires Python 3.10+ only; `.pdf` text extraction uses Poppler's `pdftotext`, while `.txt` drafts require nothing extra.)*

1. **Read the paper's Abstract, Introduction, and candidate exhibits first.**
   Audit which of the four pillars (`data`, `theory`, `empirics`, `quantitative`) the Abstract and Introduction highlight as core contributions. Identify the title, authors, affiliations, DOI (if published online), top 2–3 candidate exhibits, and the main headline estimates/propositions.

2. **Quick Author Preferences Check (4 Short Choices, Pre-Filled With Defaults):**
   Before writing `spec.json` in an interactive session, present a brief 4-point storyboard plan with your **recommended defaults from the paper** so the author can either reply *"defaults look good"* or steer any choice in one message:
   1. **Paper flow:** Confirm `empirical`, `theory`, or `quantitative` *(recommended default)*.
   2. **Scene 3 centerpiece:** Confirm which figure/table PNG to feature (list the top 2–3 candidates, or `mechanism_diagram` / `qualitative_shift`), and whether to add an optional olive `highlight_box` (`{x, y, w, h}` in percent) on a key panel or row. *(Note: the Scene 3 exhibit frame is roughly `2:1` horizontal — wide/landscape figures look sharpest.)*
   3. **Scene 4 headline results (3 pillars):** Confirm the 3 proposed headline numbers (or 3 propositions for theory papers) and which one gets the featured center card.
   4. **Byline, DOI & takeaway:** Confirm author names/affiliations as they should appear, whether the DOI is live yet (or pre-DOI `--offline` mode), and the 1-sentence closing takeaway.
   *(Non-interactive escape hatch: if the author explicitly says "just generate it" or runs unattended, proceed directly with your recommended defaults without blocking.)*

3. **Scaffold `spec.json`:**
   ```bash
   python3 scripts/jie_reel.py init <paper-slug> --type empirical|theory|quantitative [--visual author_exhibit|mechanism_diagram|qualitative_shift]
   ```
   Copy the paper PDF (or `.txt` draft) and optional exhibit PNG into `work/<paper-slug>/`.

4. **Populate `work/<paper-slug>/spec.json`:**
   - Follow `schema/spec.schema.json` (which types `verification.sources` with `authority` in `accepted_manuscript | published_jie_abstract | working_paper`, `contribution_coverage`, `claims`, and optional `visual.highlight_box`).
   - For pre-DOI accepted manuscripts or working papers, use a placeholder bare DOI such as `"10.1016/j.jinteco.2026.000000"` and pass `--offline` to `verify`, `build`, and `bundle`.
   - Use **only exact surface-form words from the paper's body text** (zero invented phrases).
   - Anchor every pillar highlighted in the Abstract/Intro under `verification.contribution_coverage` (with a verbatim quote and exact `required_terms` that appear on screen).
   - Anchor every headline claim and number under `verification.claims` with exact `verbatim_quotes` from the manuscript (split quotes around inline math if `pdftotext` garbles math symbols).

5. **Run verification (must pass before previewing or submitting):**
   ```bash
   python3 scripts/jie_reel.py verify work/<paper-slug>/spec.json
   ```
   *(Add `--offline` if the DOI is not yet live or you have no network access.)* Fix every `[FAIL]` item until `VERIFICATION: PASS` (or `PASS_WITH_WARNINGS` with no unresolved factual drift). Use the printed `S1..S5` per-scene word counts if trimming to `≤ 195`.

6. **Render and open the browser preview with Slide-by-Slide Layout Picker (zero extra installs — Python stdlib only):**
   ```bash
   python3 scripts/jie_reel.py build --html-only work/<paper-slug>/spec.json
   ```
   *(Add `--offline` here too if the DOI is not yet live.)* Open `work/<paper-slug>/preview.html` automatically for the author (`open work/<paper-slug>/preview.html` on macOS, `xdg-open` on Linux, or `start` on Windows) when running interactively, and tell them:
   > *"The preview is open — click **Customize Layouts** in the bottom bar to test Scene 2 (`milestone_rail` / `design_sheet` / `roadmap_ledger` / `benchmark_contrast`), Scene 3 exhibit frames (`gallery` / `full_width` / `borderless`), and Scene 4 findings (`booktabs_table` / `dot_tracks` / `thesis_split` / `micro_bars` / `marginalia` / `vertical_cascade`) live on your paper. Tell me which layouts or copy tweaks you want before I package the submission zip!"*
   If the author selects `dot_tracks` (`F6`) or `micro_bars` (`F1`), ensure every item in `findings.items` has verified draft-based `compare` pairs (`a_value`, `b_value`), re-run `verify` and `build --html-only`, and re-open `preview.html`.
   *(Optional: if Node 22+, Google Chrome, and `ffmpeg` are installed, drop `--html-only` to also render the `1920×1080` MP4 and QA frames.)*

7. **Package the submission bundle for the JIE Media Editor:**
   ```bash
   python3 scripts/jie_reel.py bundle work/<paper-slug>/spec.json
   ```
   *(Add `--offline` if the DOI is not yet live.)* This produces `work/<paper-slug>/<slug>_jie_submission.zip` containing `spec.json` (with `visual.image_path` normalized to `exhibit.<ext>`), `verification_report.md`, `verification_report.json`, `preview.html`, and (if applicable) `exhibit.<ext>`. Send that zip (or `spec.json` + exhibit PNG) to the JIE Media Editor, who can unzip and re-render the canonical 1080p MP4 with `python3 scripts/jie_reel.py build --from-bundle spec.json`.
