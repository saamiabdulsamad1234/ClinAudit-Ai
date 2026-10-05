from fastapi.testclient import TestClient

from clinaudit.api import create_app
from clinaudit.config import Settings


def client(**kw) -> TestClient:
    return TestClient(create_app(Settings(_env_file=None, **kw)))


BODY = {"source": "Creatinine 1.4 mg/dL. Denies chest pain.", "note": "Creatinine 4.1. Denies chest pain."}


def test_health_ready_ui_metrics():
    c = client()
    assert c.get("/health").json()["status"] == "ok"
    assert c.get("/ready").json()["default_backend"] == "rules"
    assert "ClinAudit" in c.get("/").text
    c.post("/v1/audit", json=BODY)
    assert "clinaudit_requests_total" in c.get("/metrics").text


def test_audit_roundtrip():
    r = client().post("/v1/audit", json=BODY)
    assert r.status_code == 200
    data = r.json()
    assert [x["label"] for x in data["claims"]] == ["CONTRADICTED", "SUPPORTED"]
    assert r.headers["X-Request-ID"]


def test_validation_errors():
    c = client()
    assert c.post("/v1/audit", json={"source": "x"}).status_code == 422
    assert c.post("/v1/audit", json={**BODY, "claims": ["a"]}).status_code == 422
    assert c.post("/v1/audit", json={**BODY, "backend": "magic"}).status_code == 400


def test_llm_backend_without_key_is_503():
    assert client().post("/v1/audit", json={**BODY, "backend": "llm"}).status_code == 503


def test_api_key_enforced():
    c = client(api_keys=["s3cret"])
    assert c.post("/v1/audit", json=BODY).status_code == 401
    assert c.post("/v1/audit", json=BODY, headers={"X-API-Key": "nope"}).status_code == 401
    assert c.post("/v1/audit", json=BODY, headers={"X-API-Key": "s3cret"}).status_code == 200
    assert c.get("/health").status_code == 200


def test_too_large():
    c = client(max_note_chars=5)
    assert c.post("/v1/audit", json=BODY).status_code == 413
