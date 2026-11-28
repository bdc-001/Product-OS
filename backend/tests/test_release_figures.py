"""Release-note figures are drawn (they were always dropped: the old renderer did not exist)."""

import pytest
from PIL import Image

from app.services import release_note
from app.services.release_figures import WIDTH, render_figure

FLOW = {"kind": "flow", "heading": "How the next number is picked", "caption": "Conceptual workflow.", "items": [
    {"lead": "Pool loaded", "text": "The campaign reads its pool of caller numbers."},
    {"lead": "Least recently used", "text": "The number used longest ago is chosen first."},
    {"lead": "Call placed", "text": "The call goes out."}]}
COMPARISON = {"kind": "comparison", "heading": "Two ways a host is registered", "caption": "Conceptual comparison.", "items": [
    {"lead": "Static client", "text": "An admin adds the client once."},
    {"lead": "Dynamic registration", "text": "The client registers itself."}]}


@pytest.mark.parametrize("figure", [FLOW, COMPARISON])
def test_both_figure_kinds_are_drawn(tmp_path, figure):
    out = tmp_path / "figure.png"
    size = render_figure(figure, out)
    with Image.open(out) as image:
        assert (image.width, image.height) == (size["width"], size["height"]) == (WIDTH, image.height)
        assert image.height > 200


def test_a_figure_needs_two_items(tmp_path):
    with pytest.raises(ValueError):
        render_figure({**FLOW, "items": FLOW["items"][:1]}, tmp_path / "one.png")


def test_prepare_images_keeps_the_figure(tmp_path, monkeypatch):
    monkeypatch.setattr(release_note, "to_stored", lambda path: str(path))
    note = {"sections": [{"heading": "📌 How it works", "items": [{"text": "x"}], "figure": FLOW}]}
    images = release_note.prepare_images(note, [], tmp_path)
    assert [(i["kind"], i["caption"]) for i in images] == [("figure", "Conceptual workflow.")]
    assert note["sections"][0]["figure"] == FLOW                       # no longer popped as "does not fit"
