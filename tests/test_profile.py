from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import get_current_user_id
from app.db import get_db
from app.main import app
from app.models import Base, User
from app.profile.questions import QUESTIONS, REVERSE_QUESTIONS


def test_question_bank_has_36_unique_original_prompts_and_reverse_order():
    assert len(QUESTIONS) == 36
    assert len({question.key for question in QUESTIONS}) == 36
    assert REVERSE_QUESTIONS[0].key == "vulnerability_06"
    assert REVERSE_QUESTIONS[-1].key == "self_01"
    assert len({question.dimension for question in QUESTIONS}) == 6


def make_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    db.add(User(email="profile-test@example.com", password_hash="not-used"))
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user_id] = lambda: 1
    return TestClient(app), db, engine


def test_profile_consent_reverse_question_answer_edit_and_delete():
    client, db, engine = make_client()
    try:
        state = client.get("/api/profile/state")
        assert state.status_code == 200
        assert state.json()["status"] == "paused"
        assert state.json()["question"] is None

        consent = client.post("/api/profile/consent", json={"accepted": True})
        assert consent.status_code == 200
        state = client.get("/api/profile/state").json()
        assert state["question"]["key"] == "vulnerability_06"

        saved = client.post(
            "/api/profile/answer",
            json={"question_key": "vulnerability_06", "answer": "我希望助手能帮我记住重要承诺。"},
        )
        assert saved.status_code == 200
        assert saved.json()["question"]["key"] == "vulnerability_05"

        profile = client.get("/api/profile/me").json()["profile"]
        fact = profile["dimensions"]["内心"][0]
        edited = client.patch(
            f"/api/profile/facts/{fact['id']}",
            json={"statement": "我希望助手提醒我重要承诺和截止时间。"},
        )
        assert edited.status_code == 200
        assert "截止时间" in edited.json()["statement"]

        deleted = client.delete(f"/api/profile/facts/{fact['id']}")
        assert deleted.status_code == 204
        profile = client.get("/api/profile/me").json()["profile"]
        assert profile["answer_count"] == 0
        assert profile["dimensions"]["内心"] == []

        cleared = client.delete("/api/profile/me")
        assert cleared.status_code == 204
        questionnaire = client.get("/api/profile/me").json()["questionnaire"]
        assert questionnaire["consent"] is False
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_profile_skip_advances_and_withdrawal_stops_collection():
    client, db, engine = make_client()
    try:
        client.post("/api/profile/consent", json={"accepted": True})
        first = client.get("/api/profile/state").json()["question"]["key"]
        skipped = client.post("/api/profile/skip", json={"question_key": first})
        assert skipped.status_code == 200
        assert skipped.json()["question"]["key"] == "vulnerability_05"
        assert skipped.json()["progress"]["skipped"] == 1

        withdrawn = client.post("/api/profile/consent", json={"accepted": False})
        assert withdrawn.status_code == 200
        assert withdrawn.json()["consent"] is False
        denied = client.post(
            "/api/profile/answer",
            json={"question_key": "vulnerability_05", "answer": "这条回答不应被保存。"},
        )
        assert denied.status_code == 400
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()
