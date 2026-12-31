# JIE Research Highlight Video — Author Template & Skill

Create a **30.5-second minimalist research highlight video** for an accepted *Journal of International Economics* (JIE) paper using your own AI coding tool or web LLM, while staying strictly inside JIE's locked visual format (white paper, JIE olive-gold `#9E9018`, charcoal ink, `1920×1080`, `30.5s`, `≤ 195` words, draft-only wording).

Authors submit only their verified **`spec.json`** (plus optional main exhibit PNG). The JIE Media Editor re-renders the final MP4 from the canonical template so every JIE video has consistent formatting and playback quality.

---

## Option 1: Point a Coding Agent at This Repo (Claude Code, Codex, Cursor, Gemini CLI, Antigravity)

Clone the repo (or just give your agent the repo URL) and prompt:

> Follow the instructions in `SKILL.md` at `https://github.com/sfuchs-de/jie-highlight-video` to create a JIE Research Highlight for my accepted paper `paper.pdf` (highlighting `figure1.png` as the main exhibit). Run `verify`, build `preview.html`, and package the submission zip.

Requirements: **Python 3.10+ only** (zero `pip install` needed for `init`, `verify`, `build --html-only`, and `bundle`; `.pdf` source verification uses Poppler's `pdftotext`, while `.txt` drafts require nothing extra). Optional local MP4 rendering uses Node 22+, Chrome, and `ffmpeg`.

```bash
# Manual CLI equivalents
python3 scripts/jie_reel.py init my-paper --type quantitative --visual author_exhibit
python3 scripts/jie_reel.py verify work/my-paper/spec.json
python3 scripts/jie_reel.py build --html-only work/my-paper/spec.json
python3 scripts/jie_reel.py bundle work/my-paper/spec.json
# Media Editor re-render from unzipped author submission bundle:
python3 scripts/jie_reel.py build --from-bundle spec.json
```

---

## Option 2: No Terminal / Web LLM Only (ChatGPT, Claude.ai, Gemini) + Browser Previewer

1. Open the **Browser Previewer** at **[sfuchs-de.github.io/jie-highlight-video](https://sfuchs-de.github.io/jie-highlight-video/)** (runs 100% in your browser; nothing is uploaded) and click **Copy Web AI Prompt** *(or copy [`PROMPT_FOR_WEB_LLM.md`](PROMPT_FOR_WEB_LLM.md))*.
2. Paste the prompt into ChatGPT, Claude.ai, or Gemini and attach your accepted paper PDF.
3. Paste the returned `spec.json` into the previewer (and optionally drop your main figure PNG for Scene 3).
4. Watch the live 60fps preview in the exact locked JIE layout, check that all format checks show **VALID**, and click **Download Verified spec.json**.
5. Send `spec.json` (and your exhibit PNG, if used) to the JIE Media Editor.

---

## Three Paper-Type Flows

| `paper_type` | Scene 2 (3 Columns) | Scene 3 Visual | Scene 4 (3 Pillars) |
|---|---|---|---|
| `empirical` | Empirical Design (Setting & data · Identification · Outcomes) | Author figure/table (`author_exhibit`) or directional shift | 3 headline causal/empirical estimates |
| `theory` | Model (Environment · Channel · Equilibrium) | 3-node `mechanism_diagram` + equilibrium strip (or `author_exhibit`) | `Prop. 1` / `Prop. 2` / `Prop. 3` serif results (`0` numbers allowed) |
| `quantitative` | Contribution (Data · Model & estimation · Counterfactuals) | `qualitative_shift` or `author_exhibit` | 3 headline quantitative magnitudes |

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
