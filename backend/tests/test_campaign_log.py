from app.services.marketing_manager import LOG_LIMIT, logged, note


def test_note_keeps_one_line_per_stage_change_and_records_errors():
    content: dict = {}
    note(content, "run", "started")
    note(content, "linkedin_post", "writing")
    note(content, "linkedin_post", "writing")  # a repeated progress callback
    note(content, "linkedin_post", "review")
    note(content, "linkedin_post", "failed", "Model timed out")
    steps = [(e["step"], e["stage"]) for e in content["log"]]
    assert steps == [("run", "started"), ("linkedin_post", "writing"), ("linkedin_post", "review"), ("linkedin_post", "failed")]
    assert content["log"][-1]["error"] == "Model timed out"
    assert all(e["at"] for e in content["log"])


def test_log_is_capped_and_wrapped_callback_still_reports_the_step():
    content: dict = {}
    seen = []
    record = logged(content, lambda name, payload: seen.append((name, payload)))
    for i in range(LOG_LIMIT + 25):
        record("one_pager", {"status": "running", "stage": f"stage {i}"})
    assert len(content["log"]) == LOG_LIMIT
    assert content["log"][-1]["stage"] == f"stage {LOG_LIMIT + 24}"
    assert len(seen) == LOG_LIMIT + 25 and seen[0] == ("one_pager", {"status": "running", "stage": "stage 0"})
