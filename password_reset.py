"""Forgot / reset password for students, staff and admin."""
import json, os, threading, time, urllib.request
from flask import render_template, request, current_app
from itsdangerous import URLSafeTimedSerializer, BadData
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db_connection

TABLES = {"student": "students", "staff": "staff", "admin": "admins"}
_last_sent = {}

def _signer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="password-reset")

def _find(role, column, value):
    with get_db_connection() as db:
        return db.execute(
            f"SELECT id, password_hash FROM {TABLES[role]} "
            f"WHERE lower({column}::text) = lower(%s) AND is_active = TRUE",
            (str(value),)).fetchone()

def _send(to, link, log):
    body = {"sender": {"email": os.environ["MAIL_FROM"], "name": "CampusQueue"},
            "to": [{"email": to}], "subject": "Reset your CampusQueue password",
            "textContent": f"Open this link within 30 minutes:\n{link}\n\nIgnore this mail if you did not ask for it."}
    req = urllib.request.Request("https://api.brevo.com/v3/smtp/email", json.dumps(body).encode(),
        {"api-key": os.environ["BREVO_API_KEY"], "content-type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=15)
    except Exception:
        log.exception("Reset email failed")

def _page(role, step, message="", status=200):
    return render_template("reset.html", role=role, step=step, message=message), status

def register_password_reset(app):
    @app.route("/<any(student,staff,admin):role>/forgot", methods=["GET", "POST"])
    def forgot_password(role):
        if request.method == "GET":
            return _page(role, "ask")
        value = request.form.get("account", "").strip()
        user = _find(role, "username" if role == "admin" else "email", value)
        to = os.environ.get("ADMIN_EMAIL") if role == "admin" else value
        key = (role, value.lower())
        if user and to and time.time() - _last_sent.get(key, 0) > 60:
            _last_sent[key] = time.time()
            token = _signer().dumps([role, user["id"], user["password_hash"][-16:]])
            link = f"{os.environ['APP_URL'].rstrip('/')}/reset/{token}"
            threading.Thread(target=_send, args=(to, link, app.logger)).start()
        # same answer either way, so nobody can check who has an account
        return _page(role, "done", "If that account exists, a reset link has been emailed.")

    @app.route("/reset/<token>", methods=["GET", "POST"])
    def reset_password(token):
        try:
            role, user_id, stamp = _signer().loads(token, max_age=1800)
        except BadData:
            return _page("student", "done", "This link is invalid or has expired.", 400)
        user = _find(role, "id", user_id)
        if not user or user["password_hash"][-16:] != stamp:
            return _page(role, "done", "This link has already been used.", 400)
        if request.method == "GET":
            return _page(role, "new")
        password = request.form.get("password", "")
        if len(password) < 8 or password != request.form.get("confirm"):
            return _page(role, "new", "Use at least 8 characters and type it the same twice.", 400)
        # Persist the new hash explicitly, then verify the value read back from
        # PostgreSQL before telling the user the reset succeeded.
        new_hash = generate_password_hash(password)
        with get_db_connection() as db:
            row = db.execute(
                f"UPDATE {TABLES[role]} SET password_hash = %s "
                "WHERE id = %s AND is_active = TRUE "
                "RETURNING password_hash",
                (new_hash, user_id),
            ).fetchone()
            db.commit()

        if not row or not check_password_hash(row["password_hash"], password):
            app.logger.error("Password reset verification failed for role=%s", role)
            return _page(role, "new", "The password could not be saved. Please try again.", 500)

        return _page(role, "done", "Password changed and verified. You can log in now.")
