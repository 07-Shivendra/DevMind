from app.services.risk_scoring import compute_risk_score as _risk_score


def test_risk_score_zero_when_no_dependents_or_incidents():
    assert _risk_score(0, 0) == 0.0


def test_risk_score_increases_with_dependents():
    assert _risk_score(5, 0) > _risk_score(1, 0)


def test_risk_score_weighs_incidents_more_than_dependents():
    # 1 incident (weight 2) should score higher than 1 dependent (weight 1)
    assert _risk_score(0, 1) > _risk_score(1, 0)


def test_risk_score_caps_at_one():
    assert _risk_score(100, 100) == 1.0
