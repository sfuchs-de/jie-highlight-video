---
name: jie-highlight-video
description: Generate, verify, and preview a 30.5-second minimalist Journal of International Economics (JIE) Research Highlight video (`spec.json` + browser `preview.html` + optional MP4) strictly within JIE's locked print layout, colors, duration, draft-only vocabulary, and 4-pillar contribution checks. Use when an author or editor asks to build a JIE highlight video from an accepted manuscript PDF and exhibit.
---

# JIE Research Highlight Video Skill

Create a verified, locked-format **30.5-second** *Journal of International Economics* (JIE) Research Highlight from an accepted manuscript (PDF or text) and optional main figure/table PNG.

## Hard Formatting Constraints (Locked by JIE)

Do not attempt to modify layout, colors, fonts, resolution, or duration — `scripts/jie_reel.py` hard-locks all of them and rejects override keys:
- **Canvas & runtime:** `1920×1080`, `30 fps`, **`30.5s`**, silent-first, 5 scenes.
- **Colors:** Paper white (`#FFFFFF`), JIE olive-gold (`#9E9018` / `#6E6410`), warm charcoal (`#181711`). No dark mode, no extra colors.
- **Plain text + `==accent==` only:** Never include raw HTML tags (`<span>`, `<b>`, etc.) in `spec.json`. Wrap at most one short phrase per headline in `==...==` for olive-gold emphasis.
- **Minimalism budgets:** At most **195 visible words** across all 5 scenes (per-scene targets: Scene 1 `≤ 28w`, each Scene 2 step `≤ 22w`, each Scene 4 item `≤ 28w`; Scene 4 `mark` strings `≤ 7` chars render at `64px`, longer marks automatically render at `46px` compact) and at most **10 headline numbers** (zero unexplained econometric jargon or abbreviations like `OLS`, `2SLS`, `PPML`, `GMM`, `CES`, `HS10`, `HS6`, `log points`).
- **Draft-only wording:** Every content word on screen must appear verbatim in the paper's own draft body (`References` and working-paper disclaimers are automatically excluded by `verify`). Do not invent editorial buzzwords.

## Choose the Paper Type (`meta.paper_type`)

1. **`empirical`** (reduced-form / measurement):
   - Scene 2 (`Empirical Design`): Setting & data · Identification · Outcomes
   - Scene 3 (`Main Evidence`): Prefers `author_exhibit` (central figure/table PNG), or `qualitative_shift`
   - Scene 4 (`Empirical Findings`): 3 headline empirical estimates
   - Required highlighted pillars: `data`, `empirics` (`theory`/`quantitative` marked `highlighted_in_paper: false` unless claimed in Abstract/Intro).
2. **`theory`** (pure theory / analytical):
   - Scene 2 (`Model`): 3 concise columns describing environment, channel, equilibrium in the paper's words
   - Scene 3 (`Mechanism`): `mechanism_diagram` (3-node causal chain + equilibrium strip) or `author_exhibit`
   - Scene 4 (`Main Results`): `Prop. 1` / `Prop. 2` / `Prop. 3` serif cards (`0` headline numbers allowed)
   - Required highlighted pillar: `theory`.
3. **`quantitative`** (structural / measurement + counterfactuals):
   - Scene 2 (`Contribution`): Data · Model & estimation · Counterfactuals
   - Scene 3 (`Empirical Pattern`): `qualitative_shift` or `author_exhibit`
   - Scene 4 (`Quantitative Results`): 3 headline quantitative magnitudes
   - Required highlighted pillar: `quantitative` (+ whichever of `data`/`theory`/`empirics` the Abstract/Intro highlight).

## Step-by-Step Workflow

1. **Read the accepted paper's Abstract and Introduction first.**
   Audit which of the four pillars (`data`, `theory`, `empirics`, `quantitative`) the paper highlights as core contributions, and collect the exact DOI, authors, affiliations, main figure/table PNG (if any), and headline quantitative results.
2. **Scaffold `spec.json`:**
   ```bash
   python3 scripts/jie_reel.py init <paper-slug> --type empirical|theory|quantitative [--visual author_exhibit|mechanism_diagram|qualitative_shift]
   ```
   Copy the paper PDF (note: `.pdf` verification uses `pdftotext` from Poppler; a plain-text `.txt` abstract/draft works with zero extra tools) and optional exhibit PNG into `work/<paper-slug>/`.
3. **Populate `work/<paper-slug>/spec.json`:**
   - Follow `schema/spec.schema.json` (which fully documents `verification.sources` with `authority` in `accepted_manuscript | published_jie_abstract | working_paper`, `contribution_coverage`, and `claims`).
   - Use **only exact words from the paper's body text** (zero invented phrases; check singular/plural forms on step titles too).
   - Anchor every pillar highlighted in the Abstract/Intro under `verification.contribution_coverage` (with a verbatim quote and exact `required_terms` that appear on screen).
   - Anchor every headline claim and number under `verification.claims` with exact `verbatim_quotes` from the manuscript (split quotes around inline math if `pdftotext` garbles math symbols).
4. **Run verification (must pass before previewing or submitting):**
   ```bash
   python3 scripts/jie_reel.py verify work/<paper-slug>/spec.json
   ```
   Pass `--offline` if the DOI is not yet live or you have no network access. Fix every `[FAIL]` item until `VERIFICATION: PASS` (or `PASS_WITH_WARNINGS` with no unresolved factual drift).
5. **Render and open the browser preview (zero extra installs needed — Python stdlib only):**
   ```bash
   python3 scripts/jie_reel.py build --html-only work/<paper-slug>/spec.json
   ```
   Open `work/<paper-slug>/preview.html` automatically for the author (`open work/<paper-slug>/preview.html` on macOS, `xdg-open` on Linux, or `start` on Windows) when running interactively so they can watch the locked 30.5s JIE highlight immediately, and link the file path clearly in your reply.
   *(Optional: if Node 22+, Google Chrome, and `ffmpeg` are installed, drop `--html-only` to also render the `1920×1080` MP4 and QA frames.)*
6. **Package the submission bundle for the JIE Media Editor:**
   ```bash
   python3 scripts/jie_reel.py bundle work/<paper-slug>/spec.json
   ```
   This produces `work/<paper-slug>/<slug>_jie_submission.zip` containing `spec.json`, `verification_report.md`, `verification_report.json`, `preview.html`, and (if applicable) `exhibit.png`. Send that zip (or `spec.json` + exhibit PNG) to the JIE Media Editor, who can unzip and re-render cleanly with `python3 scripts/jie_reel.py build --from-bundle spec.json`.
