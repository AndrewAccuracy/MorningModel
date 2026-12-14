from scripts.evaluate_editorial import evaluate


def test_evaluation_distinguishes_loss_stages_and_wrong_status():
    gold = {"events":[{"id":name,"event_pattern":name,"summary_pattern":name,"allowed_statuses":["claimed"]}
        for name in ["unseen","dropped","compressed","overstated","retained"]]}
    events = [
        {"subject":"dropped","selected":False},
        {"subject":"compressed","selected":True,"summary":"Generic research summary","status":"claimed"},
        {"subject":"overstated","selected":True,"summary":"overstated","status":"independently_verified"},
        {"subject":"retained","selected":True,"summary":"retained","status":"claimed"},
    ]
    report = evaluate({"events":events},gold)
    assert report["discovery_recall"] == .8
    assert report["publication_recall"] == .2
    assert report["missing_at_discovery"] == ["unseen"]
    assert report["lost_in_selection"] == ["dropped"]
    assert report["lost_in_writing"] == ["compressed"]
    assert report["incorrect_status"] == ["overstated"]


def test_empty_gold_has_no_measurable_recall():
    report = evaluate({"events":[]},{"events":[]})
    assert report["discovery_recall"] is None
    assert report["publication_recall"] is None
