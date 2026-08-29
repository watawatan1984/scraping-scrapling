from scrapling.parser import Selector

from scraper.extraction import extract_value
from scraper.models import FieldSpec


def test_extract_value_handles_css_text() -> None:
    selector = Selector("<div class='card'><span class='title'>Alpha</span></div>")
    assert extract_value(selector, FieldSpec(name="title", css=".title::text")) == "Alpha"


def test_adaptive_selector_recovers_from_changed_dom() -> None:
    canonical_url = "http://127.0.0.1:8768/items/1"
    selector = Selector(
        "<div class='card'><span id='p1'>$10</span></div>",
        adaptive=True,
        url=canonical_url,
    )
    saved = selector.css("#p1", adaptive=True, auto_save=True)
    assert saved.first.text == "$10"

    changed = Selector(
        "<div class='card'><span data-id='p1'>$10</span></div>",
        adaptive=True,
        url=canonical_url,
    )
    recovered = changed.css("#p1", adaptive=True)
    assert recovered.first.text == "$10"

