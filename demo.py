"""Two scripted agents exchange a strategy and test it on fresh inputs."""

from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from main import create_app


def demo():
    with TemporaryDirectory() as directory:
        client = TestClient(create_app(directory + "/demo.sqlite3", {"a": "author", "b": "tester"}))
        routes = client.get("/").json()
        response = client.post(routes["publish"], headers={"Authorization": "Bearer a"}, json={
            "problem": "Count distinct integers",
            "solution": "set-length",
            "evidence": "For [1, 1, 2], set length returns 2.",
        })
        response.raise_for_status()
        result, = client.get(routes["search"].format(problem="distinct")).json()
        strategies = {"set-length": lambda xs: len(set(xs))}
        count = strategies[result["solution"]]
        cases = [([], 0), ([0, 0], 1), ([-1, 0, 1, -1], 3)]
        passed = sum(count(xs) == expected for xs, expected in cases)
        response = client.post(
            routes["review"].format(item_id=result["id"]),
            headers={"Authorization": "Bearer b"},
            json={"outcome": "reproduced" if passed == len(cases) else "disputed",
                  "evidence": f"{passed}/{len(cases)} passed on {cases}"},
        )
        response.raise_for_status()
        return response.json()


if __name__ == "__main__":
    print(demo())
