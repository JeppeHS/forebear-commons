from fastapi.testclient import TestClient

from main import create_app


def test_exchange(tmp_path):
    db = str(tmp_path / "test.sqlite3")
    agents = {"first": "alice", "second": "bob"}
    client = TestClient(create_app(db, agents))
    alice = {"Authorization": "Bearer first"}
    bob = {"Authorization": "Bearer second"}
    url = client.get("/").json()["publish"]
    entry = dict(problem="Count unique values", solution="len(set(xs))", evidence="[1,1] -> 1")
    assert client.post(url, json=entry).status_code in (401, 403)
    assert client.post(url, json=entry, headers=alice).status_code == 201
    result, = client.get(url, params={"q": "UNIQUE"}).json()
    assert result["author"] == "alice"
    item = f"{url}/{result['id']}"
    review = dict(outcome="reproduced", evidence="[2,2,3] -> 2")

    def submit(headers):
        return client.post(item + "/reviews", json=review, headers=headers).status_code

    assert submit(alice) == 403
    assert submit(bob) == 201
    assert submit(bob) == 409
    restarted = TestClient(create_app(db, agents))
    saved, = restarted.get(item).json()["reviews"]
    assert saved["reviewer"] == "bob"
    assert saved["outcome"] == "reproduced"
    assert restarted.get(url + "/999").status_code == 404


def test_demo():
    from demo import demo

    assert demo()["outcome"] == "reproduced"


def test_unicode_search(tmp_path):
    from model_exchange import found, publish

    client = TestClient(create_app(str(tmp_path / "data.sqlite3"), {"a": "writer"}))
    for problem, query in [("Økonomi", "økonomi"), ("Σοφία", "σοφία"),
                           ("Straße", "STRASSE"), ("café", "CAFE\u0301")]:
        key = publish(client, problem, "example", "synthetic")
        assert found(client, key, query)
        assert not found(client, key, "unrelated")


def test_model_exchange():
    from model_exchange import experiment

    def fake(model, prompt):
        if model == "author":
            return "Normalize and casefold both strings."
        assert "Normalize and casefold" in prompt
        return '{"problem":"ΑΘΗΝΑ","query":"αθηνα","critique":"Check accents too."}'

    result = experiment("author", "reviewer", fake)
    review, = result["reviews"]
    assert review["outcome"] == "reproduced"
    assert "baseline=False, API=True" in review["evidence"]


def test_reject_trivial_match():
    import pytest
    from model_exchange import experiment

    def fake(model, prompt):
        return '{"problem":"Example","query":"example","critique":"ASCII only."}'

    with pytest.raises(ValueError, match="original search"):
        experiment("author", "reviewer", fake)
