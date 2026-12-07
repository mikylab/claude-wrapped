"""The persona artwork (art.py): nine animals x ten pieces of gear as inline SVG."""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "wrapped" / "scripts"))

import art  # noqa: E402
import build_wrapped  # noqa: E402
import persona  # noqa: E402


class TestArt(unittest.TestCase):
    def test_every_animal_and_gear_the_persona_can_pick_is_drawn(self):
        picked = {a for a, _ in persona.ANIMALS.values()} | {persona.HATCHLING[0], persona.HATCHLING_TEAMMATE, persona.CAT[0]}
        self.assertEqual(set(art.ANIMALS), picked)
        self.assertEqual(set(art.GEARS), {gear for _, gear in persona.AREAS.values()})

    def test_every_combination_is_valid_svg(self):
        for animal in art.ANIMALS:
            for gear in art.GEARS:
                with self.subTest(animal=animal, gear=gear):
                    root = ET.fromstring(art.figure(animal, gear, f"{animal} with {gear}"))
                    self.assertTrue(root.tag.endswith("svg"))
                    self.assertEqual(root.get("role"), "img")

    def test_title_is_escaped(self):
        svg = art.figure("bee", "net", '<b>&"')
        self.assertIn("&lt;b&gt;&amp;", svg)
        self.assertNotIn("<b>", svg)

    def test_no_external_references(self):
        for animal in art.ANIMALS:
            for gear in art.GEARS:
                svg = art.figure(animal, gear, "x")
                for bad in ("href", "url(", "<image", "<script", "http"):
                    self.assertNotIn(bad, svg, (animal, gear, bad))

    def test_unknown_names_raise_valueerror(self):
        with self.assertRaises(ValueError):
            art.figure("dragon", "net", "x")
        with self.assertRaises(ValueError):
            art.figure("bee", "sword", "x")

    def test_sky_text_contrast(self):
        self.assertEqual(set(art.SKY), {"early", "day", "evening", "night"})
        for key, sky in art.SKY.items():
            with self.subTest(sky=key):
                self.assertGreaterEqual(build_wrapped.contrast(sky["ink"], sky["sky"]), 4.5)


if __name__ == "__main__":
    unittest.main()
