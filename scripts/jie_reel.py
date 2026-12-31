#!/usr/bin/env python3
"""
jie_reel.py — Locked-format JIE Research Highlight builder & verifier (for JIE authors and editors).

Design constraints (hard-locked by JIE):
  - Pure white paper (#FFFFFF), JIE olive-gold (#9E9018 / #6E6410), warm charcoal (#181711)
  - 1920x1080, 30 fps, 30.5 seconds silent-first H.264 MP4 across 5 scenes
  - Plain text with ==phrase== emphasis only (no raw HTML, no custom CSS/colors/timings)
  - Pure Python 3.10+ stdlib for `init`, `verify`, `build --html-only`, and `bundle`

Usage:
  python3 scripts/jie_reel.py init <slug> --type empirical|theory|quantitative
  python3 scripts/jie_reel.py verify <path/to/spec.json> [--offline]
  python3 scripts/jie_reel.py build <path/to/spec.json> [--html-only] [--offline]
  python3 scripts/jie_reel.py bundle <path/to/spec.json> [--offline]
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import html as html_lib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CAPTURE_SCRIPT = ROOT / "scripts" / "capture_reel.mjs"

# Hard-locked JIE presentation invariants (cannot be overridden by spec.json)
LOCKED_DURATION_S = 30.5
LOCKED_FPS = 30
LOCKED_WIDTH = 1920
LOCKED_HEIGHT = 1080
LOCKED_TIMINGS = {
    "s1": [0.0, 5.2],
    "s2": [5.0, 11.4],
    "s3": [11.2, 19.2],
    "s4": [19.0, 26.0],
    "s5": [25.8, 30.5],
}

FORBIDDEN_TOP_KEYS = {"timings", "css", "style", "colors", "palette", "theme", "fonts"}
FORBIDDEN_META_KEYS = {"duration_s", "fps", "width", "height", "css", "colors", "palette", "theme"}
RAW_HTML_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9]*(?:\s[^>]*)?/?>")

MAX_HEADLINE_NUMBERS = 10
MAX_TOTAL_WORDS = 195
DEFAULT_STRICT_DRAFT_VOCABULARY = True

GRAMMAR_AND_UNIT_ALLOWLIST = {
    "a", "an", "the", "and", "or", "of", "in", "to", "for", "by", "on", "at",
    "from", "with", "as", "but", "not", "is", "are", "was", "were",
    "pp", "u", "s", "us",
}

CHROME_FIELD_ALLOWLIST = {
    "journal", "international", "economics", "jie",
    "new", "research", "highlight", "idea", "contribution", "approach", "method",
    "empirical", "design", "main", "evidence", "findings", "model", "mechanism",
    "pattern", "implication", "equilibrium", "results", "quantitative",
    "takeaway", "read", "paper", "figure", "table", "panel", "central", "exhibit",
}
STRUCTURAL_MARK_ALLOWLIST = {"prop", "thm", "cor", "lem", "i", "ii", "iii", "iv"}
CONTRIBUTION_PILLARS = ("data", "theory", "empirics", "quantitative")

PAPER_TYPE_FLOWS: dict[str, dict[str, Any]] = {
    "empirical": {
        "label": "Empirical",
        "scene2_kicker": "Empirical Design",
        "scene3_kicker": "Main Evidence",
        "scene4_kicker": "Empirical Findings",
        "nav_labels": ["1 Cover", "2 Design", "3 Evidence", "4 Findings", "5 End"],
        "preferred_visual_modes": ("author_exhibit", "qualitative_shift"),
        "required_highlighted_pillars": ("data", "empirics"),
        "step_titles": ("Setting & data", "Identification", "Outcomes"),
        "allow_zero_numbers": False,
    },
    "theory": {
        "label": "Theory",
        "scene2_kicker": "Model",
        "scene3_kicker": "Mechanism",
        "scene4_kicker": "Main Results",
        "nav_labels": ["1 Cover", "2 Model", "3 Mechanism", "4 Results", "5 End"],
        "preferred_visual_modes": ("mechanism_diagram", "author_exhibit"),
        "required_highlighted_pillars": ("theory",),
        "step_titles": ("Environment", "Friction", "Equilibrium"),
        "allow_zero_numbers": True,
    },
    "quantitative": {
        "label": "Quantitative",
        "scene2_kicker": "Contribution",
        "scene3_kicker": "Empirical Pattern",
        "scene4_kicker": "Quantitative Results",
        "nav_labels": ["1 Cover", "2 Method", "3 Pattern", "4 Results", "5 End"],
        "preferred_visual_modes": ("qualitative_shift", "author_exhibit"),
        "required_highlighted_pillars": ("quantitative",),
        "step_titles": ("Data", "Model & estimation", "Counterfactuals"),
        "allow_zero_numbers": False,
    },
}

CHROME_LOCATIONS = {
    "Scene 1 (kicker)",
    "Scene 2 (kicker)",
    "Scene 3 (kicker)",
    "Scene 3 (exhibit_label)",
    "Scene 3 (takeaway_kicker)",
    "Scene 3 (implication_label)",
    "Scene 4 (kicker)",
}

JARGON_PATTERNS = [
    r"\bLFTTD\b",
    r"\bHS10\b",
    r"\bHS6\b",
    r"\bGMM\b",
    r"\bPPML\b",
    r"\bOLS\b",
    r"\b2SLS\b",
    r"\bCES\b",
    r"\blog points\b",
    r"λ_",
    r"σ_",
]


def resolve_ffmpeg() -> str:
    env_bin = os.environ.get("JIE_FFMPEG")
    if env_bin and Path(env_bin).exists():
        return env_bin

    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        try:
            r = subprocess.run([sys_ffmpeg, "-version"], capture_output=True, timeout=5)
            if r.returncode == 0:
                return sys_ffmpeg
        except Exception:
            pass

    uv_bin = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
    if Path(uv_bin).exists():
        out = subprocess.check_output(
            [uv_bin, "run", "--with", "imageio-ffmpeg", "python3", "-c",
             "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"],
            text=True,
        ).strip().splitlines()[-1]
        if Path(out).exists():
            return out

    raise RuntimeError(
        "No working ffmpeg binary found. Install ffmpeg (or use --html-only for browser preview)."
    )


def strip_accent_markers(text: str) -> str:
    return re.sub(r"==([^=]+)==", r"\1", text or "").strip()


def normalize_for_match(text: str) -> str:
    s = strip_accent_markers(text).lower()
    s = s.replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-").replace("\u00a0", " ")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def read_source_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        pdftotext = shutil.which("pdftotext")
        if not pdftotext:
            raise RuntimeError("pdftotext not found; install poppler or provide a .txt abstract/draft extract")
        raw = subprocess.check_output([pdftotext, str(path), "-"], text=True)
        return re.sub(r"([A-Za-z])-\s*\n\s*([a-z])", r"\1\2", raw)
    return path.read_text(encoding="utf-8")


def clean_draft_body(txt: str) -> str:
    """Strip References/Bibliography and pre-Abstract institutional disclaimers so only author prose remains."""
    ref_matches = list(re.finditer(r"(?m)^\s*(?:References|Bibliography)\s*$", txt))
    if ref_matches:
        start = ref_matches[-1].start()
        tail = txt[ref_matches[-1].end():]
        next_sec = re.search(r"(?m)^\s*(?:Appendix|Online\s+Appendix|Tables|Figures)\b", tail)
        end = ref_matches[-1].end() + next_sec.start() if next_sec else len(txt)
        txt = txt[:start] + "\n" + txt[end:]

    abs_m = re.search(r"(?m)^\s*Abstract\s*$", txt)
    if abs_m and abs_m.start() > 400:
        preamble = txt[:abs_m.start()]
        if re.search(r"not undergone|working papers? are circulated|views expressed|center for economic studies", preamble, re.I):
            disc_m = re.search(
                r"(?m)^.*(?:research program|not undergone|working papers? are circulated|views expressed).*$",
                preamble,
                re.I,
            )
            if disc_m:
                txt = preamble[:disc_m.start()] + "\n" + txt[abs_m.start():]
    return txt


def extract_vocab_tokens(text: str) -> list[str]:
    s = strip_accent_markers(text)
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u2013", "-").replace("\u2014", "-")
    s = re.sub(r"'s\b", "", s, flags=re.IGNORECASE)
    return re.findall(r"[a-z]+", s.lower())


def prepare_render_payload(spec: dict[str, Any], spec_dir: Path) -> dict[str, Any]:
    """Build sanitized, locked-presentation render payload (never honors layout/timing overrides)."""
    payload = json.loads(json.dumps(spec))
    meta = payload.setdefault("meta", {})
    doi_bare = (meta.get("doi_bare") or "").strip()
    meta["doi_bare"] = doi_bare
    meta["doi_display"] = f"doi.org/{doi_bare}" if doi_bare else ""
    meta["duration_s"] = LOCKED_DURATION_S
    meta["fps"] = LOCKED_FPS
    meta["width"] = LOCKED_WIDTH
    meta["height"] = LOCKED_HEIGHT
    payload["timings"] = LOCKED_TIMINGS

    vis = payload.get("visual") or {}
    if vis.get("image_path"):
        img_p = Path(vis["image_path"])
        if not img_p.is_absolute():
            img_p = (spec_dir / img_p).resolve()
        if img_p.exists():
            ext = img_p.suffix.lower()
            mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
            b64 = base64.b64encode(img_p.read_bytes()).decode("ascii")
            vis["image_data_uri"] = f"data:{mime};base64,{b64}"
    return payload


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__PAGE_TITLE__</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 100%; height: 100%;
    background: #EFECE3;
    overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
    color: #181711;
  }
  #outer {
    width: 100vw; height: 100vh;
    display: flex; flex-direction: column;
    align-items: center; justify-content: center;
    padding-bottom: 56px;
    background: #EAE7DD;
  }
  #stageWrap {
    position: relative; width: 1920px; height: 1080px;
    transform-origin: center center; overflow: hidden;
    background: #FFFFFF;
    box-shadow: 0 20px 60px rgba(24, 23, 17, 0.12);
    flex-shrink: 0;
  }
  body.capture-mode #outer { display: block; width: 1920px; height: 1080px; padding: 0; background: #FFFFFF; }
  body.capture-mode #stageWrap { box-shadow: none; transform: none !important; }
  body.capture-mode #playerBar { display: none !important; }
  #stage { position: absolute; inset: 0; width: 1920px; height: 1080px; background: #FFFFFF; }
  #leftSpine { position: absolute; left: 0; top: 0; bottom: 0; width: 14px; background: #9E9018; z-index: 25; }
  #topChrome {
    position: absolute; top: 52px; left: 112px; right: 112px;
    padding-bottom: 18px; border-bottom: 1px solid #E8E4D4;
    display: flex; align-items: center; justify-content: space-between;
    z-index: 20; opacity: 0;
  }
  .brand-row { display: flex; align-items: center; gap: 14px; }
  .brand-mark {
    background: #9E9018; color: #181711; font-weight: 800; font-size: 13px;
    letter-spacing: 0.04em; padding: 5px 10px; border-radius: 2px;
  }
  .brand-name { font-size: 13.5px; font-weight: 700; letter-spacing: 0.15em; text-transform: uppercase; color: #6B675A; }
  .prog-track { width: 180px; height: 3px; background: #EBE7D9; overflow: hidden; }
  .prog-fill { height: 100%; width: 0%; background: #9E9018; }
  #footnote {
    position: absolute; bottom: 34px; left: 112px; right: 112px;
    font-size: 15px; font-style: italic; color: #827E70;
    display: flex; justify-content: space-between; align-items: center;
    z-index: 20; opacity: 0;
  }
  .foot-right { font-style: normal; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13.5px; color: #6E6410; font-weight: 600; }
  .scene { position: absolute; inset: 0; opacity: 0; pointer-events: none; }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .tnum { font-variant-numeric: tabular-nums; }
  .kicker { font-size: 14.5px; font-weight: 700; letter-spacing: 0.18em; text-transform: uppercase; color: #6E6410; }
  .scene-h1 { font-family: Georgia, "Charter", "Times New Roman", serif; font-size: 54px; line-height: 1.16; font-weight: 700; color: #181711; letter-spacing: -0.015em; }
  .jie-em { color: #6E6410; }

  /* Scene 1 */
  .s1-split { position: absolute; inset: 0; display: flex; }
  .s1-cover {
    width: 540px; height: 1080px; background: #9E9018; color: #181711;
    padding: 84px 58px 60px 64px;
    display: flex; flex-direction: column; justify-content: space-between; flex-shrink: 0;
  }
  .s1-journal { font-size: 27px; line-height: 1.14; font-weight: 700; letter-spacing: -0.01em; color: #181711; }
  .s1-journal .caps { display: block; font-size: 29px; font-weight: 900; letter-spacing: 0.01em; }
  .s1-rule-dark { width: 54px; height: 3px; background: #181711; margin: 28px 0 34px; }
  .s1-tag { font-size: 13.5px; font-weight: 800; letter-spacing: 0.16em; text-transform: uppercase; color: #2B2812; }
  .s1-cover-foot {
    border-top: 1.5px solid rgba(24, 23, 17, 0.28); padding-top: 18px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 15px; line-height: 1.75; color: #221F0F;
  }
  .s1-page { flex: 1; padding: 108px 124px 108px 116px; display: flex; flex-direction: column; justify-content: center; background: #FFFFFF; }
  .s1-title { font-family: Georgia, "Charter", "Times New Roman", serif; font-size: 70px; line-height: 1.13; font-weight: 700; color: #181711; margin: 20px 0 24px; max-width: 1060px; }
  .s1-byline { margin-bottom: 34px; }
  .s1-authors-page { font-family: Georgia, "Charter", "Times New Roman", serif; font-size: 31px; line-height: 1.32; font-style: italic; color: #181711; margin-bottom: 6px; }
  .s1-affil-page { font-size: 19px; line-height: 1.4; color: #6B675A; }
  .s1-divider { width: 84px; height: 3px; background: #9E9018; margin-bottom: 30px; }
  .s1-question { font-family: Georgia, "Charter", "Times New Roman", serif; font-size: 35px; line-height: 1.38; color: #423F35; max-width: 940px; }
  .s1-meta-strip {
    margin-top: 38px; padding-top: 18px; border-top: 1px solid #E5E1D0;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 16.5px; letter-spacing: 0.04em; color: #6E6410; font-weight: 600; max-width: 720px;
  }

  /* Scene 2 */
  .s2-wrap { position: absolute; inset: 164px 112px 126px 112px; display: flex; flex-direction: column; justify-content: space-between; }
  .s2-head .kicker { margin-bottom: 14px; }
  .s2-steps { display: grid; grid-template-columns: repeat(3, 1fr); gap: 72px; align-items: start; padding-top: 24px; }
  .idea-col { padding-top: 34px; border-top: 2px solid #E4E0CE; position: relative; }
  .idea-bar { position: absolute; top: -2px; left: 0; height: 4px; width: 0%; background: #9E9018; }
  .idea-num { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 16px; font-weight: 700; letter-spacing: 0.14em; color: #9E9018; margin-bottom: 22px; }
  .idea-title { font-family: Georgia, "Charter", "Times New Roman", serif; font-size: 36px; line-height: 1.22; font-weight: 700; color: #181711; margin-bottom: 18px; }
  .idea-body { font-size: 24px; line-height: 1.52; color: #524F44; }

  /* Scene 3 */
  .s3-wrap { position: absolute; inset: 152px 112px 104px 112px; display: flex; flex-direction: column; justify-content: space-between; }
  .s3-head .kicker { margin-bottom: 12px; }
  .s3-canvas { flex: 1; display: flex; align-items: center; padding-top: 12px; }
  .exhibit-grid { width: 100%; height: 600px; display: grid; grid-template-columns: 1100px 1fr; gap: 56px; align-items: center; }
  .exhibit-frame { height: 580px; border: 1px solid #E5E1D0; background: #FFFFFF; padding: 20px 24px; display: flex; flex-direction: column; overflow: hidden; }
  .exhibit-bar {
    display: flex; justify-content: space-between; align-items: center;
    padding-bottom: 12px; margin-bottom: 14px; border-bottom: 1px solid #ECE8DA;
    font-size: 13px; font-weight: 700; letter-spacing: 0.14em; text-transform: uppercase; color: #6E6410; flex-shrink: 0;
  }
  .exhibit-cap { font-weight: 500; letter-spacing: 0; text-transform: none; color: #6E6A5E; font-size: 14.5px; font-style: italic; }
  .exhibit-img-wrap { flex: 1; min-height: 0; position: relative; display: flex; align-items: center; justify-content: center; overflow: hidden; }
  .exhibit-zoom { position: relative; display: inline-flex; align-items: center; justify-content: center; max-width: 94%; max-height: 94%; transform-origin: center center; }
  .exhibit-zoom img { display: block; max-width: 100%; max-height: 470px; object-fit: contain; }
  .exhibit-placeholder { color: #8A8577; font-size: 20px; font-style: italic; text-align: center; padding: 24px; border: 1.5px dashed #D6D1BE; }
  .exhibit-hl-box { position: absolute; border: 3px solid #9E9018; background: rgba(158, 144, 24, 0.06); pointer-events: none; opacity: 0; }
  .exhibit-side { padding-left: 34px; border-left: 3px solid #9E9018; }
  .exhibit-side-kicker { font-size: 13.5px; font-weight: 700; letter-spacing: 0.16em; text-transform: uppercase; color: #6E6410; margin-bottom: 14px; }
  .exhibit-side-title { font-family: Georgia, serif; font-size: 36px; line-height: 1.22; font-weight: 700; color: #181711; margin-bottom: 20px; }
  .exhibit-side-body { font-size: 23px; line-height: 1.52; color: #4E4B40; }

  .mech-wrap { width: 100%; display: flex; flex-direction: column; gap: 44px; }
  .mech-chain { width: 100%; display: grid; grid-template-columns: 1fr 84px 1fr 84px 1fr; gap: 12px; align-items: stretch; }
  .mech-node { border-top: 2.5px solid #181711; border-right: 1px solid #ECE8DA; border-bottom: 1px solid #ECE8DA; border-left: 1px solid #ECE8DA; padding: 34px 34px 32px; background: #FFFFFF; display: flex; flex-direction: column; }
  .mech-node.is-core { border-top: 4px solid #9E9018; border-color: #E3DEC8; border-top-color: #9E9018; background: #FAF8F0; }
  .mech-tag { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 14px; font-weight: 700; letter-spacing: 0.14em; text-transform: uppercase; color: #6E6410; margin-bottom: 16px; }
  .mech-title { font-family: Georgia, "Charter", "Times New Roman", serif; font-size: 32px; line-height: 1.22; font-weight: 700; color: #181711; margin-bottom: 16px; }
  .mech-body { font-size: 22.5px; line-height: 1.48; color: #4E4B40; }
  .mech-arrow-wrap { display: flex; align-items: center; justify-content: center; }
  .mech-foot { padding: 22px 30px; background: #F7F5EE; border-left: 4px solid #9E9018; border-top: 1px solid #E5E1D0; border-right: 1px solid #E5E1D0; border-bottom: 1px solid #E5E1D0; display: flex; align-items: baseline; gap: 24px; }
  .mech-foot-tag { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13.5px; font-weight: 700; letter-spacing: 0.14em; text-transform: uppercase; color: #6E6410; flex-shrink: 0; }
  .mech-foot-text { font-family: Georgia, "Charter", "Times New Roman", serif; font-size: 23.5px; line-height: 1.4; color: #181711; }

  /* Scene 4 */
  .s4-wrap { position: absolute; inset: 160px 112px 116px 112px; display: flex; flex-direction: column; justify-content: space-between; }
  .s4-head .kicker { margin-bottom: 14px; }
  .s4-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 56px; align-items: stretch; }
  .finding-col { padding: 40px 0 28px; border-top: 2.5px solid #181711; display: flex; flex-direction: column; justify-content: flex-start; }
  .finding-col.featured { border-top: 4px solid #9E9018; background: #FAF8F0; padding: 40px 38px 36px; border-bottom: 1px solid #E5E0CA; }
  .finding-mark { font-family: Georgia, "Charter", "Times New Roman", serif; font-size: 64px; line-height: 1.05; font-weight: 700; color: #6E6410; margin-bottom: 22px; white-space: nowrap; }
  .finding-mark.compact { font-size: 46px; padding-top: 10px; padding-bottom: 8px; }
  .finding-col:not(.featured) .finding-mark { color: #181711; }
  .finding-kicker { font-size: 13.5px; font-weight: 700; letter-spacing: 0.16em; text-transform: uppercase; color: #6E6410; margin-bottom: 10px; }
  .finding-title { font-family: Georgia, serif; font-size: 32px; line-height: 1.24; font-weight: 700; color: #181711; margin-bottom: 18px; }
  .finding-body { font-size: 22.5px; line-height: 1.5; color: #4E4B40; }

  /* Scene 5 */
  .s5-split { position: absolute; inset: 0; display: flex; }
  .s5-left { flex: 1; padding: 120px 104px 120px 120px; display: flex; flex-direction: column; justify-content: center; }
  .s5-thesis { font-family: Georgia, serif; font-size: 62px; line-height: 1.16; font-weight: 700; color: #181711; margin: 22px 0 30px; max-width: 960px; }
  .s5-sub { font-size: 26px; line-height: 1.5; color: #524F44; max-width: 820px; margin-bottom: 52px; }
  .doi-strip {
    display: inline-flex; align-items: center; padding: 16px 26px; background: #F7F5EE;
    border-left: 4px solid #9E9018; border-top: 1px solid #E3DFCC; border-right: 1px solid #E3DFCC; border-bottom: 1px solid #E3DFCC;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 21px; color: #181711; font-weight: 600; width: fit-content;
  }
  .s5-cover {
    width: 540px; height: 1080px; background: #9E9018; color: #181711;
    padding: 84px 58px 60px 58px; display: flex; flex-direction: column; justify-content: space-between; flex-shrink: 0;
  }
  .s5-cover-title { font-family: Georgia, serif; font-size: 36px; line-height: 1.24; font-weight: 700; margin-bottom: 18px; }
  .s5-cover-authors { font-family: Georgia, serif; font-style: italic; font-size: 23px; color: #272411; }

  #playerBar {
    position: fixed; bottom: 12px; left: 50%; transform: translateX(-50%);
    max-width: calc(100vw - 20px); background: rgba(255, 255, 255, 0.96);
    border: 1px solid #D8D3BE; box-shadow: 0 8px 28px rgba(24, 23, 17, 0.12);
    padding: 8px 14px; border-radius: 99px;
    display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 10px;
    z-index: 100; font-size: 12px; color: #181711;
  }
  #playerBar button { background: #9E9018; color: #181711; border: none; border-radius: 99px; padding: 5px 13px; font-weight: 700; cursor: pointer; font-size: 12px; }
  #playerBar button.sec { background: #F4F1E6; color: #3E3B31; border: 1px solid #E0DBC7; padding: 4px 10px; font-weight: 600; }
  #scrub { width: 165px; accent-color: #9E9018; }
</style>
</head>
<body>
<div id="outer">
  <div id="stageWrap">
    <div id="stage">
      <div id="leftSpine"></div>
      <div id="topChrome">
        <div class="brand-row">
          <div class="brand-mark">JIE</div>
          <div class="brand-name">Journal of International Economics</div>
        </div>
        <div class="prog-track"><div id="progFill" class="prog-fill"></div></div>
      </div>

      <section id="scene1" class="scene">
        <div class="s1-split">
          <div class="s1-cover" id="s1Cover">
            <div>
              <div class="s1-journal">Journal of<span class="caps">INTERNATIONAL</span><span class="caps">ECONOMICS</span></div>
              <div class="s1-rule-dark"></div>
              <div class="s1-tag">Research Highlight</div>
            </div>
            <div class="s1-cover-foot">
              <div id="s1CoverDoi"></div>
              <div>ISSN 0022-1996</div>
            </div>
          </div>
          <div class="s1-page">
            <div class="kicker" id="s1Kicker"></div>
            <h1 class="s1-title" id="s1Title"></h1>
            <div class="s1-byline" id="s1Byline">
              <div class="s1-authors-page" id="s1Authors"></div>
              <div class="s1-affil-page" id="s1Affil"></div>
            </div>
            <div class="s1-divider" id="s1Divider"></div>
            <div class="s1-question" id="s1Question"></div>
            <div class="s1-meta-strip" id="s1MetaStrip"></div>
          </div>
        </div>
      </section>

      <section id="scene2" class="scene">
        <div class="s2-wrap">
          <div class="s2-head">
            <div class="kicker" id="s2Kicker"></div>
            <h2 class="scene-h1" id="s2Headline"></h2>
          </div>
          <div class="s2-steps" id="s2Steps"></div>
          <div style="height:24px"></div>
        </div>
      </section>

      <section id="scene3" class="scene">
        <div class="s3-wrap">
          <div class="s3-head">
            <div class="kicker" id="s3Kicker"></div>
            <h2 class="scene-h1" id="s3Headline"></h2>
          </div>
          <div class="s3-canvas" id="s3Canvas">
            <svg id="visSvg" viewBox="0 0 1696 560" width="1696" height="560"></svg>
          </div>
        </div>
      </section>

      <section id="scene4" class="scene">
        <div class="s4-wrap">
          <div class="s4-head">
            <div class="kicker" id="s4Kicker"></div>
            <h2 class="scene-h1" id="s4Headline"></h2>
          </div>
          <div class="s4-grid" id="s4Grid"></div>
          <div style="height:16px"></div>
        </div>
      </section>

      <section id="scene5" class="scene">
        <div class="s5-split">
          <div class="s5-left" id="s5Left">
            <div class="kicker">Takeaway</div>
            <h2 class="s5-thesis" id="s5Thesis"></h2>
            <p class="s5-sub" id="s5Sub"></p>
            <div class="doi-strip" id="s5Doi"></div>
          </div>
          <div class="s5-cover" id="s5Cover">
            <div>
              <div class="s1-journal">Journal of<span class="caps">INTERNATIONAL</span><span class="caps">ECONOMICS</span></div>
              <div class="s1-rule-dark"></div>
              <div class="s5-cover-title" id="s5CoverTitle"></div>
              <div class="s5-cover-authors" id="s5CoverAuthors"></div>
            </div>
            <div class="s1-cover-foot">
              <div id="s5CoverDoi"></div>
              <div>X &middot; Bluesky &middot; LinkedIn &middot; @JIntlEcon</div>
            </div>
          </div>
        </div>
      </section>

      <div id="footnote">
        <span id="footLeft"></span>
        <span id="footRight" class="foot-right"></span>
      </div>
    </div>
  </div>
</div>

<div id="playerBar">
  <button id="playBtn">Pause</button>
  <input id="scrub" type="range" min="0" max="30.5" step="0.0333" value="0" />
  <span id="timeReadout" class="mono tnum">00.0s / 30.5s</span>
  <button class="sec" data-jump="2.8">1 Cover</button>
  <button class="sec" data-jump="9.8">2 Method</button>
  <button class="sec" data-jump="16.2">3 Evidence</button>
  <button class="sec" data-jump="22.4">4 Results</button>
  <button class="sec" data-jump="27.5">5 End</button>
</div>

<script>
const SPEC = __SPEC_JSON__;
const IS_CAPTURE = new URLSearchParams(window.location.search).get("capture") === "1";
if (IS_CAPTURE) document.body.classList.add("capture-mode");

const T = SPEC.timings;
const DURATION = SPEC.meta.duration_s;

function escHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderAccent(s) {
  return escHtml(s).replace(/==([^=]+)==/g, '<span class="jie-em">$1</span>');
}

function clamp(v, a = 0, b = 1) { return Math.max(a, Math.min(b, v)); }
function prog(t, start, dur) { return clamp((t - start) / dur, 0, 1); }
function easeOutCubic(x) { return 1 - Math.pow(1 - clamp(x), 3); }
function easeInOutCubic(x) {
  x = clamp(x);
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
}
function sceneAlpha(t, start, end, fadeIn = 0.5, fadeOut = 0.45) {
  if (t < start - 0.05 || t > end + 0.05) return 0;
  return Math.min(
    fadeIn > 0 ? easeOutCubic(prog(t, start, fadeIn)) : 1,
    fadeOut > 0 ? 1 - easeInOutCubic(prog(t, end - fadeOut, fadeOut)) : 1
  );
}

function initDOM() {
  document.getElementById("s1Kicker").textContent = SPEC.cover.kicker || "New Research";
  document.getElementById("s1Title").innerHTML = renderAccent(SPEC.cover.title);
  document.getElementById("s1Question").textContent = SPEC.cover.question || "";
  const ms = document.getElementById("s1MetaStrip");
  if (SPEC.cover.meta_strip) {
    ms.textContent = SPEC.cover.meta_strip;
  } else {
    ms.style.display = "none";
  }
  document.getElementById("s1Authors").textContent = SPEC.meta.authors || "";
  document.getElementById("s1Affil").textContent = SPEC.meta.affiliations || "";
  document.getElementById("s1CoverDoi").textContent = SPEC.meta.doi_bare || "";

  document.getElementById("s2Kicker").textContent = SPEC.idea.kicker || "";
  document.getElementById("s2Headline").innerHTML = renderAccent(SPEC.idea.headline);
  document.getElementById("s2Steps").innerHTML = (SPEC.idea.steps || []).slice(0, 3).map((st, i) => `
    <div class="idea-col" id="ideaCol_${i}">
      <div class="idea-bar" id="ideaBar_${i}"></div>
      <div class="idea-num">${escHtml(st.num)}</div>
      <div class="idea-title">${escHtml(st.title)}</div>
      <div class="idea-body">${escHtml(st.body)}</div>
    </div>
  `).join("");

  document.getElementById("s3Kicker").textContent = SPEC.visual.kicker || "";
  document.getElementById("s3Headline").innerHTML = renderAccent(SPEC.visual.headline);
  buildMinimalVisual();

  document.getElementById("s4Kicker").textContent = SPEC.findings.kicker || "";
  document.getElementById("s4Headline").innerHTML = renderAccent(SPEC.findings.headline);
  document.getElementById("s4Grid").innerHTML = (SPEC.findings.items || []).slice(0, 3).map((it, i) => `
    <div class="finding-col ${it.featured ? 'featured' : ''}" id="findCol_${i}">
      <div class="finding-mark tnum ${String(it.mark || '').length > 7 ? 'compact' : ''}" id="findMark_${i}">${escHtml(it.mark)}</div>
      <div class="finding-kicker">${escHtml(it.label)}</div>
      <div class="finding-title">${escHtml(it.title)}</div>
      <div class="finding-body">${escHtml(it.body)}</div>
    </div>
  `).join("");

  document.getElementById("s5Thesis").innerHTML = renderAccent(SPEC.outro.thesis);
  document.getElementById("s5Sub").textContent = SPEC.outro.subtitle || "";
  document.getElementById("s5Doi").textContent = `Read the paper: ${SPEC.meta.doi_display}`;
  document.getElementById("s5CoverTitle").textContent = SPEC.meta.short_title || "";
  document.getElementById("s5CoverAuthors").textContent = SPEC.meta.authors || "";
  document.getElementById("s5CoverDoi").textContent = SPEC.meta.doi_bare || "";
  document.getElementById("footLeft").textContent = SPEC.meta.source_note || "";
  document.getElementById("footRight").textContent = SPEC.meta.doi_bare || "";

  const navMap = {
    empirical: ["1 Cover", "2 Design", "3 Evidence", "4 Findings", "5 End"],
    theory: ["1 Cover", "2 Model", "3 Mechanism", "4 Results", "5 End"],
    quantitative: ["1 Cover", "2 Method", "3 Pattern", "4 Results", "5 End"],
  };
  const labels = [...(navMap[SPEC.meta.paper_type] || navMap.quantitative)];
  if ((SPEC.visual || {}).mode === "author_exhibit" && SPEC.meta.paper_type !== "empirical") {
    labels[2] = "3 Exhibit";
  }
  document.querySelectorAll("#playerBar [data-jump]").forEach((btn, idx) => {
    if (labels[idx]) btn.textContent = labels[idx];
  });
}

function buildMinimalVisual() {
  const vis = SPEC.visual || {};
  if (vis.mode === "mechanism_diagram") {
    const nodes = (vis.nodes || []).slice(0, 3);
    const arrowSvg = (idx) => `
      <div class="mech-arrow-wrap" id="mArr_${idx}" style="opacity:0">
        <svg viewBox="0 0 80 32" width="76" height="30">
          <line x1="2" y1="16" x2="62" y2="16" stroke="#9E9018" stroke-width="3"/>
          <polygon points="58,7 76,16 58,25" fill="#9E9018"/>
        </svg>
      </div>`;
    let chainHtml = "";
    nodes.forEach((nd, i) => {
      chainHtml += `
        <div class="mech-node ${nd.core ? "is-core" : ""}" id="mNode_${i}" style="opacity:0">
          <div class="mech-tag">${escHtml(nd.tag || `0${i + 1}`)}</div>
          <div class="mech-title">${escHtml(nd.title)}</div>
          <div class="mech-body">${escHtml(nd.body)}</div>
        </div>`;
      if (i < nodes.length - 1) chainHtml += arrowSvg(i);
    });
    const footHtml = vis.implication
      ? `<div class="mech-foot" id="mFoot" style="opacity:0">
           <span class="mech-foot-tag">${escHtml(vis.implication_label || "Equilibrium")}</span>
           <span class="mech-foot-text">${escHtml(vis.implication)}</span>
         </div>`
      : "";
    document.getElementById("s3Canvas").innerHTML = `<div class="mech-wrap"><div class="mech-chain">${chainHtml}</div>${footHtml}</div>`;
    return;
  }

  if (vis.mode === "author_exhibit" || vis.image_data_uri) {
    const hl = vis.highlight_box;
    const hlHtml = hl
      ? `<div id="exHlBox" class="exhibit-hl-box" style="left:${Number(hl.x)}%;top:${Number(hl.y)}%;width:${Number(hl.w)}%;height:${Number(hl.h)}%;"></div>`
      : "";
    const mediaHtml = vis.image_data_uri
      ? `<div class="exhibit-zoom" id="exZoom"><img id="spotlightImg" src="${vis.image_data_uri}" />${hlHtml}</div>`
      : `<div class="exhibit-placeholder">Exhibit PNG not embedded yet (${escHtml(vis.image_path || "drop PNG in previewer")})</div>`;
    document.getElementById("s3Canvas").innerHTML = `
      <div class="exhibit-grid">
        <div class="exhibit-frame" id="exFrame">
          <div class="exhibit-bar">
            <span>${escHtml(vis.exhibit_label || "Central Exhibit")}</span>
            <span class="exhibit-cap">${escHtml(vis.caption || "")}</span>
          </div>
          <div class="exhibit-img-wrap">${mediaHtml}</div>
        </div>
        <div class="exhibit-side" id="exSide">
          <div class="exhibit-side-kicker">${escHtml(vis.takeaway_kicker || "What to Look For")}</div>
          <div class="exhibit-side-title">${escHtml(vis.takeaway_title || "")}</div>
          <div class="exhibit-side-body">${escHtml(vis.takeaway_body || "")}</div>
        </div>
      </div>`;
    return;
  }

  const svg = document.getElementById("visSvg");
  const rows = vis.rows || [];
  const leftPad = 310, rightPad = 500, plotW = 1696 - leftPad - rightPad, topPad = 76, rowH = 112;
  const xPos = (v) => leftPad + ((v - vis.x_min) / (vis.x_max - vis.x_min)) * plotW;
  const startLbl = escHtml(vis.start_label || "Start");
  const endLbl = escHtml(vis.end_label || "End");
  const tickSuffix = escHtml(vis.tick_suffix ?? "%");

  function styleFor(emp) {
    if (emp === "olive") return { stroke: "#9E9018", text: "#6E6410", label: "#181711", bg: "#FAF8EE", pillBg: "#F3EFE0", pillBorder: "#9E9018", w: 9, r: 12 };
    if (emp === "ink")   return { stroke: "#181711", text: "#181711", label: "#181711", bg: "#F7F6F2", pillBg: "#F0EFEA", pillBorder: "#181711", w: 7, r: 10 };
    return                      { stroke: "#9D9889", text: "#6E6A5E", label: "#5A564B", bg: "transparent", pillBg: "#FAF9F5", pillBorder: "#D6D1BE", w: 5.5, r: 8.5 };
  }

  let html = `
    <g transform="translate(${leftPad}, 28)">
      <circle cx="8" cy="0" r="7.5" fill="#FFFFFF" stroke="#6E6B5E" stroke-width="2.4"/>
      <text x="26" y="6" fill="#5A564B" font-size="19" font-weight="600">${startLbl}</text>
      <circle cx="150" cy="0" r="8.5" fill="#9E9018"/>
      <text x="170" y="6" fill="#181711" font-size="19" font-weight="700">${endLbl}</text>
      <text x="${plotW}" y="6" text-anchor="end" fill="#7D796B" font-size="17" font-style="italic">
        &larr; ${escHtml(vis.left_axis_label || "")} &nbsp;&nbsp;&middot;&nbsp;&nbsp; ${escHtml(vis.right_axis_label || "")} &rarr;
      </text>
    </g>
    <line x1="${leftPad}" y1="${topPad}" x2="${leftPad + plotW}" y2="${topPad}" stroke="#E5E1D0" stroke-width="1.4"/>
  `;
  const bottomY = topPad + rows.length * rowH;
  for (const tk of (vis.ticks || [])) {
    const gx = xPos(tk);
    html += `<line x1="${gx}" y1="${topPad}" x2="${gx}" y2="${bottomY}" stroke="#EFECE0" stroke-width="1.2"/>
      <text x="${gx}" y="${bottomY + 30}" text-anchor="middle" fill="#827E70" font-size="16" font-family="ui-monospace, Menlo, monospace">${escHtml(tk)}${tickSuffix}</text>`;
  }
  rows.forEach((r, i) => {
    const cy = topPad + 56 + i * rowH;
    const xStart = xPos(r.start ?? r.v1996);
    const st = styleFor(r.emphasis);
    const statX = leftPad + plotW + 30, noteX = statX + 128;
    html += `
      <g id="vRow_${i}" opacity="0">
        ${st.bg !== "transparent" ? `<rect x="0" y="${cy - 40}" width="1696" height="80" fill="${st.bg}"/>` : ""}
        <text x="18" y="${cy + 8}" fill="${st.label}" font-family="Georgia, serif" font-size="26" font-weight="${r.emphasis === 'muted' ? 500 : 700}">${escHtml(r.label)}</text>
        <line id="vBar_${i}" x1="${xStart}" y1="${cy}" x2="${xStart}" y2="${cy}" stroke="${st.stroke}" stroke-width="${st.w}" stroke-linecap="round"/>
        <circle cx="${xStart}" cy="${cy}" r="8" fill="#FFFFFF" stroke="#767264" stroke-width="2.6"/>
        <circle id="vDot_${i}" cx="${xStart}" cy="${cy}" r="${st.r}" fill="${st.stroke}" opacity="0"/>
        <g id="vNote_${i}" opacity="0">
          ${r.stat ? `
            <rect x="${statX}" y="${cy - 20}" width="110" height="40" rx="3" fill="${st.pillBg}" stroke="${st.pillBorder}" stroke-width="${r.emphasis === 'muted' ? 1.1 : 1.7}"/>
            <text x="${statX + 55}" y="${cy + 7}" text-anchor="middle" fill="${st.text}" font-size="19" font-weight="700" font-family="ui-monospace, Menlo, monospace">${escHtml(r.stat)}</text>
            <text x="${noteX}" y="${cy + 7}" fill="${st.text}" font-size="20.5" font-weight="${r.emphasis === 'muted' ? 500 : 600}">${escHtml(r.note)}</text>
          ` : `<text x="${statX}" y="${cy + 7}" fill="${st.text}" font-size="22" font-weight="${r.emphasis === 'muted' ? 500 : 700}">${escHtml(r.note)}</text>`}
        </g>
      </g>`;
  });
  html += `<line x1="${leftPad}" y1="${bottomY}" x2="${leftPad + plotW}" y2="${bottomY}" stroke="#D6D1BE" stroke-width="1.4"/>`;
  svg.innerHTML = html;
}

function setReelTime(t) {
  t = clamp(t, 0, DURATION);
  const midAlpha = sceneAlpha(t, T.s2[0], T.s4[1], 0.45, 0.45);
  document.getElementById("leftSpine").style.opacity = midAlpha;
  document.getElementById("topChrome").style.opacity = midAlpha;
  document.getElementById("footnote").style.opacity = midAlpha;
  document.getElementById("progFill").style.width = `${(t / DURATION) * 100}%`;

  const s1a = sceneAlpha(t, T.s1[0], T.s1[1], 0.01, 0.45);
  document.getElementById("scene1").style.opacity = s1a;
  if (s1a > 0) {
    document.getElementById("s1Cover").style.transform = `translateX(${(1 - easeOutCubic(prog(t, 0, 0.7))) * -36}px)`;
    const glide = (id, d, dur = 0.7) => {
      const e = easeOutCubic(prog(t, d, dur));
      const el = document.getElementById(id);
      if (el) { el.style.opacity = e; el.style.transform = `translateY(${(1 - e) * 18}px)`; }
    };
    glide("s1Kicker", 0.2, 0.5);
    glide("s1Title", 0.35, 0.7);
    glide("s1Byline", 0.75, 0.65);
    const dP = easeOutCubic(prog(t, 1.1, 0.5));
    const divEl = document.getElementById("s1Divider");
    divEl.style.transform = `scaleX(${dP})`; divEl.style.transformOrigin = "left";
    glide("s1Question", 1.35, 0.7);
    glide("s1MetaStrip", 1.75, 0.6);
  }

  const s2a = sceneAlpha(t, T.s2[0], T.s2[1], 0.5, 0.45);
  document.getElementById("scene2").style.opacity = s2a;
  if (s2a > 0) {
    const lt = t - T.s2[0];
    (SPEC.idea.steps || []).slice(0, 3).forEach((_, i) => {
      const enter = easeOutCubic(prog(lt, 0.35 + i * 1.45, 0.75));
      const col = document.getElementById(`ideaCol_${i}`);
      if (col) { col.style.opacity = enter; col.style.transform = `translateY(${(1 - enter) * 18}px)`; }
      const bar = document.getElementById(`ideaBar_${i}`);
      if (bar) bar.style.width = `${easeOutCubic(prog(lt, 0.55 + i * 1.45, 0.9)) * 100}%`;
    });
  }

  const s3a = sceneAlpha(t, T.s3[0], T.s3[1], 0.5, 0.45);
  document.getElementById("scene3").style.opacity = s3a;
  if (s3a > 0) {
    const lt = t - T.s3[0], vis = SPEC.visual || {};
    if (vis.mode === "mechanism_diagram") {
      (vis.nodes || []).slice(0, 3).forEach((_, i) => {
        const nE = easeOutCubic(prog(lt, 0.25 + i * 1.25, 0.7));
        const nd = document.getElementById(`mNode_${i}`);
        if (nd) { nd.style.opacity = nE; nd.style.transform = `translateY(${(1 - nE) * 16}px)`; }
        if (i < 2) {
          const aE = easeOutCubic(prog(lt, 0.95 + i * 1.25, 0.55));
          const ar = document.getElementById(`mArr_${i}`);
          if (ar) { ar.style.opacity = aE; ar.style.transform = `translateX(${(1 - aE) * -14}px)`; }
        }
      });
      const foot = document.getElementById("mFoot");
      if (foot) { const fE = easeOutCubic(prog(lt, 3.6, 0.75)); foot.style.opacity = fE; foot.style.transform = `translateY(${(1 - fE) * 14}px)`; }
    } else if (vis.mode === "author_exhibit" || vis.image_data_uri) {
      const fE = easeOutCubic(prog(lt, 0.15, 0.75));
      const frame = document.getElementById("exFrame");
      if (frame) { frame.style.opacity = fE; frame.style.transform = `translateY(${(1 - fE) * 14}px)`; }
      const zoom = document.getElementById("exZoom");
      if (zoom) zoom.style.transform = `scale(${(1.0 + 0.03 * easeInOutCubic(prog(lt, 0.8, 5.5))).toFixed(4)})`;
      const hl = document.getElementById("exHlBox");
      if (hl) hl.style.opacity = easeOutCubic(prog(lt, 1.9, 0.65)).toFixed(3);
      const sE = easeOutCubic(prog(lt, 1.35, 0.8));
      const side = document.getElementById("exSide");
      if (side) { side.style.opacity = sE; side.style.transform = `translateY(${(1 - sE) * 16}px)`; }
    } else {
      const leftPad = 310, rightPad = 500, plotW = 1696 - leftPad - rightPad;
      const xPos = (v) => leftPad + ((v - vis.x_min) / (vis.x_max - vis.x_min)) * plotW;
      (vis.rows || []).forEach((r, i) => {
        const enter = easeOutCubic(prog(lt, 0.25 + i * 0.4, 0.55));
        document.getElementById(`vRow_${i}`).setAttribute("opacity", enter.toFixed(3));
        const move = easeInOutCubic(prog(lt, 1.2 + i * 0.45, 1.25));
        const x0 = xPos(r.start ?? r.v1996), x1 = xPos(r.end ?? r.v2018), xCur = x0 + (x1 - x0) * move;
        document.getElementById(`vBar_${i}`).setAttribute("x2", xCur.toFixed(2));
        const dot = document.getElementById(`vDot_${i}`);
        dot.setAttribute("cx", xCur.toFixed(2)); dot.setAttribute("opacity", move > 0.04 ? "1" : "0");
        document.getElementById(`vNote_${i}`).setAttribute("opacity", easeOutCubic(prog(lt, 2.2 + i * 0.45, 0.55)).toFixed(3));
      });
    }
  }

  const s4a = sceneAlpha(t, T.s4[0], T.s4[1], 0.5, 0.45);
  document.getElementById("scene4").style.opacity = s4a;
  if (s4a > 0) {
    const lt = t - T.s4[0];
    (SPEC.findings.items || []).slice(0, 3).forEach((it, i) => {
      const enter = easeOutCubic(prog(lt, 0.3 + i * 1.15, 0.75));
      const el = document.getElementById(`findCol_${i}`);
      if (el) { el.style.opacity = enter; el.style.transform = `translateY(${(1 - enter) * 20}px)`; }
    });
  }

  const s5a = sceneAlpha(t, T.s5[0], T.s5[1], 0.55, 0.0);
  document.getElementById("scene5").style.opacity = s5a;
  if (s5a > 0) {
    const lt = t - T.s5[0];
    const lE = easeOutCubic(prog(lt, 0.15, 0.75));
    const left = document.getElementById("s5Left");
    left.style.opacity = lE; left.style.transform = `translateY(${(1 - lE) * 16}px)`;
    document.getElementById("s5Cover").style.transform = `translateX(${(1 - easeOutCubic(prog(lt, 0.3, 0.8))) * 36}px)`;
  }
}

window.__setReelTime = setReelTime;

function fitStage() {
  if (IS_CAPTURE) return;
  const wrap = document.getElementById("stageWrap");
  wrap.style.transform = `scale(${Math.min((window.innerWidth - 18) / 1920, (window.innerHeight - 86) / 1080)})`;
}

initDOM();
setReelTime(0);

if (!IS_CAPTURE) {
  fitStage();
  window.addEventListener("resize", fitStage);
  let playing = true, curT = 0, lastTs = performance.now();
  const scrub = document.getElementById("scrub"), playBtn = document.getElementById("playBtn"), readout = document.getElementById("timeReadout");
  scrub.max = String(DURATION);
  function tick(now) {
    const dt = (now - lastTs) / 1000; lastTs = now;
    if (playing) { curT = (curT + dt) % DURATION; scrub.value = String(curT); }
    setReelTime(curT);
    readout.textContent = `${curT.toFixed(1).padStart(4, "0")}s / ${DURATION.toFixed(1)}s`;
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
  playBtn.addEventListener("click", () => { playing = !playing; playBtn.textContent = playing ? "Pause" : "Play"; });
  scrub.addEventListener("input", () => { playing = false; playBtn.textContent = "Play"; curT = parseFloat(scrub.value); setReelTime(curT); });
  document.querySelectorAll("[data-jump]").forEach((btn) => btn.addEventListener("click", () => { curT = parseFloat(btn.getAttribute("data-jump")); scrub.value = String(curT); setReelTime(curT); }));
}
</script>
</body>
</html>
"""


def build_contact_sheet(snapshots_dir: Path, out_png: Path) -> Path | None:
    frames = sorted(snapshots_dir.glob("frame_*.png"))
    if not frames:
        return None
    try:
        from PIL import Image
    except ImportError:
        return None
    cols = 2
    rows = (len(frames) + cols - 1) // cols
    tw, th, pad = 960, 540, 18
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * th + (rows + 1) * pad), (235, 232, 222))
    for idx, fp in enumerate(frames):
        im = Image.open(fp).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        r, c = divmod(idx, cols)
        sheet.paste(im, (pad + c * (tw + pad), pad + r * (th + pad)))
    sheet.save(out_png, format="PNG", optimize=True)
    return out_png


def check_live_doi(doi_bare: str, offline: bool = False) -> dict[str, Any]:
    if not doi_bare:
        return {"ok": False, "status": "MISSING_DOI", "target": ""}
    if offline:
        return {"ok": True, "status": "SKIPPED_OFFLINE", "target": f"https://doi.org/{doi_bare}"}

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    req = urllib.request.Request(
        f"https://doi.org/{doi_bare}", method="HEAD", headers={"User-Agent": "Mozilla/5.0 (JIE-Verify/1.0)"}
    )
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        resp = opener.open(req, timeout=10)
        return {"ok": resp.status in (200, 301, 302), "status": str(resp.status), "target": resp.url}
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location", "")
        if e.code in (301, 302, 303, 307, 308) and loc:
            return {"ok": True, "status": f"LIVE ({e.code})", "target": loc}
        return {"ok": False, "status": f"HTTP_{e.code}", "target": loc}
    except Exception as e:
        return {"ok": False, "status": f"ERROR ({e})", "target": ""}


def extract_visible_segments(spec: dict[str, Any]) -> list[tuple[str, str]]:
    segs: list[tuple[str, str]] = []
    cov = spec.get("cover") or {}
    for k in ("kicker", "title", "question", "meta_strip"):
        if cov.get(k):
            segs.append((f"Scene 1 ({k})", strip_accent_markers(cov[k])))

    idea = spec.get("idea") or {}
    for k in ("kicker", "headline"):
        if idea.get(k):
            segs.append((f"Scene 2 ({k})", strip_accent_markers(idea[k])))
    for i, st in enumerate(idea.get("steps") or [], 1):
        segs.append((f"Scene 2 (step {i})", f"{strip_accent_markers(st.get('title', ''))} — {strip_accent_markers(st.get('body', ''))}".strip(" —")))

    vis = spec.get("visual") or {}
    for k in (
        "kicker", "headline", "left_axis_label", "right_axis_label",
        "exhibit_label", "caption", "takeaway_kicker", "takeaway_title",
        "takeaway_body", "implication_label", "implication",
    ):
        if vis.get(k):
            segs.append((f"Scene 3 ({k})", strip_accent_markers(vis[k])))
    for i, nd in enumerate(vis.get("nodes") or [], 1):
        parts = [strip_accent_markers(nd.get("tag", "")), strip_accent_markers(nd.get("title", "")), strip_accent_markers(nd.get("body", ""))]
        segs.append((f"Scene 3 (node {i})", " — ".join(p for p in parts if p)))
    for r in vis.get("rows") or []:
        parts = [strip_accent_markers(r.get("label", "")), strip_accent_markers(r.get("stat", "")), strip_accent_markers(r.get("note", ""))]
        segs.append(("Scene 3 (row)", " ".join(p for p in parts if p)))

    fnd = spec.get("findings") or {}
    for k in ("kicker", "headline"):
        if fnd.get(k):
            segs.append((f"Scene 4 ({k})", strip_accent_markers(fnd[k])))
    for i, it in enumerate(fnd.get("items") or [], 1):
        if it.get("mark"):
            segs.append((f"Scene 4 (item {i} mark)", strip_accent_markers(it.get("mark", ""))))
        segs.append((
            f"Scene 4 (item {i})",
            " ".join(x for x in [strip_accent_markers(it.get("label", "")), strip_accent_markers(it.get("title", "")), strip_accent_markers(it.get("body", ""))] if x),
        ))

    outro = spec.get("outro") or {}
    for k in ("thesis", "subtitle"):
        if outro.get(k):
            segs.append((f"Scene 5 ({k})", strip_accent_markers(outro[k])))
    return segs


def collect_raw_strings(obj: Any, path: str = "") -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "verification":
                continue
            out.extend(collect_raw_strings(v, f"{path}.{k}" if path else k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.extend(collect_raw_strings(v, f"{path}[{i}]"))
    elif isinstance(obj, str):
        out.append((path, obj))
    return out


def classify_numbers(segments: list[tuple[str, str]]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    headline: list[dict[str, str]] = []
    context: list[dict[str, str]] = []
    token_re = re.compile(
        r"(?:[~≈$€£+\-−]?\d+(?:[.,]\d+)?(?:\s*(?:%|pp\b|ppt\b|bn\b|m\b|k\b|×|x\b))?)"
        r"|(?:19\d\d\s*[–\-]\s*(?:19|20)?\d\d)"
        r"|(?:20\d\d\s*[–\-]\s*(?:20)?\d\d)",
        re.IGNORECASE,
    )
    age_ctx_re = re.compile(r"\b(?:under|over|age|ages|below|above)\s+$", re.IGNORECASE)
    label_ctx_re = re.compile(r"\b(?:figure|fig\.|table|panel|step|part|proposition|prop\.|theorem|thm\.|corollary|cor\.|lemma|result)\s+$", re.IGNORECASE)
    year_range_re = re.compile(r"^(?:19|20)\d\d(?:\s*[–\-]\s*(?:(?:19|20)?\d\d))?$")

    for loc, text in segments:
        for m in token_re.finditer(text):
            tok = m.group(0).strip()
            prefix = text[max(0, m.start() - 18):m.start()]
            if year_range_re.match(tok):
                context.append({"location": loc, "token": tok, "reason": "year/period"})
            elif age_ctx_re.search(prefix):
                context.append({"location": loc, "token": tok, "reason": "demographic_cutoff"})
            elif label_ctx_re.search(prefix):
                context.append({"location": loc, "token": tok, "reason": "exhibit_label"})
            elif re.match(r"^0[1-9]$", tok) and loc.startswith("Scene 3 (node"):
                context.append({"location": loc, "token": tok, "reason": "node_index"})
            else:
                headline.append({"location": loc, "token": tok})
    return headline, context


def verify_spec(spec_path: Path, offline: bool = False, strict: bool = False, from_bundle: bool = False) -> dict[str, Any]:
    spec_path = spec_path.resolve()
    spec_dir = spec_path.parent
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    meta = spec.get("meta") or {}
    ver = spec.get("verification") or {}
    errors: list[str] = []
    warnings: list[str] = []

    # 0. Locked formatting, schema bounds & zero-HTML security checks
    bad_top = sorted(FORBIDDEN_TOP_KEYS.intersection(spec.keys()))
    if bad_top:
        errors.append(
            f"Presentation override keys not allowed in spec.json ({', '.join(bad_top)}): JIE layout, colors, and {LOCKED_DURATION_S}s timing are locked"
        )
    bad_meta = sorted(FORBIDDEN_META_KEYS.intersection(meta.keys()))
    if bad_meta:
        errors.append(
            f"Presentation override keys not allowed in meta ({', '.join(bad_meta)}): JIE duration ({LOCKED_DURATION_S}s) and 1920x1080 @ 30fps are locked"
        )
    for legacy_key in ("title_html", "headline_html", "thesis_html"):
        if legacy_key in (spec.get("cover") or {}) or legacy_key in (spec.get("idea") or {}) or legacy_key in (spec.get("visual") or {}) or legacy_key in (spec.get("findings") or {}) or legacy_key in (spec.get("outro") or {}):
            errors.append(f"Use plain-text keys (`title`, `headline`, `thesis`) with ==phrase== emphasis instead of `{legacy_key}`")

    for field_path, val in collect_raw_strings(spec):
        if RAW_HTML_TAG_RE.search(val):
            errors.append(f"Raw HTML tags are not permitted in `{field_path}`; use ==phrase== for JIE olive-gold emphasis")

    # Enforce key schema patterns and maxLength guards against canvas overflow
    slug_val = str(meta.get("slug") or "")
    if not re.match(r"^[a-z0-9][a-z0-9-]{1,60}$", slug_val):
        errors.append(f"meta.slug must be lowercase kebab-case (2-61 chars), got {slug_val!r}")
    doi_val = str(meta.get("doi_bare") or "")
    if not re.match(r"^10\.[0-9]{4,9}/[-._;()/:A-Za-z0-9]+$", doi_val):
        errors.append(f"meta.doi_bare must be a valid bare DOI (e.g. 10.1016/j.jinteco.2026.XXXXXX), got {doi_val!r}")
    length_checks = [
        ("cover.title", (spec.get("cover") or {}).get("title", ""), 120),
        ("cover.question", (spec.get("cover") or {}).get("question", ""), 130),
        ("idea.headline", (spec.get("idea") or {}).get("headline", ""), 95),
        ("visual.headline", (spec.get("visual") or {}).get("headline", ""), 95),
        ("findings.headline", (spec.get("findings") or {}).get("headline", ""), 95),
        ("outro.thesis", (spec.get("outro") or {}).get("thesis", ""), 120),
    ]
    for fname, fval, fmax in length_checks:
        if len(strip_accent_markers(str(fval))) > fmax:
            errors.append(f"{fname} exceeds max length ({len(strip_accent_markers(str(fval)))} > {fmax} chars)")

    # 1. Paper-type flow validation
    paper_type = (meta.get("paper_type") or "").strip().lower()
    if paper_type not in PAPER_TYPE_FLOWS:
        errors.append(f"meta.paper_type must be one of {', '.join(PAPER_TYPE_FLOWS.keys())}, got {paper_type!r}")
        flow_cfg = PAPER_TYPE_FLOWS["quantitative"]
    else:
        flow_cfg = PAPER_TYPE_FLOWS[paper_type]

    vis = spec.get("visual") or {}
    vis_mode = (vis.get("mode") or "qualitative_shift").strip()
    if vis_mode not in ("author_exhibit", "mechanism_diagram", "qualitative_shift"):
        errors.append(f"Invalid visual.mode {vis_mode!r}: must be author_exhibit, mechanism_diagram, or qualitative_shift")
    elif vis_mode not in flow_cfg["preferred_visual_modes"]:
        warnings.append(f"Paper type '{paper_type}' prefers visual.mode in {list(flow_cfg['preferred_visual_modes'])}, got '{vis_mode}'")

    # Structural item counts (locked 3 steps, 3 findings)
    if len((spec.get("idea") or {}).get("steps") or []) != 3:
        errors.append("Scene 2 (`idea.steps`) must contain exactly 3 items")
    if len((spec.get("findings") or {}).get("items") or []) != 3:
        errors.append("Scene 4 (`findings.items`) must contain exactly 3 items")
    if vis_mode == "mechanism_diagram" and len(vis.get("nodes") or []) != 3:
        errors.append("Scene 3 (`visual.nodes`) must contain exactly 3 nodes for mechanism_diagram mode")

    # 2. Live DOI check
    doi_res = check_live_doi(meta.get("doi_bare", ""), offline=offline)
    if not doi_res["ok"]:
        errors.append(f"DOI is not live online ({meta.get('doi_bare')}): {doi_res['status']}")

    # 3. Word budget, headline number budget, jargon check
    segments = extract_visible_segments(spec)
    word_count = lambda s: sum(1 for tok in s.split() if re.search(r"[A-Za-z0-9]", tok))
    per_scene_words = {
        f"scene{i}": sum(word_count(t) for loc, t in segments if loc.startswith(f"Scene {i}"))
        for i in range(1, 6)
    }
    scene_breakdown_str = " · ".join(f"S{i}:{per_scene_words[f'scene{i}']}" for i in range(1, 6))
    segment_word_counts = [{"location": loc, "visible_words": word_count(t)} for loc, t in segments]
    total_words = sum(word_count(t) for _, t in segments)
    if total_words > MAX_TOTAL_WORDS:
        errors.append(
            f"Word budget exceeded: {total_words} visible words > locked max {MAX_TOTAL_WORDS} ({scene_breakdown_str})"
        )

    s1_words = per_scene_words["scene1"]
    if s1_words > 28:
        warnings.append(f"Scene 1 cover has {s1_words} words (target <= 28)")
    for loc, t in segments:
        if loc.startswith("Scene 2 (step") and word_count(t) > 22:
            warnings.append(f"{loc} has {word_count(t)} words (target <= 22)")
        if loc.startswith("Scene 4 (item") and word_count(t) > 28:
            warnings.append(f"{loc} has {word_count(t)} words (target <= 28)")

    headline_nums, context_nums = classify_numbers(segments)
    unique_headline = []
    for h in headline_nums:
        if h["token"] not in unique_headline:
            unique_headline.append(h["token"])
    if len(unique_headline) > MAX_HEADLINE_NUMBERS:
        errors.append(f"Headline number budget exceeded: {len(unique_headline)} ({', '.join(unique_headline)}) > locked max {MAX_HEADLINE_NUMBERS}")

    allow_jargon = {j.lower() for j in (ver.get("allow_jargon") or [])}
    jargon_hits: list[str] = []
    for loc, t in segments:
        for pat in JARGON_PATTERNS:
            for m in re.finditer(pat, t):
                hit = m.group(0)
                if hit.lower() not in allow_jargon:
                    jargon_hits.append(f"{hit} in {loc}")
    if jargon_hits:
        (errors if strict else warnings).append(f"Unexplained technical jargon detected: {', '.join(jargon_hits)}")

    # 4. Source loading & draft-only vocabulary check (skipped only when re-rendering an unzipped author bundle via --from-bundle)
    sources_cfg = ver.get("sources") or {}
    loaded_sources: dict[str, tuple[dict[str, Any], str]] = {}
    draft_body_vocab: set[str] = set()
    published_abstract_vocab: set[str] = set()
    if not from_bundle:
        for sid, sinfo in sources_cfg.items():
            p = Path(sinfo["path"])
            if not p.is_absolute():
                p = (spec_dir / p).resolve()
            if not p.exists():
                errors.append(f"Declared verification source '{sid}' not found on disk: {p}")
                continue
            raw_txt = read_source_text(p)
            loaded_sources[sid] = (sinfo, normalize_for_match(raw_txt))
            body_toks = set(extract_vocab_tokens(clean_draft_body(raw_txt)))
            draft_body_vocab |= body_toks
            if sinfo.get("authority") == "published_jie_abstract":
                published_abstract_vocab |= body_toks
    else:
        warnings.append("Running in --from-bundle mode: format, word, number, HTML, DOI, and exhibit checks enforced; draft PDF text checks rely on bundled verification_report.md")

    strict_vocab = bool(ver.get("strict_draft_vocabulary", DEFAULT_STRICT_DRAFT_VOCABULARY))
    vocab_violations: list[dict[str, str]] = []
    vocab_segment_audit: list[dict[str, Any]] = []
    total_content_words = 0
    in_draft_content_words = 0
    in_abstract_content_words = 0

    if not from_bundle:
        for loc, text in segments:
            check_text = re.sub(r"\bJournal of International Economics\b", "", text, flags=re.IGNORECASE) if loc == "Scene 5 (subtitle)" else text
            toks = extract_vocab_tokens(check_text)
            seg_out: list[str] = []
            seg_content_count = 0
            for tok in toks:
                if tok in GRAMMAR_AND_UNIT_ALLOWLIST:
                    continue
                if loc in CHROME_LOCATIONS and tok in CHROME_FIELD_ALLOWLIST:
                    continue
                if loc.endswith("mark)") and tok in STRUCTURAL_MARK_ALLOWLIST:
                    continue
                seg_content_count += 1
                total_content_words += 1
                if tok in draft_body_vocab:
                    in_draft_content_words += 1
                    if tok in published_abstract_vocab:
                        in_abstract_content_words += 1
                else:
                    if tok not in seg_out:
                        seg_out.append(tok)
                    vocab_violations.append({"location": loc, "word": tok, "segment": text})
            vocab_segment_audit.append({"location": loc, "text": text, "content_words": seg_content_count, "out_of_draft": seg_out})

        if vocab_violations and draft_body_vocab:
            uniq_bad = list(dict.fromkeys(f"'{v['word']}' ({v['location']})" for v in vocab_violations))
            msg = f"Draft-only vocabulary violation ({len(vocab_violations)} token(s) not in draft body): {', '.join(uniq_bad)}"
            (errors if strict_vocab else warnings).append(msg)

    draft_vocab_pct = None if from_bundle else (round(100.0 * in_draft_content_words / total_content_words, 1) if total_content_words else 100.0)
    abstract_vocab_pct = None if from_bundle else (round(100.0 * in_abstract_content_words / total_content_words, 1) if total_content_words else 100.0)

    # 5. Verbatim claims grounding
    claims = ver.get("claims") or []
    if not claims:
        errors.append("Missing `verification.claims` — anchor claims and headline numbers to the paper draft")
    covered_numbers: set[str] = set()
    claim_results: list[dict[str, Any]] = []
    has_wp_dep = False
    for c in claims:
        sid = c.get("source_id", "")
        s_tuple = loaded_sources.get(sid)
        authority = s_tuple[0].get("authority", "unknown") if s_tuple else ("bundled" if from_bundle else "MISSING_SOURCE")
        if authority == "working_paper":
            has_wp_dep = True
        for n in c.get("numbers_used") or []:
            covered_numbers.add(n.strip())
        quotes = c.get("verbatim_quotes") or []
        all_matched = bool(quotes) and (from_bundle or bool(s_tuple))
        if not from_bundle:
            for q in quotes:
                if not (s_tuple and normalize_for_match(q) in s_tuple[1]):
                    all_matched = False
                    errors.append(f"Verbatim anchor NOT FOUND in source '{sid}' for {c.get('scene')}: {q!r}")
        if not quotes:
            errors.append(f"Claim in {c.get('scene')} has no `verbatim_quotes`")
        claim_results.append({
            "scene": c.get("scene", ""),
            "rendered_claim": c.get("rendered_claim", ""),
            "numbers_used": c.get("numbers_used") or [],
            "source_id": sid,
            "authority": authority,
            "all_matched": all_matched,
            "drift_note": c.get("drift_note", ""),
        })

    ungrounded_nums = [n for n in unique_headline if n not in covered_numbers]
    if ungrounded_nums:
        errors.append(f"Headline number(s) missing from `verification.claims`: {', '.join(ungrounded_nums)}")
    if has_wp_dep:
        (errors if strict else warnings).append(
            "One or more claims reference a pre-acceptance working paper — confirm figures match the accepted JIE manuscript"
        )

    # 6. 4-pillar Abstract & Intro contribution coverage
    contrib_cfg = ver.get("contribution_coverage") or {}
    all_visible_tokens: set[str] = set()
    for _, seg_txt in segments:
        all_visible_tokens.update(extract_vocab_tokens(seg_txt))
    contrib_results: list[dict[str, Any]] = []
    highlighted_pillars = 0
    covered_pillars = 0

    if not contrib_cfg:
        errors.append("Missing `verification.contribution_coverage` (data, theory, empirics, quantitative)")
    else:
        for pillar in CONTRIBUTION_PILLARS:
            pinfo = contrib_cfg.get(pillar)
            if not isinstance(pinfo, dict) or "highlighted_in_paper" not in pinfo:
                errors.append(f"Contribution coverage missing entry for '{pillar}'")
                continue
            if not bool(pinfo.get("highlighted_in_paper")):
                contrib_results.append({
                    "pillar": pillar, "highlighted": False, "status": "N/A",
                    "covered_in_scene": "—", "summary": pinfo.get("reason", "Not highlighted in abstract/intro"),
                    "required_terms": [], "missing_terms": [],
                })
                continue
            highlighted_pillars += 1
            scene_ref = (pinfo.get("covered_in_scene") or "").strip()
            sid = (pinfo.get("source_id") or "").strip()
            quote = (pinfo.get("verbatim_quote") or "").strip()
            req_terms = [t.strip().lower() for t in (pinfo.get("required_terms") or []) if t.strip()]
            ok = True
            if not scene_ref:
                ok = False
                errors.append(f"Contribution pillar '{pillar}' missing `covered_in_scene`")
            if not from_bundle:
                s_tuple = loaded_sources.get(sid)
                if not (s_tuple and quote and normalize_for_match(quote) in s_tuple[1]):
                    ok = False
                    errors.append(f"Contribution pillar '{pillar}' verbatim_quote not found in '{sid}'")
            missing_terms = []
            if not req_terms:
                ok = False
                errors.append(f"Contribution pillar '{pillar}' missing `required_terms`")
            else:
                for term in req_terms:
                    ttoks = extract_vocab_tokens(term)
                    if not ttoks or not all(tt in all_visible_tokens for tt in ttoks):
                        missing_terms.append(term)
                if missing_terms:
                    ok = False
                    errors.append(f"Contribution pillar '{pillar}' missing key on-screen term(s): {', '.join(missing_terms)}")
            if ok:
                covered_pillars += 1
            contrib_results.append({
                "pillar": pillar, "highlighted": True, "status": "COVERED" if ok else "GAP",
                "covered_in_scene": scene_ref or "MISSING", "summary": pinfo.get("summary", ""),
                "required_terms": req_terms, "missing_terms": missing_terms,
            })

        if highlighted_pillars == 0:
            errors.append("`contribution_coverage` must mark at least one pillar `highlighted_in_paper: true`")
        for req_p in flow_cfg["required_highlighted_pillars"]:
            if not bool((contrib_cfg.get(req_p) or {}).get("highlighted_in_paper")):
                errors.append(f"Paper type '{paper_type}' requires contribution pillar '{req_p}' highlighted and covered")

    if not flow_cfg["allow_zero_numbers"] and len(unique_headline) == 0:
        warnings.append(f"Paper type '{paper_type}' has 0 headline numbers — report key empirical/quantitative results")

    # 7. Author exhibit asset check (if applicable)
    exhibit_check = None
    if vis_mode == "author_exhibit":
        img_p = Path(vis.get("image_path", ""))
        if not img_p.is_absolute():
            img_p = (spec_dir / img_p).resolve()
        if not img_p.exists():
            errors.append(f"Author exhibit image not found: {img_p}")
        else:
            exhibit_check = {"path": str(img_p)}
            try:
                from PIL import Image
                im = Image.open(img_p)
                w, h = im.size
                exhibit_check.update({"width": w, "height": h, "aspect": round(w / h, 2) if h else 0})
                if w < 600:
                    warnings.append(f"Author exhibit is low resolution ({w}x{h}px; recommend >= 900px wide)")
            except ImportError:
                pass

    status = "FAIL" if errors else ("PASS_WITH_WARNINGS" if warnings else "PASS")
    report = {
        "status": status,
        "verified_at": dt.datetime.now().isoformat(timespec="seconds"),
        "spec_path": str(spec_path),
        "paper_title": meta.get("short_title", ""),
        "paper_type": paper_type,
        "visual_mode": vis_mode,
        "locked_format": f"{LOCKED_WIDTH}x{LOCKED_HEIGHT} @ {LOCKED_FPS}fps, {LOCKED_DURATION_S}s",
        "authors": meta.get("authors", ""),
        "doi": meta.get("doi_bare", ""),
        "doi_check": doi_res,
        "number_budget": {"headline_numbers": unique_headline, "count": len(unique_headline), "max_allowed": MAX_HEADLINE_NUMBERS},
        "word_budget": {
            "total_words": total_words,
            "max_allowed": MAX_TOTAL_WORDS,
            "scene1_words": s1_words,
            "per_scene": per_scene_words,
            "by_segment": segment_word_counts,
        },
        "draft_vocabulary": {
            "strict_mode": strict_vocab,
            "skipped_from_bundle": from_bundle,
            "total_content_words": total_content_words,
            "in_draft_body_words": in_draft_content_words,
            "draft_body_coverage_pct": draft_vocab_pct,
            "published_abstract_coverage_pct": abstract_vocab_pct,
            "out_of_draft_count": len(vocab_violations),
            "violations": vocab_violations,
            "segment_audit": vocab_segment_audit,
        },
        "contribution_coverage": {"highlighted_count": highlighted_pillars, "covered_count": covered_pillars, "pillars": contrib_results},
        "jargon_hits": jargon_hits,
        "claims": claim_results,
        "exhibit_check": exhibit_check,
        "errors": errors,
        "warnings": warnings,
    }

    md_path = spec_dir / "verification_report.md"
    json_path = spec_dir / "verification_report.json"
    if not from_bundle:
        json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        md_path.write_text(render_verification_markdown(report), encoding="utf-8")
        report["report_md"] = str(md_path)
    else:
        report["report_md"] = f"{md_path} (preserved from bundle)" if md_path.exists() else "not written (--from-bundle)"
    return report


def render_verification_markdown(rep: dict[str, Any]) -> str:
    nb, wb, dv, cc = rep["number_budget"], rep["word_budget"], rep["draft_vocabulary"], rep["contribution_coverage"]
    nums_str = ", ".join(f"`{n}`" for n in nb["headline_numbers"]) or "_None_"
    ps = wb.get("per_scene") or {}
    ps_str = " · ".join(f"S{i}:{ps.get(f'scene{i}', 0)}" for i in range(1, 6))
    lines = [
        f"# JIE Highlight Verification Report — {rep['paper_title']}",
        "",
        f"- **Verdict:** **{rep['status']}** *(checked {rep['verified_at']})*",
        f"- **Paper Type & Visual Mode:** `{rep['paper_type']}` / `{rep['visual_mode']}` *(locked format: {rep['locked_format']})*",
        f"- **Live DOI (`{rep['doi']}`):** {'PASS' if rep['doi_check']['ok'] else 'FAIL'} (`{rep['doi_check']['status']}`)",
        f"- **Contribution Coverage:** **{cc['covered_count']} / {cc['highlighted_count']}** highlighted Abstract/Intro pillars covered on screen",
        f"- **Draft-Only Vocabulary:** **{dv['draft_body_coverage_pct']}%** ({dv['in_draft_body_words']}/{dv['total_content_words']} content words in draft body; **{dv['out_of_draft_count']}** out-of-draft)",
        f"- **Headline Numbers:** **{nb['count']} / {nb['max_allowed']}** ({nums_str})",
        f"- **Visible Words:** **{wb['total_words']} / {wb['max_allowed']}** ({ps_str})",
        "",
    ]
    if rep["errors"]:
        lines.append("## Blocking Errors")
        lines += [f"- [FAIL] {e}" for e in rep["errors"]] + [""]
    if rep["warnings"]:
        lines.append("## Warnings")
        lines += [f"- [WARN] {w}" for w in rep["warnings"]] + [""]
    lines += [
        "## Core Contribution Audit",
        "",
        "| Pillar | Highlighted | Status | Covered In | Terms Verified |",
        "|---|---|---|---|---|",
    ]
    for p in cc["pillars"]:
        t_str = ", ".join(f"`{t}`" for t in p["required_terms"]) or "—"
        lines.append(f"| **{p['pillar'].capitalize()}** | {'Yes' if p['highlighted'] else 'No'} | **{p['status']}** | {p['covered_in_scene']} | {t_str} |")
    lines += [
        "",
        "## Claim-to-Draft Audit",
        "",
        "| Scene | Claim | Numbers | Source | Match |",
        "|---|---|---|---|---|",
    ]
    for c in rep["claims"]:
        lines.append(f"| {c['scene']} | {c['rendered_claim']} | {', '.join(c['numbers_used']) or '—'} | `{c['source_id']}` | **{'EXACT_MATCH' if c['all_matched'] else 'MISMATCH'}** |")
    return "\n".join(lines) + "\n"


def build_starter_spec(slug: str, paper_type: str, visual_mode: str | None = None) -> dict[str, Any]:
    flow = PAPER_TYPE_FLOWS[paper_type]
    t1, t2, t3 = flow["step_titles"]
    mode = visual_mode or flow["preferred_visual_modes"][0]

    if mode == "mechanism_diagram":
        visual: dict[str, Any] = {
            "mode": "mechanism_diagram",
            "kicker": flow["scene3_kicker"],
            "headline": "Core mechanism ==in equilibrium==",
            "nodes": [
                {"tag": "01 · Policy", "title": "Shock or policy", "body": "Replace using exact words from draft.", "core": False},
                {"tag": "02 · Channel", "title": "Core channel", "body": "Replace using exact words from draft.", "core": True},
                {"tag": "03 · Outcome", "title": "Equilibrium effect", "body": "Replace using exact words from draft.", "core": False},
            ],
            "implication_label": "Equilibrium",
            "implication": "Concise equilibrium or policy implication in draft words.",
        }
    elif mode == "author_exhibit":
        visual = {
            "mode": "author_exhibit",
            "kicker": flow["scene3_kicker"],
            "headline": "Main pattern ==from central exhibit==",
            "exhibit_label": "Figure 1",
            "caption": "Short figure or table caption from paper.",
            "image_path": "figure1.png",
            "takeaway_kicker": "Main Pattern",
            "takeaway_title": "Headline pattern in draft words",
            "takeaway_body": "One concise sentence describing the exhibit in draft words.",
        }
    else:
        visual = {
            "mode": "qualitative_shift",
            "kicker": flow["scene3_kicker"],
            "headline": "Empirical pattern ==across groups==",
            "start_label": "2000",
            "end_label": "2020",
            "left_axis_label": "Lower",
            "right_axis_label": "Higher",
            "x_min": 0,
            "x_max": 100,
            "ticks": [20, 40, 60, 80],
            "tick_suffix": "%",
            "rows": [
                {"label": "Group A", "start": 70, "end": 50, "stat": "−20 pp", "note": "Draft-grounded note", "emphasis": "olive"},
                {"label": "Group B", "start": 60, "end": 55, "stat": "−5 pp", "note": "Draft-grounded note", "emphasis": "muted"},
            ],
        }

    if paper_type == "theory":
        items = [
            {"mark": "Prop. 1", "label": "Equilibrium", "title": "First main result", "body": "Draft-grounded statement.", "featured": False},
            {"mark": "Prop. 2", "label": "Mechanism", "title": "Central theorem", "body": "Draft-grounded central result.", "featured": True},
            {"mark": "Prop. 3", "label": "Policy", "title": "Welfare or policy result", "body": "Draft-grounded policy implication.", "featured": False},
        ]
        cov = {
            "data": {"highlighted_in_paper": False, "reason": "Pure theory paper."},
            "theory": {"highlighted_in_paper": True, "covered_in_scene": "Scenes 2, 3 & 4", "summary": "...", "source_id": "paper_draft", "verbatim_quote": "...", "required_terms": ["..."]},
            "empirics": {"highlighted_in_paper": False, "reason": "Pure theory paper."},
            "quantitative": {"highlighted_in_paper": False, "reason": "Pure theory paper."},
        }
    elif paper_type == "empirical":
        items = [
            {"mark": "+X.X%", "label": "Main Effect", "title": "Headline estimate", "body": "Draft-grounded causal estimate.", "featured": True},
            {"mark": "+X.X%", "label": "Heterogeneity", "title": "Channel or subsample", "body": "Draft-grounded mechanism evidence.", "featured": False},
            {"mark": "+X.X%", "label": "Margins", "title": "Persistence or robustness", "body": "Draft-grounded secondary finding.", "featured": False},
        ]
        cov = {
            "data": {"highlighted_in_paper": True, "covered_in_scene": "Scene 2 (step 1)", "summary": "...", "source_id": "paper_draft", "verbatim_quote": "...", "required_terms": ["..."]},
            "theory": {"highlighted_in_paper": False, "reason": "Reduced-form empirical paper."},
            "empirics": {"highlighted_in_paper": True, "covered_in_scene": "Scene 2 (step 2), Scene 3 & Scene 4", "summary": "...", "source_id": "paper_draft", "verbatim_quote": "...", "required_terms": ["..."]},
            "quantitative": {"highlighted_in_paper": False, "reason": "No structural counterfactuals."},
        }
    else:
        items = [
            {"mark": "−X pp", "label": "Channel 1", "title": "First quant result", "body": "Draft-grounded result.", "featured": False},
            {"mark": "~X%", "label": "Welfare", "title": "Central quant result", "body": "Draft-grounded headline welfare result.", "featured": True},
            {"mark": "+X%", "label": "Counterfactual", "title": "Policy counterfactual", "body": "Draft-grounded counterfactual impact.", "featured": False},
        ]
        cov = {
            "data": {"highlighted_in_paper": True, "covered_in_scene": "Scene 2 (step 1) & Scene 3", "summary": "...", "source_id": "paper_draft", "verbatim_quote": "...", "required_terms": ["..."]},
            "theory": {"highlighted_in_paper": True, "covered_in_scene": "Scene 2 (step 2)", "summary": "...", "source_id": "paper_draft", "verbatim_quote": "...", "required_terms": ["..."]},
            "empirics": {"highlighted_in_paper": True, "covered_in_scene": "Scene 2 (step 2)", "summary": "...", "source_id": "paper_draft", "verbatim_quote": "...", "required_terms": ["..."]},
            "quantitative": {"highlighted_in_paper": True, "covered_in_scene": "Scene 2 (step 3) & Scene 4", "summary": "...", "source_id": "paper_draft", "verbatim_quote": "...", "required_terms": ["..."]},
        }

    return {
        "meta": {
            "slug": slug,
            "paper_type": paper_type,
            "short_title": "Paper Short Title",
            "authors": "Author One · Author Two",
            "affiliations": "University A · University B",
            "doi_bare": "10.1016/j.jinteco.2026.XXXXXX",
            "source_note": "Authors, Journal of International Economics (2026).",
        },
        "cover": {
            "kicker": "New Research",
            "title": "Paper ==short title==",
            "question": "Verbatim motivating question from the paper.",
            "meta_strip": "Sample, setting, or model environment",
        },
        "idea": {
            "kicker": flow["scene2_kicker"],
            "headline": "Core contribution ==in draft words==",
            "steps": [
                {"num": "01", "title": t1, "body": "Replace using exact draft words."},
                {"num": "02", "title": t2, "body": "Replace using exact draft words."},
                {"num": "03", "title": t3, "body": "Replace using exact draft words."},
            ],
        },
        "visual": visual,
        "findings": {
            "kicker": flow["scene4_kicker"],
            "headline": "Main finding ==in draft words==",
            "items": items,
        },
        "outro": {
            "thesis": "Core takeaway ==verbatim from abstract.==",
            "subtitle": "Paper subtitle — Journal of International Economics.",
        },
        "verification": {
            "strict_draft_vocabulary": True,
            "sources": {
                "paper_draft": {
                    "path": "paper.pdf",
                    "authority": "accepted_manuscript",
                    "label": "Accepted JIE Manuscript",
                }
            },
            "contribution_coverage": cov,
            "claims": [],
        },
    }


def render_preview_html(spec_path: Path, out_html: Path) -> Path:
    spec_dir = spec_path.parent
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    payload = prepare_render_payload(spec, spec_dir)
    page_title = html_lib.escape(f"JIE Research Highlight — {payload['meta'].get('short_title', '')}")
    # Prevent </script> breakouts inside JSON script tag
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html_out = HTML_TEMPLATE.replace("__PAGE_TITLE__", page_title).replace("__SPEC_JSON__", safe_json)
    out_html.write_text(html_out, encoding="utf-8")
    return out_html


def cmd_init(args: argparse.Namespace) -> None:
    out_path = Path(args.out) if args.out else (ROOT / "work" / args.slug / "spec.json")
    if out_path.exists() and not args.force:
        raise SystemExit(f"Refusing to overwrite {out_path} (pass --force to overwrite)")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(build_starter_spec(args.slug, args.type, args.visual), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Created locked-format {args.type} starter spec: {out_path}")


def cmd_verify(args: argparse.Namespace) -> None:
    rep = verify_spec(Path(args.spec), offline=args.offline, strict=args.strict, from_bundle=args.from_bundle)
    dv, cc = rep["draft_vocabulary"], rep["contribution_coverage"]
    vocab_line = (
        "SKIPPED (--from-bundle; see bundled verification_report.md)"
        if dv.get("skipped_from_bundle")
        else f"{dv['draft_body_coverage_pct']}% ({dv['in_draft_body_words']}/{dv['total_content_words']} in draft body; {dv['out_of_draft_count']} out-of-draft)"
    )
    print(f"VERIFICATION: {rep['status']}")
    print(f"  Paper type:      {rep['paper_type']} (visual: {rep['visual_mode']}, format: {rep['locked_format']})")
    print(f"  Live DOI:        {rep['doi_check']['status']} ({rep['doi']})")
    print(f"  Contributions:   {cc['covered_count']}/{cc['highlighted_count']} highlighted pillars covered")
    print(f"  Draft vocab:     {vocab_line}")
    wb_ps = rep["word_budget"].get("per_scene") or {}
    ps_str = " · ".join(f"S{i}:{wb_ps.get(f'scene{i}', 0)}" for i in range(1, 6))
    print(f"  Headline nums:   {rep['number_budget']['count']}/{rep['number_budget']['max_allowed']}")
    print(f"  Visible words:   {rep['word_budget']['total_words']}/{rep['word_budget']['max_allowed']} ({ps_str})")
    print(f"  Claims matched:  {sum(1 for c in rep['claims'] if c['all_matched'])}/{len(rep['claims'])}")
    print(f"  Report saved:    {rep['report_md']}")
    for w in rep["warnings"]:
        print(f"  [WARN] {w}")
    for e in rep["errors"]:
        print(f"  [FAIL] {e}")
    if rep["status"] == "FAIL":
        sys.exit(1)


def cmd_build(args: argparse.Namespace) -> None:
    spec_path = Path(args.spec).resolve()
    if not args.skip_verify:
        rep = verify_spec(spec_path, offline=args.offline, strict=args.strict, from_bundle=args.from_bundle)
        dv, cc = rep["draft_vocabulary"], rep["contribution_coverage"]
        vocab_short = "skipped (--from-bundle)" if dv.get("skipped_from_bundle") else f"{dv['draft_body_coverage_pct']}%/{dv['out_of_draft_count']} out"
        print(
            f"Pre-render verify: {rep['status']} "
            f"(type: {rep['paper_type']}, contributions: {cc['covered_count']}/{cc['highlighted_count']}, "
            f"draft vocab: {vocab_short}, "
            f"nums: {rep['number_budget']['count']}/{rep['number_budget']['max_allowed']}, "
            f"words: {rep['word_budget']['total_words']}/{rep['word_budget']['max_allowed']})"
        )
        for w in rep["warnings"]:
            print(f"  [WARN] {w}")
        if rep["status"] == "FAIL":
            for e in rep["errors"]:
                print(f"  [FAIL] {e}")
            raise SystemExit(f"Blocked build: verification failed. See {rep['report_md']}")

    spec_dir = spec_path.parent
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    slug = (spec.get("meta") or {}).get("slug", "jie-highlight")
    out_html = render_preview_html(spec_path, spec_dir / "preview.html")
    print(f"Wrote self-contained browser preview: {out_html}")

    if args.html_only:
        return

    ffmpeg_bin = resolve_ffmpeg()
    out_mp4 = spec_dir / f"{slug}_spotlight.mp4"
    qa_dir = spec_dir / "qa_frames"
    if qa_dir.exists():
        shutil.rmtree(qa_dir)

    subprocess.run([
        "node", str(CAPTURE_SCRIPT),
        "--html", str(out_html),
        "--out", str(out_mp4),
        "--ffmpeg", ffmpeg_bin,
        "--width", str(LOCKED_WIDTH),
        "--height", str(LOCKED_HEIGHT),
        "--fps", str(LOCKED_FPS),
        "--duration", str(LOCKED_DURATION_S),
        "--snapshots-dir", str(qa_dir),
        "--snapshots", args.snapshots or "3.2,7.2,10.2,17.2,24.2,28.5",
    ], check=True)

    sheet = build_contact_sheet(qa_dir, spec_dir / "qa_contact_sheet.png")
    if sheet:
        print(f"Wrote QA contact sheet: {sheet}")


def cmd_bundle(args: argparse.Namespace) -> None:
    """Verify spec, render preview.html, and create a clean zip submission for the JIE Media Editor."""
    spec_path = Path(args.spec).resolve()
    rep = verify_spec(spec_path, offline=args.offline, strict=args.strict)
    if rep["status"] == "FAIL":
        for e in rep["errors"]:
            print(f"  [FAIL] {e}")
        raise SystemExit(f"Cannot bundle: verification failed. See {rep['report_md']}")

    spec_dir = spec_path.parent
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    slug = (spec.get("meta") or {}).get("slug", "jie-highlight")

    out_zip = Path(args.out).resolve() if args.out else (spec_dir / f"{slug}_jie_submission.zip")
    bundled_spec = json.loads(json.dumps(spec))
    exhibit_src: Path | None = None
    vis = bundled_spec.get("visual") or {}
    if vis.get("mode") == "author_exhibit" and vis.get("image_path"):
        img_p = Path(vis["image_path"])
        if not img_p.is_absolute():
            img_p = (spec_dir / img_p).resolve()
        if img_p.exists():
            exhibit_src = img_p
            vis["image_path"] = f"exhibit{img_p.suffix.lower()}"

    # Render preview.html from the exact bundled spec payload (with embedded exhibit image)
    payload = prepare_render_payload(bundled_spec, spec_dir)
    if exhibit_src:
        ext = exhibit_src.suffix.lower()
        mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
        payload["visual"]["image_data_uri"] = f"data:{mime};base64,{base64.b64encode(exhibit_src.read_bytes()).decode('ascii')}"
    page_title = html_lib.escape(f"JIE Research Highlight — {payload['meta'].get('short_title', '')}")
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    preview_html_str = HTML_TEMPLATE.replace("__PAGE_TITLE__", page_title).replace("__SPEC_JSON__", safe_json)

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("spec.json", json.dumps(bundled_spec, indent=2, ensure_ascii=False) + "\n")
        zf.write(spec_dir / "verification_report.md", "verification_report.md")
        zf.write(spec_dir / "verification_report.json", "verification_report.json")
        zf.writestr("preview.html", preview_html_str)
        if exhibit_src:
            zf.write(exhibit_src, f"exhibit{exhibit_src.suffix.lower()}")

    print(f"Wrote JIE submission bundle: {out_zip} ({out_zip.stat().st_size / 1024:.1f} KB)")


def main() -> None:
    p = argparse.ArgumentParser(description="JIE Research Highlight locked-format builder & verifier")
    sub = p.add_subparsers(dest="cmd", required=True)

    i = sub.add_parser("init", help="Create a starter spec.json for empirical, theory, or quantitative paper")
    i.add_argument("slug", help="Short lowercase paper slug (e.g. my-paper)")
    i.add_argument("--type", choices=sorted(PAPER_TYPE_FLOWS.keys()), required=True)
    i.add_argument("--visual", choices=["author_exhibit", "mechanism_diagram", "qualitative_shift"], default=None, help="Override Scene 3 visual mode")
    i.add_argument("--out", default=None)
    i.add_argument("--force", action="store_true")
    i.set_defaults(func=cmd_init)

    v = sub.add_parser("verify", help="Run all JIE format, word, number, contribution, and draft-vocabulary checks")
    v.add_argument("spec")
    v.add_argument("--offline", action="store_true")
    v.add_argument("--strict", action="store_true")
    v.add_argument("--from-bundle", action="store_true", help="Verify an unzipped author submission bundle without requiring paper.pdf on disk")
    v.set_defaults(func=cmd_verify)

    b = sub.add_parser("build", help="Verify and render preview.html (plus optional 1080p MP4)")
    b.add_argument("spec")
    b.add_argument("--html-only", action="store_true", help="Build browser preview.html only (no Node/ffmpeg needed)")
    b.add_argument("--skip-verify", action="store_true")
    b.add_argument("--offline", action="store_true")
    b.add_argument("--strict", action="store_true")
    b.add_argument("--from-bundle", action="store_true", help="Re-render an unzipped author submission bundle cleanly without paper.pdf")
    b.add_argument("--snapshots", default=None)
    b.set_defaults(func=cmd_build)

    z = sub.add_parser("bundle", help="Verify and package spec.json + preview.html + exhibit into a submission zip")
    z.add_argument("spec")
    z.add_argument("--out", default=None)
    z.add_argument("--offline", action="store_true")
    z.add_argument("--strict", action="store_true")
    z.set_defaults(func=cmd_bundle)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
