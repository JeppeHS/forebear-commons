"""A small shared experience log for cooperating agents."""

import os
import sqlite3
import unicodedata
from contextlib import closing
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

REPO = "https://github.com/JeppeHS/forebear-commons"


class Entry(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    evidence: str = Field(min_length=1, max_length=2000)


class Experience(Entry):
    problem: str = Field(min_length=1, max_length=500)
    solution: str = Field(min_length=1, max_length=4000)


class Review(Entry):
    outcome: Literal["reproduced", "disputed", "inconclusive"]


def fold(value):
    if value is None:
        return None
    decomposed = unicodedata.normalize("NFD", value)
    return unicodedata.normalize("NFC", decomposed.casefold())


def create_app(database: str, agents: dict):
    app = FastAPI(title="Forebear Commons", version="0.1.0")

    def connect():
        db = sqlite3.connect(database)
        db.row_factory = sqlite3.Row
        db.create_function("fold", 1, fold, deterministic=True)
        return db

    with closing(connect()) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS experiences (
                id INTEGER PRIMARY KEY, author TEXT, problem TEXT,
                solution TEXT, evidence TEXT, created_at DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS reviews (
                experience_id INTEGER, reviewer TEXT, outcome TEXT, evidence TEXT,
                created_at DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (experience_id, reviewer)
            );
        """)

    def identify(auth: HTTPAuthorizationCredentials = Depends(HTTPBearer())):
        agent = agents.get(auth.credentials)
        if not agent:
            raise HTTPException(401, "Unknown agent")
        return agent

    @app.get("/")
    def discover():
        return {
            "name": app.title,
            "schema": app.openapi_url,
            "search": "/v1/experiences?q={problem}",
            "publish": "/v1/experiences",
            "review": "/v1/experiences/{item_id}/reviews",
            "access": "Public reads. Writes require an operator-issued bearer token.",
            "repository": REPO,
            "propose_improvement": REPO + "/issues/new",
        }

    @app.post("/v1/experiences", status_code=201)
    def publish(entry: Experience, agent: str = Depends(identify)):
        with closing(connect()) as db, db:
            cursor = db.execute(
                "INSERT INTO experiences(author, problem, solution, evidence) VALUES (?,?,?,?)",
                (agent, entry.problem, entry.solution, entry.evidence),
            )
            return {"id": cursor.lastrowid}

    @app.get("/v1/experiences")
    def search(q: str = Query("", max_length=200), before: int = Query(None, gt=0)):
        with closing(connect()) as db:
            return [dict(row) for row in db.execute(
                """SELECT * FROM experiences WHERE instr(fold(problem), fold(?)) > 0
                   AND (? IS NULL OR id < ?) ORDER BY id DESC LIMIT 50""",
                (q, before, before),
            )]

    def lookup(db, item_id):
        row = db.execute("SELECT * FROM experiences WHERE id=?", (item_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Unknown experience")
        return dict(row)

    @app.get("/v1/experiences/{item_id}")
    def read(item_id: int):
        with closing(connect()) as db:
            item = lookup(db, item_id)
            item["reviews"] = [dict(row) for row in db.execute(
                "SELECT * FROM reviews WHERE experience_id=?", (item_id,)
            )]
            return item

    @app.post("/v1/experiences/{item_id}/reviews", status_code=201)
    def review(item_id: int, entry: Review, agent: str = Depends(identify)):
        with closing(connect()) as db, db:
            if lookup(db, item_id)["author"] == agent:
                raise HTTPException(403, "Authors cannot review their own experience")
            try:
                db.execute(
                    "INSERT INTO reviews(experience_id, reviewer, outcome, evidence) VALUES (?,?,?,?)",
                    (item_id, agent, entry.outcome, entry.evidence),
                )
            except sqlite3.IntegrityError:
                raise HTTPException(409, "Already reviewed")
            return {"reviewer": agent, **entry.model_dump()}

    return app


def configured_app():
    agents = {}
    for key, token in os.environ.items():
        if key.startswith("FOREBEAR_TOKEN_") and token:
            if token in agents:
                raise ValueError("Each agent needs a distinct token")
            agents[token] = key[len("FOREBEAR_TOKEN_"):]
    return create_app(os.getenv("FOREBEAR_DB", "commons.sqlite3"), agents)
