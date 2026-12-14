from conftest import ask, make_box, upload


def test_boxes_never_see_each_other(client):
    a, b = make_box(client, "Company A"), make_box(client, "Company B")
    upload(client, a, "a.md", "The launch code for Project Falcon is PELICAN.")
    upload(client, b, "b.md", "The cafeteria serves soup on Tuesdays.")

    from_b = ask(client, b, "What is the launch code for Project Falcon?")
    assert [s["filename"] for s in from_b["sources"]] == ["b.md"]
    assert "PELICAN" not in from_b["raw"]

    from_a = ask(client, a, "What is the launch code for Project Falcon?")
    assert "PELICAN" in from_a["answer"]


def test_same_file_name_in_two_boxes_stays_separate(client):
    a, b = make_box(client, "A"), make_box(client, "B")
    upload(client, a, "notes.md", "alpha secret")
    upload(client, b, "notes.md", "beta secret")
    assert "alpha" not in ask(client, b, "secret")["raw"]


def test_delete_box_leaves_nothing_behind(client, settings):
    a, b = make_box(client, "A"), make_box(client, "B")
    upload(client, a, "a.md", "alpha")
    upload(client, b, "b.md", "beta")
    assert client.delete(f"/api/boxes/{a}").status_code == 204
    assert [box["name"] for box in client.get("/api/boxes").json()] == ["B"]
    assert not (settings.storage_dir / "boxes" / a).exists()
    assert client.get(f"/api/boxes/{a}/documents").status_code == 404
    assert ask(client, b, "beta")["sources"]


def test_delete_empty_box(client):
    assert client.delete(f"/api/boxes/{make_box(client, 'Empty')}").status_code == 204


def test_names_are_unique_and_renamable(client):
    a = make_box(client, "Acme")
    assert client.post("/api/boxes", json={"name": "acme"}).status_code == 409
    assert client.post("/api/boxes", json={"name": "   "}).status_code == 422
    assert client.patch(f"/api/boxes/{a}", json={"name": "Globex"}).json()["name"] == "Globex"
