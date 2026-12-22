import io
import logging

from conftest import ask, make_box, upload

SECRET = "sk-very-secret-value-123"


def test_keys_never_appear_in_responses_or_logs(client, caplog):
    caplog.set_level(logging.DEBUG)
    box = make_box(client, "A")
    upload(client, box, "a.md", "hello")
    headers = {"X-Provider-Key": SECRET, "X-Gemini-Key": SECRET}
    failed = ask(client, box, "hello", model="boom", headers=headers)
    assert failed["errors"] == ["Fake: rejected key [key]"]
    assert SECRET not in failed["raw"]
    assert SECRET not in caplog.text


def test_gemini_key_from_header_beats_env(client, embedder):
    box = make_box(client, "A")
    upload(client, box, "a.md", "hello")
    ask(client, box, "hello", headers={"X-Gemini-Key": "from-header"})
    assert embedder.keys[-1] == "from-header"


def test_models_need_a_key(client):
    assert client.post("/api/models", json={"provider": "fake"}).status_code == 400
    ok = client.post("/api/models", json={"provider": "fake"}, headers={"X-Provider-Key": "k"})
    assert ok.json() == {"models": ["a-model", "b-model"]}
    assert client.post("/api/models", json={"provider": "nope"}).status_code == 404


def test_config_never_returns_the_env_key(settings, embedder):
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from rag.api import create_app

    app = create_app(replace(settings, gemini_api_key=SECRET), lambda *a: embedder)
    body = TestClient(app).get("/api/config")
    assert body.json()["has_env_gemini_key"] is True
    assert SECRET not in body.text
    assert {p["id"] for p in body.json()["providers"]} == {"gemini", "openai", "anthropic", "ollama"}


def test_other_websites_are_refused(client):
    assert client.post("/api/boxes", json={"name": "x"}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/boxes", headers={"Host": "evil.example"}).status_code == 400
    assert client.get("/api/boxes", headers={"Origin": "http://localhost:5173"}).status_code == 200


def test_upload_limit(client):
    box = make_box(client, "A")
    response = client.post(
        f"/api/boxes/{box}/documents", files={"file": ("big.txt", io.BytesIO(b"a" * 100_001))}
    )
    assert response.status_code == 413


def test_empty_box_does_not_call_the_model(client):
    result = ask(client, make_box(client, "A"), "anything", model="boom", headers={"X-Provider-Key": "k"})
    assert "no documents" in result["answer"] and not result["errors"]


def test_health_reports_box_count(client):
    assert client.get("/api/health").json() == {"status": "ok", "boxes": 0}
    make_box(client, "Company A")
    assert client.get("/api/health").json() == {"status": "ok", "boxes": 1}


def test_retrieve_returns_context_sources_and_scores(client):
    box = make_box(client, "Company A")
    upload(client, box, "policy.md", "Customers can return eligible products within 7 days.")
    resp = client.post(
        "/api/retrieve",
        json={"company_id": box, "query": "return policy", "language": "en", "top_k": 3},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert "7 days" in data["context"]
    assert data["sources"] == ["policy.md"]
    assert len(data["scores"]) == 1


def test_retrieve_isolated_per_company(client):
    box_a = make_box(client, "Company A")
    box_b = make_box(client, "Company B")
    upload(client, box_a, "a.md", "Company A warranty is 12 months.")
    upload(client, box_b, "b.md", "Company B secret discount code is VIP99.")

    resp_a = client.post("/api/retrieve", json={"company_id": box_a, "query": "discount code"})
    assert resp_a.status_code == 200
    assert "VIP99" not in resp_a.json()["context"]
    assert resp_a.json()["sources"] == ["a.md"]


def test_retrieve_empty_box_and_validation(client):
    empty_box = make_box(client, "Empty")
    empty_resp = client.post("/api/retrieve", json={"company_id": empty_box, "query": "anything"})
    assert empty_resp.status_code == 200
    assert empty_resp.json() == {"success": True, "context": "", "sources": [], "scores": []}

    assert client.post("/api/retrieve", json={"company_id": "unknown-id", "query": "hi"}).status_code == 404
    assert client.post("/api/retrieve", json={"company_id": empty_box, "query": "   "}).status_code == 422


def test_system_prompt_enforces_conciseness_and_grounding():
    from rag.pipeline import SYSTEM_PROMPT

    assert "[1], [2]" in SYSTEM_PROMPT
    assert "1–2 short sentences" in SYSTEM_PROMPT
    assert "at most one short clarification" in SYSTEM_PROMPT
    assert "never assume a similar item matches" in SYSTEM_PROMPT
    assert "sources conflict" in SYSTEM_PROMPT
