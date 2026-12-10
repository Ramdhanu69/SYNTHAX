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


def test_a_tapped_button_does_not_keep_its_hover_border():
    # A touch or pen tap leaves :hover on the button until the next tap elsewhere; only a real pointer hovers.
    assert re.search(r"@media \(hover: hover\)\s*\{\s*button:hover\s*\{", CSS)
    assert not re.search(r"(?m)^button:hover", CSS)


def test_the_settings_selects_fit_the_longest_option_and_the_dialog_row():
    width = int(declarations("dialog select")["width"].removesuffix("px"))
    longest = 192 + 10 + 28  # px of "Auto (adjusts to this computer)" at 14 px, the select's padding and its arrow
    dialog = 420 - 2 * 20 - 2  # the dialog's content width
    assert longest <= width <= dialog - 88 - 8  # leaves the "Picture quality" label and the gap


def test_the_journey_buttons_share_one_size_and_no_margin():
    rule = declarations(".journey-card .buttons button")
    assert rule == {"margin": "0", "padding": "10px", "font-size": "15px"}


def test_the_car_status_line_stays_in_view_when_the_panel_is_short():
    rule = declarations("#plain-status")
    assert rule["position"] == "sticky" and rule["bottom"] == "0"
