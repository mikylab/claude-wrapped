"""Write every persona animal with every piece of gear on one page, for reviewing the artwork.

  python examples/persona_gallery.py <out.html>
"""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "wrapped" / "scripts"))

import art  # noqa: E402
import persona  # noqa: E402

GEAR_NAME = {gear: noun for noun, gear in persona.AREAS.values()}


def page() -> str:
    skies = list(art.SKY.values())
    rows = []
    for r, animal in enumerate(art.ANIMALS):
        word = persona.STYLE_WORD.get(animal, "hidden")
        cells = "".join(
            f'<figure style="background:{skies[(r + c) % 4]["sky"]};color:{skies[(r + c) % 4]["ink"]}">'
            f'{art.figure(animal, gear, f"{animal} with {gear}")}'
            f'<figcaption>{html.escape(GEAR_NAME[gear])}</figcaption></figure>'
            for c, gear in enumerate(art.GEARS))
        rows.append(f'<h2>{html.escape(animal.title())} <small>"{html.escape(word)}"</small></h2>'
                    f'<div class="row">{cells}</div>')
    return f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Persona gallery</title><style>
body {{ margin: 0; padding: 24px; background: #e9e7f2; color: #1d1b26; font-family: system-ui, sans-serif; }}
h1 {{ margin: 0 0 4px; }} h2 {{ margin: 22px 0 8px; font-size: 18px; }} small {{ font-weight: 400; opacity: .7; }}
.row {{ display: grid; grid-template-columns: repeat(10, 160px); gap: 8px; }}
figure {{ margin: 0; border-radius: 10px; padding: 6px 6px 4px; }}
figure svg {{ width: 100%; display: block; }}
figcaption {{ font-size: 11px; text-align: center; }}
</style></head><body><h1>Persona gallery: {len(art.ANIMALS)} animals x {len(art.GEARS)} pieces of gear</h1>
<p>Each column is one area's gear; skies cycle so every animal is seen on light and dark backgrounds.</p>
{"".join(rows)}</body></html>'''


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python examples/persona_gallery.py <out.html>")
    Path(sys.argv[1]).write_text(page(), encoding="utf-8")
    print(f"gallery: {Path(sys.argv[1]).resolve().as_posix()}")
