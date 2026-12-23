import hashlib
import hmac
import time

from app.services.slack_service import verify_slack_signature
from app.services.telemetry_service import otlp_json_to_spans


def _make_otlp_payload(resources: list[tuple[str, list[dict]]]) -> dict:
    """resources: [(service_name, [{"spanId": ..., "parentSpanId": ...}])]"""
    return {
        "resourceSpans": [
            {
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": name}}]},
                "scopeSpans": [{"spans": spans}],
            }
            for name, spans in resources
        ]
    }


def test_otlp_parses_cross_service_dependency():
    payload = _make_otlp_payload(
        [
            ("APIGateway", [{"spanId": "a1", "parentSpanId": None}]),
            ("OrderService", [{"spanId": "b1", "parentSpanId": "a1"}]),
        ]
    )
    spans = otlp_json_to_spans(payload)
    order_span = next(s for s in spans if s["service_name"] == "OrderService")
    assert order_span["parent_service_name"] == "APIGateway"


def test_otlp_root_span_has_no_parent_service():
    payload = _make_otlp_payload([("APIGateway", [{"spanId": "a1", "parentSpanId": None}])])
    spans = otlp_json_to_spans(payload)
    assert spans[0]["parent_service_name"] is None


def test_otlp_ignores_span_without_span_id():
    payload = _make_otlp_payload([("APIGateway", [{"parentSpanId": None}])])
    assert otlp_json_to_spans(payload) == []


def test_otlp_defaults_to_unknown_service_without_resource_attribute():
    payload = {"resourceSpans": [{"resource": {}, "scopeSpans": [{"spans": [{"spanId": "x1"}]}]}]}
    spans = otlp_json_to_spans(payload)
    assert spans[0]["service_name"] == "unknown-service"


def test_slack_signature_valid():
    secret = "test-signing-secret"
    timestamp = str(int(time.time()))
    body = b"token=abc&text=hello"
    basestring = f"v0:{timestamp}:{body.decode()}"
    sig = "v0=" + hmac.new(secret.encode(), basestring.encode(), hashlib.sha256).hexdigest()

    assert verify_slack_signature(timestamp, body, sig, secret) is True


def test_slack_signature_rejects_wrong_secret():
    timestamp = str(int(time.time()))
    body = b"token=abc"
    basestring = f"v0:{timestamp}:{body.decode()}"
    sig = "v0=" + hmac.new(b"wrong-secret", basestring.encode(), hashlib.sha256).hexdigest()

    assert verify_slack_signature(timestamp, body, sig, "real-secret") is False


def test_slack_signature_rejects_stale_timestamp():
    secret = "test-signing-secret"
    old_timestamp = str(int(time.time()) - 3600)  # 1 hour old
    body = b"token=abc"
    basestring = f"v0:{old_timestamp}:{body.decode()}"
    sig = "v0=" + hmac.new(secret.encode(), basestring.encode(), hashlib.sha256).hexdigest()

    assert verify_slack_signature(old_timestamp, body, sig, secret) is False
