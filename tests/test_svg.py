"""Tests for SVG adaptive dark-mode CSS injection."""

import unittest

from flowchart.svg import _cairo_rgb, style_svg
from flowchart.theme import BAND_COLOR, DARK_BAND_COLOR, DARK_PALETTE, LINE_PALETTE, PALETTE


class TestSvgStyling(unittest.TestCase):
    def test_cairo_rgb_conversion(self) -> None:
        self.assertEqual(_cairo_rgb("#ffffff"), "rgb(100%, 100%, 100%)")
        self.assertEqual(_cairo_rgb("#000000"), "rgb(0%, 0%, 0%)")
        self.assertEqual(_cairo_rgb("#b3d5e8"), "rgb(70.196078%, 83.529412%, 90.980392%)")

    def test_style_svg_injects_class_and_stylesheet_once(self) -> None:
        raw = '<?xml version="1.0"?>\n<svg width="10" height="10"><g><svg/></g></svg>\n'
        styled = style_svg(raw)

        self.assertEqual(styled.count('class="flowchart-chart"'), 1)
        self.assertIn('<svg width="10" height="10" class="flowchart-chart">\n<style>', styled)
        self.assertIn("@media (prefers-color-scheme: dark)", styled)
        for dark_hex in DARK_PALETTE.values():
            self.assertIn(dark_hex, styled)

    def test_custom_dark_fills_are_styled(self) -> None:
        styled = style_svg("<svg></svg>", {"#ffffe0": "#3a3a10"})
        selector = f'path[fill="{_cairo_rgb("#ffffe0")}"]'
        self.assertIn(f"{selector} {{ fill: #3a3a10; }}", styled)

    def test_page_background_follows_the_theme(self) -> None:
        styled = style_svg("<svg><g/></svg>")
        self.assertLess(styled.index('<rect class="flowchart-page"'), styled.index("<g/>"))
        self.assertIn(".flowchart-page { fill: #0e0e0e; }", styled)

    def test_lines_have_dark_colors(self) -> None:
        self.assertEqual(set(LINE_PALETTE), set(PALETTE))
        styled = style_svg("<svg></svg>")
        for light, dark in LINE_PALETTE.values():
            for attr in ("stroke", "fill"):
                self.assertIn(
                    f'path[{attr}="{_cairo_rgb(light)}"] {{ {attr}: {dark}; }}', styled
                )

    def test_bands_have_a_dark_color(self) -> None:
        styled = style_svg("<svg></svg>")
        for attr in ("stroke", "fill"):
            self.assertIn(
                f'path[{attr}="{_cairo_rgb(BAND_COLOR)}"] {{ {attr}: {DARK_BAND_COLOR}; }}',
                styled,
            )

    def test_input_without_svg_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "no <svg>"):
            style_svg("")


if __name__ == "__main__":
    unittest.main()
