#!/usr/bin/env python3
"""Fetch a live github-readme-stats card and add a subtle ambient animation.

The result is a self-contained animated SVG (CSS only, no scripts and no
external resources) so GitHub can render it from an ``<img>`` tag.  The stats
data is baked in at generation time; run this on a schedule to keep it fresh.

Two kinds are supported:

* ``stats``  - GitHub stats card (rows, icons and rank circle)
* ``langs``  - most-used-languages card (stacked bar and language rows)
"""

from __future__ import annotations

import argparse
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

STYLE = """
  @keyframes card-dot-pulse {
    0%, 100% { opacity: 1; }
    50%      { opacity: .62; }
  }
  @keyframes card-spin { to { transform: rotate(360deg); } }
  @keyframes card-spin-rev { to { transform: rotate(-360deg); } }
  @keyframes card-edge {
    0%, 100% { opacity: .08; }
    50%      { opacity: .30; }
  }

  /* Disable every upstream/card load-in animation; keep only ambient loops. */
  .header { opacity: 1 !important; animation: none !important; }
  .rank-text {
    opacity: 1 !important;
    transform: translate(-5px, 5px);
    animation: none !important;
  }
  .rank-circle {
    animation: none !important;
    stroke-dashoffset: __RANK_OFFSET__;
  }
  .stagger { opacity: 1; animation: none !important; }
  .card-row { opacity: 1; transform: none; animation: none !important; }
  .card-row svg.icon { opacity: 1; transform: none; animation: none !important; }
  .card-row circle {
    animation: card-dot-pulse 2.6s ease-in-out infinite;
    animation-delay: var(--d, 0ms);
  }
  #rect-mask rect { animation: none !important; }
  .lang-progress { animation: none !important; }
  .card-bar { transform: none; animation: none !important; }
  .card-rank-glow { opacity: .18; }
  .card-dash {
    transform-box: fill-box;
    transform-origin: center;
    animation: card-spin 22s linear infinite;
  }
  .card-dash-rev { animation: card-spin-rev 30s linear infinite; }
  .card-edge { animation: card-edge 4.6s ease-in-out infinite; }

  @media (prefers-reduced-motion: reduce) {
    .card-row circle, .card-dash, .card-dash-rev, .card-edge {
      animation: none !important;
    }
    .card-row circle { opacity: 1 !important; }
    .card-rank-glow { opacity: .18; }
    .card-edge { opacity: .15; }
    .rank-text { transform: translate(-5px, 5px); }
  }
"""

ROW = re.compile(
    r'(<g class="stagger" style="animation-delay: (\d+)ms"[^>]*>)(.*?)(</g>)',
    re.DOTALL,
)
ROOT_DIMS = re.compile(
    r'<svg[^>]*\bwidth="([\d.]+)"[^>]*\bheight="([\d.]+)"',
    re.DOTALL,
)
RANK_GROUP = re.compile(r'<g[^>]*data-testid="rank-circle"[^>]*>', re.DOTALL)
RANK_FINAL = re.compile(
    r"@keyframes\s+rankAnimation\s*\{.*?to\s*\{\s*stroke-dashoffset:\s*([^;]+);",
    re.DOTALL,
)


def fetch_svg(url: str) -> str:
    url = url.split("#", 1)[0]
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "github-card-animation", "Accept": "image/svg+xml"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


def _palette(url: str) -> dict[str, str]:
    if "theme=vue" in url:
        return {
            "accent": "#41B883",
            "accent2": "#F8D847",
        }
    return {
        "accent": "#FE428E",
        "accent2": "#F8D847",
    }


def _style(rank_offset: str) -> str:
    return STYLE.replace("__RANK_OFFSET__", rank_offset)


def _defs(palette: dict[str, str], kind: str) -> str:
    rank = ""
    if kind == "stats":
        rank = f"""
      <radialGradient id='card-rank-glow'>
        <stop offset='0%' stop-color='{palette['accent']}' stop-opacity='.55'/>
        <stop offset='100%' stop-color='{palette['accent']}' stop-opacity='0'/>
      </radialGradient>"""
    return f"""
    <defs>{rank}
    </defs>"""


def _wrap_rows(svg: str) -> str:
    def repl(match: re.Match[str]) -> str:
        delay = match.group(2)
        return (
            f"<g class='card-row' style='--d:{delay}ms'>"
            f"{match.group(1)}{match.group(3)}{match.group(4)}</g>"
        )

    return ROW.sub(repl, svg)


def _add_bars(svg: str) -> str:
    index = 0

    def repl(_match: re.Match[str]) -> str:
        nonlocal index
        delay = index * 70
        index += 1
        return (
            f"class='card-bar' style='--bar-delay:{delay}ms' "
            "data-testid='lang-progress'"
        )

    return re.sub(r'data-testid="lang-progress"', repl, svg)


def _rank_fx(svg: str, palette: dict[str, str]) -> str:
    group = RANK_GROUP.search(svg)
    if not group:
        return svg
    transform = re.search(
        r'transform="translate\(([-\d.]+),\s*([-\d.]+)\)"', group.group(0)
    )
    rim_tag = re.search(r'<circle[^>]*class="rank-circle-rim"[^>]*>', svg, re.DOTALL)
    if not transform or not rim_tag:
        return svg
    cx_attr = re.search(r'cx="([-\d.]+)"', rim_tag.group(0))
    cy_attr = re.search(r'cy="([-\d.]+)"', rim_tag.group(0))
    r_attr = re.search(r'r="([-\d.]+)"', rim_tag.group(0))
    if not cx_attr or not cy_attr or not r_attr:
        return svg

    cx = float(transform.group(1)) + float(cx_attr.group(1))
    cy = float(transform.group(2)) + float(cy_attr.group(1))
    radius = float(r_attr.group(1))
    glow = radius + 6
    dash1 = radius + 8
    dash2 = radius + 14

    fx = f"""<g class='card-rank-fx' pointer-events='none'>
      <circle class='card-rank-glow' cx='{cx:g}' cy='{cy:g}' r='{glow:g}'
              fill='url(#card-rank-glow)'/>
      <circle class='card-dash' cx='{cx:g}' cy='{cy:g}' r='{dash1:g}'
              fill='none' stroke='{palette['accent2']}' stroke-width='1'
              stroke-dasharray='2 10' opacity='.35'/>
      <circle class='card-dash card-dash-rev' cx='{cx:g}' cy='{cy:g}' r='{dash2:g}'
              fill='none' stroke='{palette['accent']}' stroke-width='1'
              stroke-dasharray='1 14' opacity='.30'/>
    </g>"""
    return svg[: group.start()] + fx + svg[group.start() :]


def _front(palette: dict[str, str], width: float, height: float) -> str:
    return f"""
    <g class='card-fx' pointer-events='none'>
      <rect class='card-edge' x='0.5' y='0.5' width='{width - 1:g}'
            height='{height * 0.99:.2f}' rx='4.5' fill='none'
            stroke='{palette['accent']}' stroke-width='1'/>
    </g>"""


def inject(svg: str, url: str, kind: str) -> str:
    if "card-anim" in svg:
        return svg

    dims = ROOT_DIMS.search(svg)
    if not dims:
        raise ValueError("Unexpected card SVG: could not read width/height")
    width, height = float(dims.group(1)), float(dims.group(2))
    palette = _palette(url)

    if kind == "langs":
        svg = _add_bars(svg)
    svg = _wrap_rows(svg)
    if kind == "stats":
        svg = _rank_fx(svg, palette)

    rank_match = RANK_FINAL.search(svg)
    rank_offset = rank_match.group(1).strip() if rank_match else "0"

    if "</style>" not in svg:
        raise ValueError("Unexpected card SVG: missing </style>")
    svg = svg.replace(
        "</style>",
        f"</style>\n<style id='card-anim'>{_style(rank_offset)}</style>"
        f"{_defs(palette, kind)}",
        1,
    )

    close = svg.rfind("</svg>")
    if close == -1:
        raise ValueError("Unexpected card SVG: missing </svg>")
    svg = svg[:close] + _front(palette, width, height) + svg[close:]

    ET.fromstring(svg)  # fail fast on malformed XML
    return svg


def main() -> None:
    parser = argparse.ArgumentParser(description="Animate a GitHub stats card SVG")
    parser.add_argument("--kind", choices=("stats", "langs"), required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    animated = inject(fetch_svg(args.url), args.url, args.kind)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(animated, encoding="utf-8")
    print(f"wrote {out} ({len(animated):,} bytes)")


if __name__ == "__main__":
    main()
