import os
import random
import sqlite3
from pathlib import Path

from flask import Flask, g, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = Path(__file__).resolve().parent


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_SANTA_SECRET", "dev-change-me"),
        ORGANIZER_USERNAME=os.environ.get(
            "SECRET_SANTA_ORGANIZER_USERNAME", ""
        ).strip().lower(),
        DATABASE=os.environ.get(
            "SECRET_SANTA_DB", str(BASE_DIR / "secret_santa.sqlite3")
        ),
    )

    if test_config:
        app.config.update(test_config)

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def init_db():
        db = get_db()
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                is_organizer INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS wishlist_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS assignments (
                giver_id INTEGER PRIMARY KEY,
                recipient_id INTEGER NOT NULL UNIQUE,
                FOREIGN KEY (giver_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (recipient_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )
        db.commit()

    with app.app_context():
        init_db()

    def current_user():
        user_id = session.get("user_id")
        if user_id is None:
            return None
        return get_db().execute(
            "SELECT id, username, display_name, is_organizer FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

    def organizer_username():
        return app.config["ORGANIZER_USERNAME"]

    def is_organizer(user):
        configured_username = organizer_username()
        if configured_username:
            return user["username"] == configured_username
        return bool(user["is_organizer"])

    def require_user():
        user = current_user()
        if user is None:
            return None, (jsonify({"error": "Please sign in."}), 401)
        return user, None

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/api/register", methods=["POST"])
    def register():
        data = request.get_json(silent=True) or {}
        username = str(data.get("username", "")).strip().lower()
        display_name = str(data.get("display_name", "")).strip()
        password = str(data.get("password", ""))

        if not username or not display_name or not password:
            return jsonify({"error": "Username, display name and password are required."}), 400
        if len(username) < 3 or len(username) > 30:
            return jsonify({"error": "Username must be 3-30 characters."}), 400
        if not username.replace("_", "").isalnum():
            return jsonify({"error": "Username may contain only letters, numbers and underscores."}), 400
        if len(password) < 6:
            return jsonify({"error": "Password must be at least 6 characters."}), 400

        db = get_db()
        if db.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            return jsonify({"error": "That username is already taken."}), 409

        configured_username = organizer_username()
        is_organizer_value = (
            1
            if (
                configured_username == username
                or (
                    not configured_username
                    and db.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None
                )
            )
            else 0
        )
        cursor = db.execute(
            """
            INSERT INTO users (username, display_name, password_hash, is_organizer)
            VALUES (?, ?, ?, ?)
            """,
            (
                username,
                display_name,
                generate_password_hash(password),
                is_organizer_value,
            ),
        )
        db.commit()
        session.clear()
        session["user_id"] = cursor.lastrowid
        return jsonify({"message": "Account created.", "user": user_payload(current_user())}), 201

    @app.route("/api/login", methods=["POST"])
    def login():
        data = request.get_json(silent=True) or {}
        username = str(data.get("username", "")).strip().lower()
        password = str(data.get("password", ""))
        user = get_db().execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password):
            return jsonify({"error": "Incorrect username or password."}), 401

        session.clear()
        session["user_id"] = user["id"]
        return jsonify({"message": "Signed in.", "user": user_payload(current_user())})

    @app.route("/api/logout", methods=["POST"])
    def logout():
        session.clear()
        return jsonify({"message": "Signed out."})

    def user_payload(user):
        if user is None:
            return None
        return {
            "id": user["id"],
            "username": user["username"],
            "display_name": user["display_name"],
            "is_organizer": is_organizer(user),
        }

    @app.route("/api/me")
    def me():
        user = current_user()
        if user is None:
            return jsonify({"user": None, "draw_complete": False})

        draw_complete = (
            get_db().execute("SELECT 1 FROM assignments LIMIT 1").fetchone() is not None
        )
        return jsonify(
            {
                "user": user_payload(user),
                "draw_complete": bool(draw_complete),
            }
        )

    @app.route("/api/users")
    def users():
        user, error = require_user()
        if error:
            return error
        rows = get_db().execute(
            "SELECT id, display_name FROM users ORDER BY display_name"
        ).fetchall()
        return jsonify(
            {
                "users": [
                    {"id": row["id"], "display_name": row["display_name"]}
                    for row in rows
                ]
            }
        )

    @app.route("/api/wishlist", methods=["GET", "POST"])
    def wishlist():
        user, error = require_user()
        if error:
            return error

        db = get_db()
        if request.method == "POST":
            data = request.get_json(silent=True) or {}
            text = str(data.get("text", "")).strip()
            if not text:
                return jsonify({"error": "Wishlist item cannot be empty."}), 400
            if len(text) > 240:
                return jsonify({"error": "Wishlist item must be 240 characters or fewer."}), 400
            cursor = db.execute(
                "INSERT INTO wishlist_items (user_id, text) VALUES (?, ?)",
                (user["id"], text),
            )
            db.commit()
            return jsonify({"id": cursor.lastrowid, "text": text}), 201

        rows = db.execute(
            """
            SELECT id, text, created_at
            FROM wishlist_items
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (user["id"],),
        ).fetchall()
        return jsonify(
            {
                "items": [
                    {"id": row["id"], "text": row["text"], "created_at": row["created_at"]}
                    for row in rows
                ]
            }
        )

    @app.route("/api/wishlist/<int:item_id>", methods=["DELETE"])
    def delete_wishlist_item(item_id):
        user, error = require_user()
        if error:
            return error
        db = get_db()
        deleted = db.execute(
            "DELETE FROM wishlist_items WHERE id = ? AND user_id = ?",
            (item_id, user["id"]),
        )
        db.commit()
        if deleted.rowcount == 0:
            return jsonify({"error": "Wishlist item not found."}), 404
        return jsonify({"message": "Wishlist item removed."})

    @app.route("/api/draw", methods=["POST"])
    def draw():
        user, error = require_user()
        if error:
            return error
        if not is_organizer(user):
            return jsonify({"error": "Only the organizer can start the draw."}), 403

        db = get_db()
        if db.execute("SELECT 1 FROM assignments LIMIT 1").fetchone():
            return jsonify({"error": "The Secret Santa draw has already been completed."}), 409

        participants = db.execute("SELECT id FROM users ORDER BY id").fetchall()
        if len(participants) < 2:
            return jsonify({"error": "At least two users are required."}), 400

        giver_ids = [row["id"] for row in participants]
        recipient_ids = giver_ids.copy()
        rng = random.SystemRandom()
        for _ in range(100):
            rng.shuffle(recipient_ids)
            if all(giver != recipient for giver, recipient in zip(giver_ids, recipient_ids)):
                break
        else:
            return jsonify({"error": "Could not create a valid draw. Please try again."}), 500

        try:
            with db:
                db.executemany(
                    "INSERT INTO assignments (giver_id, recipient_id) VALUES (?, ?)",
                    zip(giver_ids, recipient_ids),
                )
        except sqlite3.IntegrityError:
            return jsonify({"error": "The draw could not be saved."}), 409

        return jsonify({"message": "Secret Santa draw complete!"})

    @app.route("/api/assignment")
    def assignment():
        user, error = require_user()
        if error:
            return error
        row = get_db().execute(
            """
            SELECT users.id, users.display_name
            FROM assignments
            JOIN users ON users.id = assignments.recipient_id
            WHERE assignments.giver_id = ?
            """,
            (user["id"],),
        ).fetchone()
        if row is None:
            return jsonify({"assignment": None})

        items = get_db().execute(
            """
            SELECT id, text
            FROM wishlist_items
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (row["id"],),
        ).fetchall()
        return jsonify(
            {
                "assignment": {
                    "recipient": {
                        "id": row["id"],
                        "display_name": row["display_name"],
                    },
                    "wishlist": [
                        {"id": item["id"], "text": item["text"]} for item in items
                    ],
                }
            }
        )

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
