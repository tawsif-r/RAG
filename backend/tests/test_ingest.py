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
