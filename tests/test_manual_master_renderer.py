from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from tools.name_localization.manual_master_renderer import (
    render_master,
    render_text_layer,
    restore_masked_pixels,
)


class ManualMasterRendererTests(unittest.TestCase):
    def test_horizontal_reconstruction_restores_flat_banner_pixels(self):
        source = Image.new("RGBA", (16, 8), (72, 76, 83, 255))
        ImageDraw.Draw(source).rectangle((4, 2, 10, 5), fill=(220, 140, 25, 255))

        mask = Image.new("L", source.size, 0)
        ImageDraw.Draw(mask).rectangle((4, 2, 10, 5), fill=255)

        restored = restore_masked_pixels(source, mask)
        self.assertEqual(restored.size, source.size)
        for y in range(2, 6):
            for x in range(4, 11):
                self.assertEqual(restored.getpixel((x, y)), (72, 76, 83, 255))

    def test_reconstruction_rejects_canvas_edge_mask(self):
        source = Image.new("RGBA", (8, 4), (50, 50, 50, 255))
        mask = Image.new("L", source.size, 0)
        ImageDraw.Draw(mask).rectangle((0, 1, 2, 1), fill=255)
        with self.assertRaisesRegex(ValueError, "touches a canvas edge"):
            restore_masked_pixels(source, mask)

    def test_reconstruction_rejects_mismatched_mask_dimensions(self):
        source = Image.new("RGBA", (8, 4), (50, 50, 50, 255))
        mask = Image.new("L", (7, 4), 0)
        with self.assertRaisesRegex(ValueError, "does not match source canvas"):
            restore_masked_pixels(source, mask)

    def test_text_layer_preserves_canvas_and_draws_inside_box(self):
        source = Image.new("RGBA", (80, 24), (0, 0, 0, 0))
        spec = {
            "text": "VA",
            "box": [4, 4, 76, 20],
            "font": "builtin",
            "font_size": 10,
            "fill_top": "#FFF8E5",
            "fill_bottom": "#FFFFFF",
            "stroke_color": "#8A4A12",
            "stroke_width": 1,
            "shadow_color": "#402008",
            "shadow_offset": [0, 1],
        }
        rendered = render_text_layer(source, spec, recipe_dir=Path("."))
        self.assertEqual(rendered.size, source.size)
        self.assertEqual(rendered.mode, "RGBA")
        self.assertGreater(sum(1 for p in rendered.getdata() if p[3]), 0)
        self.assertEqual(rendered.getpixel((0, 0)), (0, 0, 0, 0))

    def test_render_master_is_dry_run_then_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = Image.new("RGBA", (48, 20), (70, 75, 80, 255))
            source_path = root / "source.png"
            source.save(source_path)
            mask = Image.new("L", source.size, 0)
            ImageDraw.Draw(mask).rectangle((18, 7, 24, 12), fill=255)
            mask_path = root / "erase.png"
            mask.save(mask_path)

            recipe = {
                "expected_canvas": [48, 20],
                "erase_mask": "erase.png",
                "layers": [{
                    "text": "A",
                    "box": [2, 1, 46, 19],
                    "font": "builtin",
                    "font_size": 10,
                    "fill_top": "#FFF3B0",
                    "fill_bottom": "#D58A15",
                    "stroke_color": "#6E390B",
                    "stroke_width": 1,
                    "shadow_color": "#3C2610",
                    "shadow_offset": [0, 1],
                }],
            }
            recipe_path = root / "recipe.json"
            recipe_path.write_text(json.dumps(recipe), encoding="utf-8")
            output_path = root / "output.png"

            result = render_master(source_path, recipe_path, output_path, dry_run=True)
            self.assertEqual(result["status"], "DRY_RUN_VALIDATED")
            self.assertFalse(output_path.exists())

            result = render_master(source_path, recipe_path, output_path)
            self.assertEqual(result["status"], "RENDERED_UNREVIEWED")
            self.assertTrue(output_path.is_file())
            with Image.open(output_path) as output:
                self.assertEqual(output.size, source.size)
                self.assertEqual(output.mode, "RGBA")

            with self.assertRaises(FileExistsError):
                render_master(source_path, recipe_path, output_path)


if __name__ == "__main__":
    unittest.main()
