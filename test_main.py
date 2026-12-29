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
