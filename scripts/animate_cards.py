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
  @keyframes card-row-in {
    from { opacity: 0; transform: translateX(-14px); }
    to   { opacity: 1; transform: translateX(0); }
  }
  @keyframes card-icon-pop {
    from { opacity: 0; transform: scale(.5); }
    to   { opacity: 1; transform: scale(1); }
  }
  @keyframes card-dot-pop {
    from { opacity: 0; transform: scale(.3); }
    to   { opacity: 1; transform: scale(1); }
  }
  @keyframes card-dot-pulse {
    0%, 100% { opacity: 1; }
    50%      { opacity: .62; }
  }
  @keyframes card-header-glow {
    0%, 100% { fill: __ACCENT__; }
    50%      { fill: __ACCENT2__; }
  }
  @keyframes card-rank-hue {
    0%, 100% { fill: __ACCENT__; }
    50%      { fill: __ACCENT2__; }
  }
  @keyframes card-sheen {
    0%   { transform: translateX(-40px); opacity: 0; }
    6%   { opacity: .75; }
    22%  { opacity: .75; }
    32%  { transform: translateX(560px); opacity: 0; }
    100% { transform: translateX(560px); opacity: 0; }
  }
  @keyframes card-edge {
    0%, 100% { opacity: .08; }
    50%      { opacity: .30; }
  }
  @keyframes card-glow {
    0%, 100% { opacity: .14; transform: scale(1); }
    50%      { opacity: .38; transform: scale(1.10); }
  }
  @keyframes card-spin { to { transform: rotate(360deg); } }
  @keyframes card-spin-rev { to { transform: rotate(-360deg); } }
  @keyframes card-bar-in {
    from { transform: scaleX(0); }
    to   { transform: scaleX(1); }
  }

  .header {
    animation: fadeInAnimation .8s ease-in-out forwards,
               card-header-glow 4s ease-in-out infinite;
  }
  .rank-text {
    animation: scaleInAnimation .3s ease-in-out forwards,
               card-rank-hue 3.4s ease-in-out infinite;
  }
  .stagger { opacity: 1; animation: none; }
  .card-row {
    animation: card-row-in .55s cubic-bezier(.22,.61,.36,1) both;
    animation-delay: var(--d, 0ms);
  }
  .card-row svg.icon {
    transform-box: fill-box;
    transform-origin: center;
    animation: card-icon-pop .45s cubic-bezier(.22,.61,.36,1) both;
    animation-delay: var(--d, 0ms);
  }
  .card-row circle {
    transform-box: fill-box;
    transform-origin: center;
    animation: card-dot-pop .5s cubic-bezier(.22,.61,.36,1) both,
               card-dot-pulse 2.6s ease-in-out infinite;
    animation-delay: var(--d, 0ms), calc(var(--d, 0ms) + .7s);
  }
  #rect-mask rect { animation: none; }
  .card-bar {
    transform-box: fill-box;
    transform-origin: left center;
    animation: card-bar-in .65s cubic-bezier(.22,.61,.36,1) both;
    animation-delay: var(--bar-delay, 0ms);
  }
  .card-rank-glow {
    transform-box: fill-box;
    transform-origin: center;
    opacity: .18;
    animation: card-glow 2.8s ease-in-out infinite;
  }
  .card-dash {
    transform-box: fill-box;
    transform-origin: center;
    animation: card-spin 22s linear infinite;
  }
  .card-dash-rev { animation: card-spin-rev 30s linear infinite; }
  .card-orbit {
    transform-box: fill-box;
    transform-origin: center;
    animation: card-spin 16s linear infinite;
  }
  .card-sheen { opacity: 0; animation: card-sheen 9s ease-in-out infinite; }
  .card-edge { opacity: .15; animation: card-edge 4.6s ease-in-out infinite; }

  @media (prefers-reduced-motion: reduce) {
    .header, .rank-text, .stagger, .card-row, .card-row svg.icon,
    .card-row circle, .rank-circle, .card-rank-glow, .card-dash,
    .card-dash-rev, .card-orbit, .card-bar, .card-sheen, .card-edge {
      animation: none !important;
    }
    .stagger, .card-row, .card-row svg.icon, .card-row circle {
      opacity: 1 !important;
      transform: none !important;
    }
    .card-sheen { opacity: 0 !important; }
    .card-rank-glow { opacity: .18; }
    .card-edge { opacity: .15; }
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
            "sheen": "#41B883",
            "sheen_op": ".10",
        }
    return {
        "accent": "#FE428E",
        "accent2": "#F8D847",
        "sheen": "#FFFFFF",
        "sheen_op": ".12",
    }


def _style(palette: dict[str, str]) -> str:
    return (
        STYLE.replace("__ACCENT__", palette["accent"])
        .replace("__ACCENT2__", palette["accent2"])
    )


def _defs(palette: dict[str, str], width: float, height: float, kind: str) -> str:
    rank = ""
    if kind == "stats":
        rank = f"""
      <radialGradient id='card-rank-glow'>
        <stop offset='0%' stop-color='{palette['accent']}' stop-opacity='.55'/>
        <stop offset='100%' stop-color='{palette['accent']}' stop-opacity='0'/>
      </radialGradient>"""
    return f"""
    <defs>
      <linearGradient id='card-sheen-grad' x1='0' y1='0' x2='1' y2='0'>
        <stop offset='0%' stop-color='{palette['sheen']}' stop-opacity='0'/>
        <stop offset='50%' stop-color='{palette['sheen']}' stop-opacity='{palette['sheen_op']}'/>
        <stop offset='100%' stop-color='{palette['sheen']}' stop-opacity='0'/>
      </linearGradient>
      <clipPath id='card-clip'>
        <rect x='0.5' y='0.5' width='{width - 1:g}' height='{height * 0.99:.2f}' rx='4.5'/>
      </clipPath>{rank}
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
    orbit = radius + 10

    fx = f"""<g class='card-rank-fx' pointer-events='none'>
      <circle class='card-rank-glow' cx='{cx:g}' cy='{cy:g}' r='{glow:g}'
              fill='url(#card-rank-glow)'/>
      <circle class='card-dash' cx='{cx:g}' cy='{cy:g}' r='{dash1:g}'
              fill='none' stroke='{palette['accent2']}' stroke-width='1'
              stroke-dasharray='2 10' opacity='.35'/>
      <circle class='card-dash card-dash-rev' cx='{cx:g}' cy='{cy:g}' r='{dash2:g}'
              fill='none' stroke='{palette['accent']}' stroke-width='1'
              stroke-dasharray='1 14' opacity='.30'/>
      <g class='card-orbit'>
        <circle cx='{cx:g}' cy='{cy - orbit:g}' r='1.6' fill='{palette['accent2']}'/>
        <circle cx='{cx + orbit:g}' cy='{cy:g}' r='1.3' fill='{palette['accent']}'/>
        <circle cx='{cx:g}' cy='{cy + orbit:g}' r='1.1' fill='{palette['accent2']}'/>
        <circle cx='{cx - orbit:g}' cy='{cy:g}' r='1.4' fill='{palette['accent']}'/>
      </g>
    </g>"""
    return svg[: group.start()] + fx + svg[group.start() :]


def _front(palette: dict[str, str], width: float, height: float) -> str:
    return f"""
    <g class='card-fx' pointer-events='none'>
      <g clip-path='url(#card-clip)'>
        <rect class='card-sheen' x='-160' y='0' width='160' height='{height:g}'
              fill='url(#card-sheen-grad)'/>
      </g>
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

    if "</style>" not in svg:
        raise ValueError("Unexpected card SVG: missing </style>")
    svg = svg.replace(
        "</style>",
        f"</style>\n<style id='card-anim'>{_style(palette)}</style>"
        f"{_defs(palette, width, height, kind)}",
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
