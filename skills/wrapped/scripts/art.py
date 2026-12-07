"""The persona artwork: nine original animals and ten pieces of gear, drawn as flat inline SVG.

Every animal is built from the same few shapes (round bodies, dot eyes with a highlight, simple features) so the
set reads as one family. Each animal names three anchor points, and every piece of gear is drawn relative to
one of them, so any gear fits any animal:
  head  (x, y, width)  the top of the head, for hats
  eyes  (x, y, dx)     the centre between the eyes and half the distance between them, for glasses
  hand  (x, y)         where a held tool's grip sits (the animal's right, the viewer's right)
No text, no numbers, no external references: the page stays self-contained.
"""
from __future__ import annotations

import html

VIEWBOX = "0 0 200 190"
LINE = "#2a2238"

# card colours per day-part (the clock card's keys); ink on sky is at least 4.5:1
SKY = {
    "early":   {"sky": "#fbe3ef", "ink": "#3a1d33", "soft": "#f2bcd6", "hl": "#d6336c"},
    "day":     {"sky": "#d6ecff", "ink": "#142a44", "soft": "#a9d1f5", "hl": "#c27c00"},
    "evening": {"sky": "#4a1f4f", "ink": "#ffe9f6", "soft": "#6e3474", "hl": "#ff9fc8"},
    "night":   {"sky": "#231a4f", "ink": "#f3f0ff", "soft": "#3d3480", "hl": "#ffe27a"},
}


def _eyes(x: float, y: float, dx: float, r: float = 5.5, color: str = LINE) -> str:
    out = ""
    for cx in (x - dx, x + dx):
        out += (f'<circle cx="{cx:g}" cy="{y:g}" r="{r:g}" fill="{color}"/>'
                f'<circle cx="{cx + r * .35:g}" cy="{y - r * .35:g}" r="{r * .33:g}" fill="#fff"/>')
    return out


def _smile(x: float, y: float, w: float = 8, color: str = LINE) -> str:
    return (f'<path d="M{x - w:g} {y:g} q{w:g} {w * .7:g} {2 * w:g} 0" stroke="{color}" stroke-width="3" '
            f'fill="none" stroke-linecap="round"/>')


# ---------- animals: each returns (svg, anchors) ----------

def _cheeks(x: float, y: float, dx: float, color: str = "#ff8fa3") -> str:
    return (f'<ellipse cx="{x - dx:g}" cy="{y:g}" rx="7" ry="4.5" fill="{color}" opacity=".55"/>'
            f'<ellipse cx="{x + dx:g}" cy="{y:g}" rx="7" ry="4.5" fill="{color}" opacity=".55"/>')


def ant():
    # a round, friendly ant: big head, a small round body peeking below, two bobble antennae
    head, dark = "#e0674a", "#b94a33"
    svg = (
        f'<path d="M84 66 Q74 38 60 34 M116 66 Q126 38 140 34" stroke="{dark}" stroke-width="6" fill="none" '
        'stroke-linecap="round"/>'
        f'<circle cx="58" cy="33" r="9" fill="{head}"/><circle cx="142" cy="33" r="9" fill="{head}"/>'
        f'<ellipse cx="100" cy="162" rx="34" ry="20" fill="{dark}"/>'
        f'<circle cx="100" cy="104" r="46" fill="{head}"/>'
        '<ellipse cx="86" cy="80" rx="14" ry="8" fill="#fff" opacity=".18"/>'
        + _eyes(100, 100, 17, 7) + _cheeks(100, 116, 27) + _smile(100, 118, 8)
    )
    return svg, {"head": (100, 62, 80), "eyes": (100, 100, 17), "hand": (152, 140)}


def beaver():
    # chestnut, small low ears, whiskers, buck teeth, and a big criss-crossed paddle tail behind
    fur, tail = "#b5652e", "#5a3a22"
    svg = (
        f'<g transform="rotate(-28 52 150)"><ellipse cx="52" cy="150" rx="20" ry="36" fill="{tail}"/>'
        '<path d="M40 128 L64 140 M36 144 L68 152 M38 160 L66 168 M48 120 L44 182 M58 122 L56 182" '
        'stroke="#3d2716" stroke-width="2"/></g>'
        f'<ellipse cx="104" cy="156" rx="38" ry="24" fill="{fur}"/>'
        f'<circle cx="64" cy="84" r="9" fill="{fur}"/><circle cx="136" cy="84" r="9" fill="{fur}"/>'
        '<circle cx="64" cy="84" r="4" fill="#7a3f17"/><circle cx="136" cy="84" r="4" fill="#7a3f17"/>'
        f'<ellipse cx="100" cy="106" rx="42" ry="40" fill="{fur}"/>'
        '<ellipse cx="100" cy="124" rx="26" ry="18" fill="#f0d2a8"/>'
        + _eyes(100, 98, 16) +
        '<ellipse cx="100" cy="114" rx="8" ry="5.5" fill="#2a1a10"/>'
        '<path d="M76 118 h-16 M76 124 h-14 M124 118 h16 M124 124 h14" stroke="#2a1a10" stroke-width="1.5" '
        'stroke-linecap="round"/>'
        '<rect x="92" y="123" width="7.5" height="14" rx="1.5" fill="#fffaf0" stroke="#2a1a10" stroke-width="1.5"/>'
        '<rect x="100.5" y="123" width="7.5" height="14" rx="1.5" fill="#fffaf0" stroke="#2a1a10" stroke-width="1.5"/>'
    )
    return svg, {"head": (100, 68, 72), "eyes": (100, 98, 16), "hand": (152, 142)}


def bee():
    svg = (
        '<ellipse cx="68" cy="70" rx="24" ry="15" fill="#ffffffcc" transform="rotate(-30 68 70)"/>'
        '<ellipse cx="132" cy="70" rx="24" ry="15" fill="#ffffffcc" transform="rotate(30 132 70)"/>'
        f'<path d="M86 74 q-6 -18 -16 -20 M114 74 q6 -18 16 -20" stroke="{LINE}" stroke-width="3" fill="none" '
        'stroke-linecap="round"/>'
        f'<circle cx="70" cy="54" r="4.5" fill="{LINE}"/><circle cx="130" cy="54" r="4.5" fill="{LINE}"/>'
        '<ellipse cx="100" cy="118" rx="46" ry="48" fill="#ffd23f"/>'
        f'<path d="M58 126 Q100 136 142 126 L140 140 Q100 150 60 140 Z M66 152 Q100 162 134 152 L126 164 '
        f'Q100 172 74 164 Z" fill="{LINE}"/>'
        + _eyes(100, 102, 15, 6) + _smile(100, 113, 8)
    )
    return svg, {"head": (100, 74, 70), "eyes": (100, 102, 15), "hand": (150, 128)}


def elephant():
    grey, ear = "#9aa4bd", "#b9c1d6"
    svg = (
        f'<ellipse cx="54" cy="96" rx="32" ry="40" fill="{ear}"/><ellipse cx="146" cy="96" rx="32" ry="40" fill="{ear}"/>'
        '<ellipse cx="54" cy="98" rx="20" ry="28" fill="#e7b8c8"/><ellipse cx="146" cy="98" rx="20" ry="28" fill="#e7b8c8"/>'
        f'<circle cx="100" cy="96" r="40" fill="{grey}"/>'
        f'<path d="M90 110 Q88 150 98 166 Q104 176 116 168" stroke="{grey}" stroke-width="18" fill="none" '
        'stroke-linecap="round"/>'
        '<path d="M84 122 q-10 10 -16 6 M116 122 q10 10 16 6" stroke="#fffaf0" stroke-width="6" fill="none" '
        'stroke-linecap="round"/>'
        + _eyes(100, 88, 18)
    )
    return svg, {"head": (100, 56, 68), "eyes": (100, 88, 18), "hand": (156, 146)}


def woodpecker():
    # round head with a bright red cap, a white face, and a short sturdy beak
    ink, red, white = "#2b2d42", "#e5383b", "#f8f4e3"
    svg = (
        f'<ellipse cx="100" cy="162" rx="34" ry="20" fill="{ink}"/>'
        f'<ellipse cx="100" cy="166" rx="18" ry="14" fill="{white}"/>'
        '<path d="M88 176 v8 M112 176 v8" stroke="#f2a541" stroke-width="4" stroke-linecap="round"/>'
        f'<circle cx="100" cy="102" r="46" fill="{ink}"/>'
        f'<path d="M56 92 A46 46 0 0 1 144 92 Q100 76 56 92 Z" fill="{red}"/>'
        f'<path d="M112 60 q14 -12 26 -6 q-10 4 -14 14 z" fill="{red}"/>'
        f'<ellipse cx="100" cy="114" rx="34" ry="26" fill="{white}"/>'
        + _eyes(100, 104, 16, 6.5, "#111") + _cheeks(100, 118, 25) +
        '<path d="M92 116 L108 116 L100 138 Z" fill="#c9c3d6" stroke="#5c5470" stroke-width="2" '
        'stroke-linejoin="round"/>'
    )
    return svg, {"head": (100, 62, 80), "eyes": (100, 104, 16), "hand": (150, 140)}


def bear():
    # a polar bear: white fur with a soft blue-grey outline (so it shows on the pale skies), small round ears
    fur, shade, edge, ink = "#fbfbf8", "#e3e9f0", "#a9b6c6", "#1d2330"
    svg = (
        f'<ellipse cx="100" cy="160" rx="52" ry="28" fill="{fur}" stroke="{edge}" stroke-width="3"/>'
        f'<ellipse cx="100" cy="166" rx="26" ry="16" fill="{shade}"/>'
        f'<circle cx="62" cy="64" r="15" fill="{fur}" stroke="{edge}" stroke-width="3"/>'
        f'<circle cx="138" cy="64" r="15" fill="{fur}" stroke="{edge}" stroke-width="3"/>'
        f'<circle cx="62" cy="64" r="7" fill="{shade}"/><circle cx="138" cy="64" r="7" fill="{shade}"/>'
        f'<circle cx="100" cy="102" r="47" fill="{fur}" stroke="{edge}" stroke-width="3"/>'
        f'<ellipse cx="100" cy="120" rx="23" ry="17" fill="{shade}"/>'
        + _eyes(100, 94, 18, 6, ink) + _cheeks(100, 112, 28) +
        f'<path d="M91 110 Q100 103 109 110 Q100 120 91 110 Z" fill="{ink}"/>' + _smile(100, 124, 6, ink)
    )
    return svg, {"head": (100, 58, 84), "eyes": (100, 94, 18), "hand": (152, 140)}


def squirrel():
    # a grey-brown squirrel: a huge curled tail behind, tufted ears, a pale face and belly
    fur, tail, pale = "#9c6b4e", "#7d5139", "#f3dcc4"
    svg = (
        f'<path d="M70 168 C20 168 14 110 40 82 C58 62 82 70 74 92 C66 112 46 112 52 136 C56 152 72 156 80 150 Z" '
        f'fill="{tail}"/>'
        '<path d="M44 90 C56 76 70 80 66 94" stroke="#a8795c" stroke-width="5" fill="none" stroke-linecap="round"/>'
        f'<ellipse cx="108" cy="160" rx="32" ry="22" fill="{fur}"/>'
        f'<ellipse cx="108" cy="164" rx="18" ry="15" fill="{pale}"/>'
        f'<path d="M80 72 L86 46 L100 66 Z M136 72 L130 46 L116 66 Z" fill="{fur}"/>'
        '<path d="M86 46 l-3 -8 M130 46 l3 -8" stroke="#7d5139" stroke-width="4" stroke-linecap="round"/>'
        f'<circle cx="108" cy="102" r="40" fill="{fur}"/>'
        f'<ellipse cx="108" cy="118" rx="24" ry="18" fill="{pale}"/>'
        + _eyes(108, 98, 15, 6.5) + _cheeks(108, 116, 24) +
        '<ellipse cx="108" cy="112" rx="5" ry="3.5" fill="#3a2418"/>' + _smile(108, 120, 5, "#3a2418")
    )
    return svg, {"head": (108, 66, 70), "eyes": (108, 98, 15), "hand": (156, 140)}


def cat():
    # the hidden one: a blue-grey cat with forehead stripes, pink ears, whiskers and a curling tail
    fur, dark, pink = "#8d99ae", "#5c677d", "#f4a6b8"
    svg = (
        f'<path d="M140 168 C176 168 178 128 160 120" stroke="{fur}" stroke-width="12" fill="none" '
        'stroke-linecap="round"/>'
        f'<ellipse cx="100" cy="160" rx="38" ry="24" fill="{fur}"/>'
        '<ellipse cx="100" cy="166" rx="20" ry="15" fill="#e9ecf2"/>'
        f'<path d="M60 92 L62 44 L96 66 Z M140 92 L138 44 L104 66 Z" fill="{fur}"/>'
        f'<path d="M68 76 L69 56 L86 68 Z M132 76 L131 56 L114 68 Z" fill="{pink}"/>'
        f'<circle cx="100" cy="104" r="44" fill="{fur}"/>'
        f'<path d="M90 64 l2 14 M100 62 v16 M110 64 l-2 14" stroke="{dark}" stroke-width="4" stroke-linecap="round"/>'
        + _eyes(100, 100, 17, 7) + _cheeks(100, 118, 28) +
        f'<path d="M95 112 L105 112 L100 118 Z" fill="{pink}"/>'
        f'<path d="M100 118 q-5 7 -10 3 M100 118 q5 7 10 3" stroke="{LINE}" stroke-width="2.5" fill="none" '
        'stroke-linecap="round"/>'
        f'<path d="M78 112 h-22 M78 119 l-20 4 M122 112 h22 M122 119 l20 4" stroke="{LINE}" stroke-width="1.5" '
        'stroke-linecap="round"/>'
    )
    return svg, {"head": (100, 62, 80), "eyes": (100, 100, 17), "hand": (152, 140)}


def octopus():
    # a plush-toy octopus: a big round purple head with four short rounded feet tucked underneath
    body, light = "#a984f0", "#c9b2ff"
    feet = "".join(
        f'<g transform="rotate({angle} {x} 150)"><ellipse cx="{x}" cy="150" rx="11" ry="17" fill="{body}"/>'
        f'<circle cx="{x}" cy="158" r="3" fill="{light}"/></g>'
        for x, angle in ((68, 28), (88, 10), (112, -10), (132, -28)))
    svg = (
        feet +
        f'<circle cx="100" cy="100" r="48" fill="{body}"/>'
        f'<circle cx="74" cy="76" r="7" fill="{light}"/><circle cx="126" cy="70" r="5" fill="{light}"/>'
        f'<circle cx="134" cy="88" r="3.5" fill="{light}"/>'
        + _eyes(100, 104, 17, 7, "#2a0f3c") + _cheeks(100, 120, 27, "#ff8fb8") + _smile(100, 120, 8, "#2a0f3c")
    )
    return svg, {"head": (100, 56, 80), "eyes": (100, 104, 17), "hand": (160, 142)}


def hatchling():
    svg = (
        '<circle cx="100" cy="96" r="36" fill="#ffd84d"/>'
        '<path d="M96 60 q4 -12 10 -8 q-2 6 -6 10 z" fill="#f2b705"/>'
        + _eyes(100, 92, 13, 5.5) +
        '<path d="M92 104 L108 104 L100 114 Z" fill="#f28c28"/>'
        '<path d="M56 112 L68 100 L80 114 L92 100 L104 114 L116 100 L128 114 L140 100 L148 112 Q150 170 100 172 '
        'Q50 170 56 112 Z" fill="#fffaf0" stroke="#d9cfb8" stroke-width="2"/>'
        '<path d="M74 140 l8 -6 M120 150 l8 -4" stroke="#d9cfb8" stroke-width="2" stroke-linecap="round"/>'
    )
    return svg, {"head": (100, 60, 64), "eyes": (100, 92, 13), "hand": (150, 128)}


ANIMAL_FUNCS = {"ant": ant, "beaver": beaver, "bee": bee, "elephant": elephant, "woodpecker": woodpecker,
                "bear": bear, "squirrel": squirrel, "octopus": octopus, "hatchling": hatchling,
                "cat": cat}


# ---------- gear: each takes the anchors and returns svg ----------

def hardhat(a):
    x, y, w = a["head"]
    h = w * .42
    return (f'<path d="M{x - w / 2 + 6:g} {y + 4:g} Q{x - w / 2 + 6:g} {y - h:g} {x:g} {y - h:g} '
            f'Q{x + w / 2 - 6:g} {y - h:g} {x + w / 2 - 6:g} {y + 4:g} Z" fill="#ffd23f" stroke="#8a6400" stroke-width="2"/>'
            f'<rect x="{x - w / 2 - 4:g}" y="{y:g}" width="{w + 8:g}" height="8" rx="4" fill="#ffd23f" '
            f'stroke="#8a6400" stroke-width="2"/>'
            f'<rect x="{x - 4:g}" y="{y - h:g}" width="8" height="{h:g}" fill="#f0b800"/>')


def glasses(a):
    x, y, dx = a["eyes"]
    r = max(9, dx * .72)
    return (f'<circle cx="{x - dx:g}" cy="{y:g}" r="{r:g}" fill="#ffffff33" stroke="{LINE}" stroke-width="3"/>'
            f'<circle cx="{x + dx:g}" cy="{y:g}" r="{r:g}" fill="#ffffff33" stroke="{LINE}" stroke-width="3"/>'
            f'<path d="M{x - dx + r:g} {y:g} H{x + dx - r:g}" stroke="{LINE}" stroke-width="3"/>')


def _held(a, inner: str, angle: float = -20) -> str:
    x, y = a["hand"]
    return f'<g transform="translate({x:g} {y:g}) rotate({angle:g})">{inner}</g>'


def net(a):
    return _held(a, '<path d="M0 30 L0 -70" stroke="#8a5a2b" stroke-width="5" stroke-linecap="round"/>'
                    f'<circle cx="0" cy="-88" r="20" fill="#ffffff55" stroke="{LINE}" stroke-width="3.5"/>'
                    f'<path d="M-16 -94 H16 M-18 -84 H18 M-12 -102 H12 M-8 -78 V-104 M0 -68 V-108 M8 -72 V-104" '
                    f'stroke="{LINE}" stroke-opacity=".45" stroke-width="1.5"/>', 10)


def wrench(a):
    return _held(a, f'<rect x="-5" y="-50" width="10" height="66" rx="5" fill="#c9c3d6" stroke="{LINE}" stroke-width="2"/>'
                    f'<path d="M-14 -58 a16 16 0 1 0 28 0 l-6 10 h-16 z" fill="#c9c3d6" stroke="{LINE}" '
                    'stroke-width="2"/>', 25)


def magnifier(a):
    return _held(a, f'<rect x="-5" y="-30" width="10" height="44" rx="5" fill="#7a4e2c" stroke="{LINE}" stroke-width="2"/>'
                    f'<circle cx="0" cy="-50" r="20" fill="#d6f1ff" fill-opacity=".7" stroke="{LINE}" '
                    'stroke-width="5"/><path d="M-8 -58 q4 -6 10 -6" stroke="#fff" stroke-width="3" fill="none" '
                    'stroke-linecap="round"/>', 20)


def paintbrush(a):
    return _held(a, f'<rect x="-4" y="-40" width="8" height="54" rx="4" fill="#e5383b" stroke="{LINE}" stroke-width="2"/>'
                    f'<rect x="-6" y="-52" width="12" height="14" fill="#c9c3d6" stroke="{LINE}" stroke-width="2"/>'
                    f'<path d="M-7 -52 Q-8 -72 0 -82 Q8 -72 7 -52 Z" fill="#3a86ff" stroke="{LINE}" stroke-width="2"/>',
                 15)


def compass(a):
    x, y = a["hand"]
    return (f'<g transform="translate({x:g} {y - 18:g})">'
            f'<circle r="20" fill="#f2c14e" stroke="{LINE}" stroke-width="2.5"/>'
            f'<circle r="15" fill="#fffaf0" stroke="{LINE}" stroke-width="1.5"/>'
            '<path d="M0 -12 L4 0 L0 12 L-4 0 Z" fill="#e5383b"/><path d="M0 0 L4 0 L0 12 L-4 0 Z" fill="#6c757d"/>'
            f'<circle r="2" fill="{LINE}"/></g>')


def pencil(a):
    x, y, w = a["head"]
    px, py = x + w / 2 - 4, y + 10
    return (f'<g transform="translate({px:g} {py:g}) rotate(-35)">'
            f'<rect x="-6" y="-34" width="12" height="52" fill="#ffd23f" stroke="{LINE}" stroke-width="2"/>'
            f'<rect x="-6" y="-42" width="12" height="9" fill="#ff8fb8" stroke="{LINE}" stroke-width="2"/>'
            f'<path d="M-6 18 L0 32 L6 18 Z" fill="#f1d6a8" stroke="{LINE}" stroke-width="2"/>'
            f'<path d="M-2 27 L0 32 L2 27 Z" fill="{LINE}"/></g>')


def clipboard(a):
    x, y = a["hand"]
    return (f'<g transform="translate({x - 4:g} {y - 46:g}) rotate(8)">'
            f'<rect x="-20" y="0" width="40" height="52" rx="4" fill="#a0703f" stroke="{LINE}" stroke-width="2"/>'
            '<rect x="-15" y="7" width="30" height="40" fill="#fffaf0"/>'
            f'<rect x="-8" y="-4" width="16" height="9" rx="2" fill="#c9c3d6" stroke="{LINE}" stroke-width="1.5"/>'
            '<rect x="-11" y="31" width="5" height="12" fill="#3a86ff"/><rect x="-3" y="23" width="5" height="20" '
            'fill="#2bb39a"/><rect x="5" y="15" width="5" height="28" fill="#e5383b"/></g>')


def multitool(a):
    return _held(a, f'<rect x="-7" y="-26" width="14" height="40" rx="6" fill="#e5383b" stroke="{LINE}" stroke-width="2"/>'
                    '<path d="M-3 -16 h6 M-3 -6 h6" stroke="#fff" stroke-width="2.5" stroke-linecap="round"/>'
                    f'<path d="M-5 -26 L-7 -58 L3 -26 Z" fill="#dee2e6" stroke="{LINE}" stroke-width="2"/>'
                    f'<path d="M3 -26 L14 -46 L16 -42 L7 -26 Z" fill="#dee2e6" stroke="{LINE}" stroke-width="2"/>', 20)


GEAR_FUNCS = {"hardhat": hardhat, "net": net, "glasses": glasses, "wrench": wrench, "magnifier": magnifier,
              "paintbrush": paintbrush, "compass": compass, "pencil": pencil, "clipboard": clipboard,
              "multitool": multitool}

ANIMALS = tuple(ANIMAL_FUNCS)
GEARS = tuple(GEAR_FUNCS)


def figure(animal: str, gear: str, title: str) -> str:
    """One self-contained <svg> of the animal wearing or holding its gear, titled for screen readers."""
    if animal not in ANIMAL_FUNCS:
        raise ValueError(f"unknown animal: {animal}")
    if gear not in GEAR_FUNCS:
        raise ValueError(f"unknown gear: {gear}")
    body, anchors = ANIMAL_FUNCS[animal]()
    return (f'<svg viewBox="{VIEWBOX}" role="img" class="figure"><title>{html.escape(title)}</title>'
            f'{body}{GEAR_FUNCS[gear](anchors)}</svg>')
