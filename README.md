# JIE Research Highlight Video — Author Template & Skill

Create a **30.5-second minimalist research highlight video** for an accepted *Journal of International Economics* (JIE) paper using your own AI coding tool or web LLM, while staying strictly inside JIE's locked visual format (white paper, JIE olive-gold `#9E9018`, charcoal ink, `1920×1080`, `30.5s`, `≤ 195` words, draft-only wording).

Authors submit only their verified **`spec.json`** (plus optional main exhibit PNG). The JIE Media Editor re-renders the final MP4 from the canonical template so every JIE video has consistent formatting and playback quality.

---

## Option 1: Point Your AI Assistant at This Repo (Recommended)

Point Claude Code, Codex, Cursor, Gemini CLI, or Antigravity at this repository alongside your accepted PDF (and optional main exhibit PNG):

> Follow `SKILL.md` at `https://github.com/sfuchs-de/jie-highlight-video` to create a 30.5-second JIE Research Highlight for my accepted paper `paper.pdf` (and optional exhibit PNG). First propose a brief 4-point storyboard plan with defaults so I can confirm or tweak the exhibit and headline results, then verify it, open `preview.html` for a quick review, and package the submission zip.

Your assistant handles everything locally — checks your preferences on the exhibit and headline numbers (or uses paper defaults if you say "just generate it"), verifies draft-only wording and contribution coverage, opens `preview.html` in your browser for a quick polish pass, and creates `<slug>_jie_submission.zip` to send back to the JIE Media Editor.

Requirements: **Python 3.10+ only** (zero `pip install` needed for `init`, `verify`, `build --html-only`, and `bundle`; `.pdf` source verification uses Poppler's `pdftotext`, while `.txt` drafts require nothing extra). Optional local MP4 rendering uses Node 22+, Chrome, and `ffmpeg`.

```bash
# Manual CLI equivalents (add --offline on verify/build/bundle if DOI is not yet live)
python3 scripts/jie_reel.py init my-paper --type quantitative --visual author_exhibit
python3 scripts/jie_reel.py verify work/my-paper/spec.json
python3 scripts/jie_reel.py build --html-only work/my-paper/spec.json
python3 scripts/jie_reel.py bundle work/my-paper/spec.json
# Media Editor re-render from unzipped author submission bundle:
python3 scripts/jie_reel.py build --from-bundle spec.json
```

---

## Option 2: No Terminal / Browser Chat Only (ChatGPT, Claude.ai, Gemini)

1. Open the showcase page at **[sfuchs-de.github.io/jie-highlight-video](https://sfuchs-de.github.io/jie-highlight-video/)** and click **Using ChatGPT / Claude in a browser?** at the bottom right.
2. Click **Copy Web AI Prompt**, attach your accepted paper PDF in ChatGPT / Claude.ai / Gemini, confirm or tweak the 4-point storyboard defaults, and get your `spec.json`.
3. Paste or drop the returned `spec.json` (plus your optional exhibit PNG) into the modal, click **Preview on Stage**, and click **Download Verified spec.json** to send to the JIE Media Editor.

---

## Curated JIE Layout Presets & Slide-by-Slide Picker

Every video keeps JIE's locked `C1` olive-gold spine bookends, white paper palette, `30.5s` pacing, and `≤ 195`-word budget, while letting authors pick the clearest editorial layout for each slide directly inside `preview.html` (click **Customize Layouts** in the bottom bar):

| Slide | Curated JIE Presets (Validated by `verify`) |
|---|---|
| **Scene 2 (Setup / Framework)** | `milestone_rail` *(default)* · `design_sheet` · `roadmap_ledger` · `benchmark_contrast` |
| **Scene 3 (Evidence / Mechanism)** | `author_exhibit` (`gallery` / `full_width` / `borderless`) · `qualitative_shift` · `comparison_bars` · `mechanism_diagram` · `regime_matrix` |
| **Scene 4 (Findings — no blow-up KPIs)** | `booktabs_table` (`F2`) · `dot_tracks` (`F6`) · `thesis_split` (`F5`) · `micro_bars` (`F1`) · `marginalia` (`F3`) · `vertical_cascade` (`F4`) |

## What the Verification Step Checks

Running `python3 scripts/jie_reel.py verify <spec.json>` enforces:
- **Locked JIE presentation:** Rejects custom colors, CSS, timing/duration overrides, and raw HTML tags (use `==phrase==` for olive-gold accent).
- **Minimalism budgets:** `≤ 195` visible words across all 5 scenes and `≤ 10` headline numbers.
- **Draft-only wording:** Every content word on screen must appear in your paper's body text (`References` and working-paper disclaimers are automatically excluded).
- **Abstract & Intro contribution coverage:** Checks that whichever of `data`, `theory`, `empirics`, and `quantitative` your Abstract/Intro highlight are reflected on screen.
- **Verbatim claim grounding:** Every headline number and claim anchors to exact quotes in your manuscript.

## Examples

Run verification and browser preview on the included examples:

```bash
python3 scripts/jie_reel.py verify --offline examples/quantitative/spec.json
python3 scripts/jie_reel.py verify --offline examples/theory/spec.json
python3 scripts/jie_reel.py verify --offline examples/empirical/spec.json
```
