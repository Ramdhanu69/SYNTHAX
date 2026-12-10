"""Wording of the client that has to stay true to what the app does."""

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "synthax" / "server" / "static"


def test_nothing_tells_the_user_to_set_a_route():
    # The route is optional (it only steers the expert driver); a trained bot is never told it.
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    tile = re.search(r'id="tile-custom".*?class="tile-text">(.*?)</span>', html, re.S).group(1)
    assert tile == "Design your own map and watch a bot learn it."
    assert "drawn route" not in (STATIC / "js" / "journey.js").read_text(encoding="utf-8")
