"""Layout rules of ``style.css`` that no logic test reaches: read the rule, check the declaration."""

import re
from pathlib import Path

STYLE = Path(__file__).resolve().parents[1] / "src" / "synthax" / "server" / "static" / "style.css"
CSS = re.sub(r"/\*.*?\*/", "", STYLE.read_text(encoding="utf-8"), flags=re.S)


def declarations(selector: str) -> dict[str, str]:
    """The declarations of every rule whose selector list holds ``selector``, later ones winning."""
    out: dict[str, str] = {}
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS):
        if selector in [s.strip() for s in selectors.split(",")]:
            for part in body.split(";"):
                if ":" in part:
                    name, value = part.split(":", 1)
                    out[name.strip()] = value.strip()
    return out


def test_the_journey_buttons_share_one_size_and_no_margin():
    rule = declarations(".journey-card .buttons button")
    assert rule == {"margin": "0", "padding": "10px", "font-size": "15px"}


def test_the_car_status_line_stays_in_view_when_the_panel_is_short():
    rule = declarations("#plain-status")
    assert rule["position"] == "sticky" and rule["bottom"] == "0"
