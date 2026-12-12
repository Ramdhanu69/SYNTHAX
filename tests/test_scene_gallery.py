"""``scripts/scene_gallery.py``: the page parses, holds N figures and refers to nothing outside."""

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import scene_gallery  # noqa: E402


@pytest.mark.parametrize("generator", scene_gallery.GENERATORS)
def test_the_sheet_has_one_captioned_figure_per_seed(tmp_path, generator):
    out = tmp_path / "sheet.html"
    assert scene_gallery.main([generator, "--count", "3", "--traffic-level", "2", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    root = ET.fromstring(text)
    figures = root.findall("./body/main/figure")
    assert len(figures) == 3
    assert all(f.find("svg") is not None for f in figures)
    for seed, fig in zip((40000, 40001, 40002), figures):
        caption = fig.find("figcaption").text
        assert caption.startswith(f"seed {seed}") and re.search(r"hash [0-9a-f]{12}$", caption)
        assert ("traffic level 2" in caption) == (generator == "junction")
    assert "http:" not in text and "https:" not in text and "href" not in text and "url(" not in text


def test_a_silly_count_is_refused():
    with pytest.raises(SystemExit) as stopped:
        scene_gallery.main(["junction", "--count", "0"])
    assert stopped.value.code == 2
