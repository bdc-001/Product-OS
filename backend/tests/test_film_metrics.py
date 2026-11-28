"""The film metrics report (scripts/film_metrics.py): readable text under its role's floor."""

from scripts import film_metrics


def test_small_text_holds_each_role_to_its_floor_once_at_its_first_time():
    report = {"frames": [
        {"t": 1.0, "boxes": [{"text": "Connect rate", "px": 26}, {"text": "The answer", "px": 90, "role": "headline"},
                             {"text": "grid", "px": 8, "texture": True}, {"text": "Ask in plain words", "px": 44, "role": "caption"}]},
        {"t": 1.5, "boxes": [{"text": "Connect  rate", "px": 14}, {"text": "31.0%", "px": 30}, {"text": "So you wait,", "px": 36, "role": "caption"}]},
    ]}
    out = film_metrics.small_text(report)
    assert out["small_text"] == 3
    assert out["small_text_at"] == [{"at": 1.0, "px": 26.0, "text": "Connect rate", "role": "ui"},
                                    {"at": 1.0, "px": 90.0, "text": "The answer", "role": "headline"},
                                    {"at": 1.5, "px": 36.0, "text": "So you wait,", "role": "caption"}]
    assert film_metrics.small_text({"frames": []}) == {"small_text": 0, "small_text_at": []}
    assert film_metrics.small_text(report, min_px=20)["small_text"] == 1   # one floor for everything when given
