#!/usr/bin/env python3
"""Fetch a live GitHub streak-stats SVG and add a fiery animation.

The result is a self-contained animated SVG (CSS + SMIL-free, no scripts and
no external resources) so GitHub can render it inline from an ``<img>`` tag.
The stats data is baked in at generation time; run this on a schedule to keep
it fresh.
"""

from __future__ import annotations

import argparse
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

DEFAULT_URL = (
    "https://github-readme-streak-stats-sk.vercel.app/"
    "?user=SilenZcience&theme=radical&hide_border=true"
)

FIRE_GROUP = re.compile(
    r"<g transform='translate\(247\.5,\s*19\.5\)'.*?</g>",
    re.DOTALL,
)
NUMBER_GROUP = re.compile(
    r"<g transform='translate\(247\.5,\s*48\)'>.*?</g>",
    re.DOTALL,
)

# cx, cy, r, animation-delay, drift variant
EMBERS = [
    (249, 42, 1.1, -0.2, "a"),
    (244, 43, 1.3, -1.1, "b"),
    (254, 42, 1.0, -1.9, "c"),
    (247, 41, 1.2, -2.4, "a"),
    (257, 43, 0.9, -0.7, "b"),
    (240, 43, 1.0, -1.5, "c"),
    (251, 40, 1.4, -0.9, "a"),
    (238, 41, 0.8, -2.1, "b"),
    (259, 41, 1.1, -1.3, "c"),
    (246, 44, 0.9, -0.4, "a"),
    (242, 40, 1.2, -2.7, "b"),
    (255, 44, 1.0, -1.7, "c"),
]

# cx, cy, r, animation-delay, direction variant
BURSTS = [
    (249, 43, 1.5, -0.1, "a"),
    (245, 42, 1.2, -1.3, "b"),
    (253, 42, 1.3, -2.1, "c"),
    (247, 44, 1.1, -0.8, "a"),
    (251, 44, 1.4, -2.6, "b"),
    (243, 43, 1.0, -1.7, "c"),
]

# cx, cy, r  (kept symmetric so the bbox centre is the ring centre)
ORBIT = [
    (247.5, 31, 1.6),
    (287.5, 71, 1.3),
    (247.5, 111, 1.1),
    (207.5, 71, 1.4),
]

# cx, cy, r, animation-delay, drift variant
SIDE_SPARKS = {
    "left": [
        (56, 92, 1.0, -0.4, "b"),
        (82, 96, 1.3, -1.6, "a"),
        (108, 91, 0.9, -2.5, "c"),
    ],
    "right": [
        (386, 92, 1.0, -1.1, "c"),
        (412, 96, 1.3, -2.3, "a"),
        (438, 91, 0.9, -0.7, "b"),
    ],
}

SIDE_NUMBER = {
    "left": re.compile(r"<g transform='translate\(82\.5,\s*48\)'>.*?</g>", re.DOTALL),
    "right": re.compile(r"<g transform='translate\(412\.5,\s*48\)'>.*?</g>", re.DOTALL),
}


def fetch_svg(url: str) -> str:
    url = url.split("#", 1)[0]
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "streak-fire-svg", "Accept": "image/svg+xml"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


def _palette(url: str) -> dict[str, object]:
    if "theme=vue" in url:
        return {
            "flame": "#41B883",
            "hot": "#F8D847",
            "lite": "#2E9E77",
            "ember": "#2E8B6E",
            "sheen": "#273849",
            "sparks": ["#41B883", "#F8D847", "#2E8B6E", "#2E9E77"],
        }
    return {
        "flame": "#FE428E",
        "hot": "#F8D847",
        "lite": "#FFA6C9",
        "ember": "#FF8A3D",
        "sheen": "#FFFFFF",
        "sparks": ["#F8D847", "#FE428E", "#FF8A3D", "#FFA6C9"],
    }


def _style(c: dict[str, object]) -> str:
    flame, hot, lite, ember = c["flame"], c["hot"], c["lite"], c["ember"]
    return f"""
    <style id='sk-fire-anim'>
      @keyframes sk-fire {{
        0%, 100% {{ transform: scale(1, 1) translateY(0); opacity: 1; }}
        12%      {{ transform: scale(1.05, .96) translateY(.5px); opacity: .90; }}
        27%      {{ transform: scale(.97, 1.05) translateY(-1px); opacity: 1; }}
        43%      {{ transform: scale(1.03, .98) translateX(.5px); opacity: .92; }}
        61%      {{ transform: scale(1, 1.03) translateY(-.5px); opacity: 1; }}
        78%      {{ transform: scale(1.04, .97) translateY(.5px); opacity: .94; }}
      }}
      @keyframes sk-flame {{
        0%, 100% {{ fill: {flame}; }}
        35%      {{ fill: {hot}; }}
        65%      {{ fill: {lite}; }}
      }}
      @keyframes sk-fire-glow {{
        0%, 100% {{ opacity: .18; transform: scale(1); }}
        30%      {{ opacity: .40; transform: scale(1.12); }}
        55%      {{ opacity: .24; transform: scale(.96); }}
        78%      {{ opacity: .50; transform: scale(1.08); }}
      }}
      @keyframes sk-ember-a {{
        0%   {{ opacity: 0; transform: translate(0, 2px) scale(.55); }}
        12%  {{ opacity: .95; }}
        60%  {{ opacity: .55; }}
        100% {{ opacity: 0; transform: translate(6px, -28px) scale(1.2); }}
      }}
      @keyframes sk-ember-b {{
        0%   {{ opacity: 0; transform: translate(0, 2px) scale(.55); }}
        12%  {{ opacity: .95; }}
        60%  {{ opacity: .55; }}
        100% {{ opacity: 0; transform: translate(-9px, -22px) scale(1.2); }}
      }}
      @keyframes sk-ember-c {{
        0%   {{ opacity: 0; transform: translate(0, 2px) scale(.55); }}
        12%  {{ opacity: .95; }}
        60%  {{ opacity: .55; }}
        100% {{ opacity: 0; transform: translate(3px, -34px) scale(1.2); }}
      }}
      @keyframes sk-burst-a {{
        0%, 62%, 100% {{ opacity: 0; transform: translate(0, 0) scale(.3); }}
        64% {{ opacity: 1; transform: translate(0, 0) scale(.7); }}
        80% {{ opacity: 0; transform: translate(-18px, -16px) scale(1); }}
      }}
      @keyframes sk-burst-b {{
        0%, 62%, 100% {{ opacity: 0; transform: translate(0, 0) scale(.3); }}
        64% {{ opacity: 1; transform: translate(0, 0) scale(.7); }}
        80% {{ opacity: 0; transform: translate(18px, -14px) scale(1); }}
      }}
      @keyframes sk-burst-c {{
        0%, 62%, 100% {{ opacity: 0; transform: translate(0, 0) scale(.3); }}
        64% {{ opacity: 1; transform: translate(0, 0) scale(.7); }}
        80% {{ opacity: 0; transform: translate(-8px, -26px) scale(1); }}
      }}
      @keyframes sk-ring {{
        0%, 100% {{ opacity: 0; transform: scale(.96); }}
        50%      {{ opacity: .30; transform: scale(1.06); }}
      }}
      @keyframes sk-spin {{ to {{ transform: rotate(360deg); }} }}
      @keyframes sk-spin-rev {{ to {{ transform: rotate(-360deg); }} }}
      @keyframes sk-num {{
        0%, 100% {{ transform: scale(1); }}
        50%      {{ transform: scale(1.06); }}
      }}
      @keyframes sk-num-hue {{
        0%, 100% {{ fill: {hot}; }}
        50%      {{ fill: {lite}; }}
      }}
      @keyframes sk-num-glow {{
        0%, 100% {{ opacity: .10; transform: scale(.95); }}
        50%      {{ opacity: .34; transform: scale(1.08); }}
      }}
      @keyframes sk-side-num {{
        0%, 100% {{ transform: scale(1); }}
        50%      {{ transform: scale(1.05); }}
      }}
      @keyframes sk-side-glow {{
        0%, 100% {{ opacity: .08; transform: scale(.92); }}
        50%      {{ opacity: .30; transform: scale(1.08); }}
      }}
      @keyframes sk-side-hue {{
        0%, 100% {{ fill: {flame}; }}
        50%      {{ fill: {lite}; }}
      }}
      @keyframes sk-divider {{
        0%, 100% {{ stroke-opacity: .45; }}
        50%      {{ stroke-opacity: 1; }}
      }}
      @keyframes sk-line-spark {{
        0%   {{ opacity: 0; transform: translateY(0); }}
        12%  {{ opacity: .9; }}
        70%  {{ opacity: .55; }}
        100% {{ opacity: 0; transform: translateY(142px); }}
      }}
      @keyframes sk-sheen {{
        0%   {{ transform: translateX(-180px); opacity: 0; }}
        6%   {{ opacity: .7; }}
        22%  {{ opacity: .7; }}
        32%  {{ transform: translateX(560px); opacity: 0; }}
        100% {{ transform: translateX(560px); opacity: 0; }}
      }}
      @keyframes sk-edge {{
        0%, 100% {{ opacity: .08; }}
        50%      {{ opacity: .35; }}
      }}
      .sk-fire      {{ transform-box: fill-box; transform-origin: center bottom;
                       animation: sk-fire 1.7s ease-in-out infinite; }}
      .sk-fire path[fill]:not([fill='none']) {{ animation: sk-flame 3.6s linear infinite; }}
      .sk-fire-glow {{ transform-box: fill-box; transform-origin: center;
                       animation: sk-fire-glow 1.7s ease-in-out infinite; }}
      .sk-ember     {{ transform-box: fill-box; transform-origin: center;
                       animation-duration: 2.8s; animation-timing-function: ease-out;
                       animation-iteration-count: infinite; }}
      .sk-ember-a   {{ animation-name: sk-ember-a; }}
      .sk-ember-b   {{ animation-name: sk-ember-b; }}
      .sk-ember-c   {{ animation-name: sk-ember-c; }}
      .sk-burst     {{ transform-box: fill-box; transform-origin: center;
                       animation-duration: 3.6s; animation-timing-function: ease-out;
                       animation-iteration-count: infinite; animation-fill-mode: both; }}
      .sk-burst-a   {{ animation-name: sk-burst-a; }}
      .sk-burst-b   {{ animation-name: sk-burst-b; }}
      .sk-burst-c   {{ animation-name: sk-burst-c; }}
      .sk-ring      {{ transform-box: fill-box; transform-origin: center;
                       animation: sk-ring 3.4s ease-in-out infinite; }}
      .sk-orbit     {{ transform-box: fill-box; transform-origin: center;
                       animation: sk-spin 16s linear infinite; }}
      .sk-dash      {{ transform-box: fill-box; transform-origin: center;
                       animation: sk-spin 22s linear infinite; }}
      .sk-dash-rev  {{ transform-box: fill-box; transform-origin: center;
                       animation: sk-spin-rev 30s linear infinite; }}
      .sk-num       {{ transform-box: fill-box; transform-origin: center;
                       animation: sk-num 2.3s ease-in-out infinite; }}
      .sk-num text  {{ animation: sk-num-hue 2.8s ease-in-out infinite; }}
      .sk-num-glow  {{ transform-box: fill-box; transform-origin: center;
                       animation: sk-num-glow 2.3s ease-in-out infinite; }}
      .sk-side      {{ transform-box: fill-box; transform-origin: center;
                       animation: sk-side-num 3.4s ease-in-out infinite; }}
      .sk-side-right {{ animation-delay: -1.2s; }}
      .sk-side text {{ animation: sk-side-hue 3.4s ease-in-out infinite; }}
      .sk-side-right text {{ animation-delay: -1.4s; }}
      .sk-side-glow {{ transform-box: fill-box; transform-origin: center;
                       animation: sk-side-glow 3.4s ease-in-out infinite; }}
      .sk-side-glow-right {{ animation-delay: -1.7s; }}
      .sk-divider   {{ animation: sk-divider 4.2s ease-in-out infinite; }}
      .sk-divider-2 {{ animation-delay: -2.1s; }}
      .sk-line-spark {{ animation: sk-line-spark 5.5s ease-in-out infinite; }}
      .sk-sheen     {{ animation: sk-sheen 9s ease-in-out infinite; }}
      .sk-edge      {{ animation: sk-edge 4.6s ease-in-out infinite; }}
      @media (prefers-reduced-motion: reduce) {{
        .sk-fire, .sk-fire-glow, .sk-ember, .sk-burst, .sk-ring, .sk-orbit,
        .sk-dash, .sk-dash-rev, .sk-num, .sk-num-glow, .sk-num text, .sk-sheen,
        .sk-edge, .sk-side, .sk-side-glow, .sk-side text, .sk-divider,
        .sk-line-spark, .sk-fire path[fill]:not([fill='none']) {{
          animation: none !important;
        }}
        .sk-fire-glow {{ opacity: .3; }}
        .sk-ember, .sk-burst, .sk-line-spark {{ opacity: 0; }}
        .sk-ring {{ opacity: .2; }}
        .sk-side-glow {{ opacity: .18; }}
      }}
    </style>
    <defs>
      <radialGradient id='sk-fire-glow-grad'>
        <stop offset='0%' stop-color='{flame}' stop-opacity='.55'/>
        <stop offset='55%' stop-color='{flame}' stop-opacity='.16'/>
        <stop offset='100%' stop-color='{flame}' stop-opacity='0'/>
      </radialGradient>
      <radialGradient id='sk-num-glow-grad'>
        <stop offset='0%' stop-color='{hot}' stop-opacity='.5'/>
        <stop offset='100%' stop-color='{hot}' stop-opacity='0'/>
      </radialGradient>
      <radialGradient id='sk-side-glow-grad'>
        <stop offset='0%' stop-color='{flame}' stop-opacity='.5'/>
        <stop offset='60%' stop-color='{flame}' stop-opacity='.14'/>
        <stop offset='100%' stop-color='{flame}' stop-opacity='0'/>
      </radialGradient>
      <linearGradient id='sk-sheen-grad' x1='0' y1='0' x2='1' y2='0'>
        <stop offset='0%' stop-color='{c['sheen']}' stop-opacity='0'/>
        <stop offset='50%' stop-color='{c['sheen']}' stop-opacity='.12'/>
        <stop offset='100%' stop-color='{c['sheen']}' stop-opacity='0'/>
      </linearGradient>
    </defs>
    """


def _embers(c: dict[str, object]) -> str:
    sparks = c["sparks"]
    return "\n".join(
        f"            <circle class='sk-ember sk-ember-{variant}' cx='{cx}' cy='{cy}'"
        f" r='{r}' fill='{sparks[i % len(sparks)]}' style='animation-delay:{delay}s'/>"
        for i, (cx, cy, r, delay, variant) in enumerate(EMBERS)
    )


def _bursts(c: dict[str, object]) -> str:
    sparks = c["sparks"]
    return "\n".join(
        f"          <circle class='sk-burst sk-burst-{variant}' cx='{cx}' cy='{cy}'"
        f" r='{r}' fill='{sparks[i % len(sparks)]}' style='animation-delay:{delay}s'/>"
        for i, (cx, cy, r, delay, variant) in enumerate(BURSTS)
    )


def _behind(c: dict[str, object]) -> str:
    sparks = c["sparks"]
    orbit = "\n".join(
        f"            <circle cx='{x}' cy='{y}' r='{r}' fill='{sparks[i % len(sparks)]}'/>"
        for i, (x, y, r) in enumerate(ORBIT)
    )
    return f"""
        <g class='sk-fx' style='pointer-events: none'>
          <circle class='sk-fire-glow' cx='249' cy='31' r='30' fill='url(#sk-fire-glow-grad)'/>
          <circle class='sk-fire-glow' cx='249' cy='31' r='48' fill='url(#sk-fire-glow-grad)'
                  opacity='.5' style='animation-delay: -.55s; animation-duration: 2.4s'/>
          <circle class='sk-ring' cx='247.5' cy='71' r='40' fill='none'
                  stroke='{c['flame']}' stroke-width='5'/>
          <circle class='sk-dash' cx='247.5' cy='71' r='47' fill='none'
                  stroke='{c['hot']}' stroke-width='1' stroke-dasharray='2 10' opacity='.4'/>
          <circle class='sk-dash-rev' cx='247.5' cy='71' r='53' fill='none'
                  stroke='{c['flame']}' stroke-width='1' stroke-dasharray='1 14' opacity='.3'/>
          <g class='sk-orbit'>
{orbit}
          </g>
{_bursts(c)}
        </g>
    """


def _side_layer(c: dict[str, object], side: str, cx: float) -> str:
    sparks = c["sparks"]
    items = "\n".join(
        f"          <circle class='sk-ember sk-ember-{variant}' cx='{x}' cy='{y}'"
        f" r='{r}' fill='{sparks[i % len(sparks)]}' style='animation-delay:{delay}s'/>"
        for i, (x, y, r, delay, variant) in enumerate(SIDE_SPARKS[side])
    )
    glow_cls = "sk-side-glow" if side == "left" else "sk-side-glow sk-side-glow-right"
    return f"""
        <g class='sk-fx' style='pointer-events: none'>
          <circle class='{glow_cls}' cx='{cx}' cy='71' r='38' fill='url(#sk-side-glow-grad)'/>
{items}
        </g>
    """


def _animate_side(svg: str, side: str, c: dict[str, object]) -> str:
    match = SIDE_NUMBER[side].search(svg)
    if not match:
        return svg
    cx = 82.5 if side == "left" else 412.5
    cls = "sk-side" if side == "left" else "sk-side sk-side-right"
    layer = _side_layer(c, side, cx)
    wrapped = f"<g class='{cls}'>{match.group(0)}</g>"
    return svg[: match.start()] + layer + wrapped + svg[match.end() :]


def _front(c: dict[str, object]) -> str:
    return f"""
        <g class='sk-fx' style='pointer-events: none'>
          <rect class='sk-sheen' x='0' y='0' width='140' height='195' fill='url(#sk-sheen-grad)'/>
          <rect class='sk-edge' x='0.5' y='0.5' width='494' height='194' rx='4.5'
                fill='none' stroke='{c['flame']}' stroke-width='1'/>
          <circle class='sk-line-spark' cx='165' cy='28' r='1.2' fill='{c['hot']}'
                  style='animation-delay: -1.2s'/>
          <circle class='sk-line-spark' cx='330' cy='28' r='1.2' fill='{c['hot']}'
                  style='animation-delay: -3.1s'/>
        </g>
    """


def bake_visible(svg: str) -> str:
    """Force the streak card's fade-in elements to their visible end state.

    The upstream SVG hides text with ``opacity: 0`` and relies on a one-shot
    CSS animation to reveal it. If a renderer does not advance those
    animations (or the user prefers reduced motion), the card would look
    empty, so bake the final state in.
    """
    svg = re.sub(
        r"opacity:\s*0\s*;\s*animation:\s*fadein[^'\"]*",
        "opacity:1;",
        svg,
    )
    svg = re.sub(r"animation:\s*currstreak[^;'\"]*;?", "", svg)
    return svg


def inject(svg: str, url: str) -> str:
    if "sk-fire-anim" in svg:
        return svg

    svg = bake_visible(svg)
    c = _palette(url)

    if "</defs>" not in svg or "</svg>" not in svg:
        raise ValueError("Unexpected streak SVG: missing </defs> or </svg>")

    # Glow behind the current streak number.
    number = NUMBER_GROUP.search(svg)
    if number:
        wrapped = f"<g class='sk-num'>{number.group(0)}</g>"
        svg = svg[: number.start()] + wrapped + svg[number.end() :]
        anchor = svg.find("<g class='sk-num'>")
        glow = (
            "<circle class='sk-num-glow' cx='247.5' cy='71' r='34'"
            " fill='url(#sk-num-glow-grad)'/>"
        )
        svg = svg[:anchor] + glow + svg[anchor:]

    # Animate the side numbers (Total Contributions / Longest Streak).
    svg = _animate_side(svg, "left", c)
    svg = _animate_side(svg, "right", c)

    # Make the divider lines breathe and carry a traveling spark.
    svg = svg.replace("<line x1='165'", "<line class='sk-divider' x1='165'", 1)
    svg = svg.replace("<line x1='330'", "<line class='sk-divider sk-divider-2' x1='330'", 1)

    # Wrap the original flame group and add embers inside the same flicker.
    fire = FIRE_GROUP.search(svg)
    if not fire:
        raise ValueError("Could not find the fire icon group in the streak SVG")
    wrapped_fire = f"<g class='sk-fire'>{_embers(c)}{fire.group(0)}</g>"
    svg = svg[: fire.start()] + wrapped_fire + svg[fire.end() :]

    # Behind-the-flame effects.
    anchor = svg.find("<g class='sk-fire'>")
    svg = svg[:anchor] + _behind(c) + svg[anchor:]

    # Full-card effects (inside the clipped card group).
    close = svg.rfind("</g>")
    svg = svg[:close] + _front(c) + svg[close:]

    # Styles + gradients.
    svg = svg.replace("</defs>", f"{_style(c)}    </defs>", 1)
    ET.fromstring(svg)  # fail fast on malformed XML
    return svg


def main() -> None:
    parser = argparse.ArgumentParser(description="Add a fire animation to a streak SVG")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--out", default="streak/streak.svg")
    args = parser.parse_args()

    animated = inject(fetch_svg(args.url), args.url)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(animated, encoding="utf-8")
    print(f"wrote {out} ({len(animated):,} bytes)")


if __name__ == "__main__":
    main()
