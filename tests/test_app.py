import os
import sqlite3
import tempfile

import pytest

from app import create_app


@pytest.fixture()
def client():
    database = tempfile.NamedTemporaryFile(delete=False)
    database.close()
    app = create_app(
        {
            "TESTING": True,
            "DATABASE": database.name,
            "SECRET_KEY": "test",
        }
    )
    with app.test_client() as test_client:
        yield test_client
    os.unlink(database.name)


def register(client, username, display_name):
    return client.post(
        "/api/register",
        json={
            "username": username,
            "display_name": display_name,
            "password": "password",
        },
    )


def test_first_user_is_organizer_and_can_draw(client):
    assert register(client, "organizer", "Organizer").status_code == 201
    assert register(client, "friend", "Friend").status_code == 201

    with client.session_transaction() as session:
        session.clear()

    assert register(client, "third", "Third").status_code == 201
    with client.session_transaction() as session:
        session.clear()

    login = client.post(
        "/api/login", json={"username": "organizer", "password": "password"}
    )
    assert login.status_code == 200
    assert login.get_json()["user"]["is_organizer"] is True
    assert client.post("/api/draw", json={}).status_code == 200

    database = sqlite3.connect(client.application.config["DATABASE"])
    assignments = database.execute(
        "SELECT giver_id, recipient_id FROM assignments"
    ).fetchall()
    database.close()
    assert len(assignments) == 3
    assert all(giver != recipient for giver, recipient in assignments)


def test_assignment_reveals_only_recipient_wishlist(client):
    register(client, "organizer", "Organizer")
    register(client, "friend", "Friend")

    assert client.post(
        "/api/wishlist", json={"text": "A blue scarf"}
    ).status_code == 201

    with client.session_transaction() as session:
        session.clear()
    client.post("/api/login", json={"username": "organizer", "password": "password"})
    client.post("/api/draw", json={})

    assignment = client.get("/api/assignment").get_json()["assignment"]
    assert assignment is not None
    assert assignment["recipient"]["display_name"] == "Friend"
    assert assignment["wishlist"] == [{"id": 1, "text": "A blue scarf"}]


def test_non_organizer_cannot_start_draw(client):
    register(client, "organizer", "Organizer")
    register(client, "friend", "Friend")
    assert client.post("/api/draw", json={}).status_code == 403


def test_configured_organizer_username_controls_draw_access():
    database = tempfile.NamedTemporaryFile(delete=False)
    database.close()
    app = create_app(
        {
            "TESTING": True,
            "DATABASE": database.name,
            "SECRET_KEY": "test",
            "ORGANIZER_USERNAME": "drawer",
        }
    )

    with app.test_client() as client:
        register(client, "first", "First")
        register(client, "drawer", "Configured Drawer")

        assert client.get("/api/me").get_json()["user"]["is_organizer"] is True
        assert client.post("/api/draw", json={}).status_code == 200

    os.unlink(database.name)
