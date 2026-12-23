def compute_risk_score(dependent_count: int, incident_count: int) -> float:
    """Normalized 0.0-1.0 directional risk signal. Deliberately not a
    trained/ML score — see `api/v1/routers/impact.py` for the fuller
    rationale. Factored out here so `/impact/analyze` and the dashboard's
    high-risk-services list can never disagree on how a service's risk
    is computed.
    """
    raw = dependent_count * 1.0 + incident_count * 2.0
    return round(min(raw / 10.0, 1.0), 2)
