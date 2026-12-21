from conftest import ask, make_box, upload


def chunk_total(client) -> int:
    return client.get("/api/boxes").json()[0]["chunk_count"]


def test_unchanged_file_is_not_embedded_again(client, embedder):
    box = make_box(client, "A")
    first = upload(client, box, "a.md", "hello world")
    second = upload(client, box, "a.md", "hello world")
    assert first == second and embedder.document_calls == 1


def test_changed_file_replaces_its_old_chunks(client):
    box = make_box(client, "A")
    upload(client, box, "a.md", "old fact: zebra. " * 40)
    upload(client, box, "other.md", "unrelated giraffe")
    upload(client, box, "a.md", "new fact: walrus")
    assert chunk_total(client) == 2
    raw = ask(client, box, "fact zebra giraffe walrus")["raw"]
    assert "zebra" not in raw.split("event: delta")[0]
    assert "walrus" in raw and "giraffe" in raw


def test_failed_update_keeps_previous_version(client, embedder, settings):
    box = make_box(client, "A")
    upload(client, box, "a.md", "the password is heron")
    embedder.fail = True
    result = upload(client, box, "a.md", "the password is ibis")
    assert result["status"] == "error" and "previous version" in result["error"]
    assert "heron" in ask(client, box, "password")["answer"]
    assert (settings.storage_dir / "boxes" / box / "files" / "a.md").read_text() == "the password is heron"

    embedder.fail = False
    assert upload(client, box, "a.md", "the password is ibis")["status"] == "ready"
    assert "heron" not in ask(client, box, "password")["answer"]


def test_new_file_that_fails_can_be_retried(client, embedder):
    box = make_box(client, "A")
    embedder.fail = True
    assert upload(client, box, "a.md", "text")["status"] == "error"
    assert chunk_total(client) == 0
    embedder.fail = False
    assert upload(client, box, "a.md", "text")["status"] == "ready"
    assert chunk_total(client) == 1


def test_delete_document(client):
    box = make_box(client, "A")
    doc = upload(client, box, "a.md", "kestrel")
    assert client.delete(f"/api/boxes/{box}/documents/{doc['id']}").status_code == 204
    assert client.get(f"/api/boxes/{box}/documents").json() == []
    assert "kestrel" not in ask(client, box, "kestrel")["answer"]


def test_data_survives_a_restart(client, settings, embedder):
    from fastapi.testclient import TestClient

    from conftest import FakeProvider
    from rag.api import create_app

    box = make_box(client, "A")
    upload(client, box, "a.md", "persistent osprey")
    again = TestClient(create_app(settings, lambda *a: embedder, {"fake": FakeProvider()}))
    assert "osprey" in ask(again, box, "osprey")["answer"]


def test_csv_and_xlsx_upload_retrieve_and_isolation(client, embedder):
    import io
    import json
    from openpyxl import Workbook

    box_a = make_box(client, "CompanyA")
    box_b = make_box(client, "CompanyB")

    wb = Workbook()
    ws = wb.active
    ws.title = "Catalog"
    ws.append(["Product", "Price"])
    ws.append(["Widget Alpha", 500])
    buf = io.BytesIO()
    wb.save(buf)

    res_a = client.post(
        f"/api/boxes/{box_a}/documents",
        files={"file": ("catalog.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert res_a.status_code == 200 and res_a.json()["status"] == "ready"

    # Duplicate upload skips re-embedding
    calls_before = embedder.document_calls
    res_dup = client.post(
        f"/api/boxes/{box_a}/documents",
        files={"file": ("catalog.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert res_dup.status_code == 200 and embedder.document_calls == calls_before

    # Box B has its own CSV
    res_b = upload(client, box_b, "other.csv", "Name,Role\nSadia,Support\n")
    assert res_b["status"] == "ready"

    ret_a = client.post("/api/retrieve", json={"company_id": box_a, "query": "Widget Alpha", "top_k": 3})
    assert ret_a.status_code == 200
    body_a = ret_a.json()
    assert "Sheet: Catalog" in body_a["context"]
    assert "Widget Alpha" in body_a["context"]
    assert "Sadia" not in body_a["context"]
    assert body_a["sources"] == ["catalog.xlsx"]

    chat_a = ask(client, box_a, "Widget Alpha")
    sources_line = next(
        line for line in chat_a["raw"].splitlines() if line.startswith("data: ")
    )
    sources_payload = json.loads(sources_line.removeprefix("data: "))
    assert sources_payload[0]["sheet"] == "Catalog"
    assert sources_payload[0]["page"] is None
