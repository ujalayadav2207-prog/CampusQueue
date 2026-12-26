import sqlite3
import time
from pathlib import Path
from datetime import datetime

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)


# ==================================================
# DATABASE CONFIGURATION
# ==================================================

DATABASE = Path(__file__).resolve().parent / "campusqueue.db"


def get_db_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


# ==================================================
# DATABASE INITIALIZATION
# ==================================================

def init_db():

    connection = get_db_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                number TEXT UNIQUE NOT NULL,
                service TEXT NOT NULL,
                priority TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Waiting',
                pages INTEGER,
                copies INTEGER,
                colour TEXT,
                waitMinutes INTEGER DEFAULT 0,
                createdAt TEXT NOT NULL,
                calledAt INTEGER,
                student_id TEXT
            )
        """)

        columns = {
            column["name"]
            for column in connection.execute(
                "PRAGMA table_info(tokens)"
            ).fetchall()
        }

        if "student_id" not in columns:
            connection.execute("""
                ALTER TABLE tokens
                ADD COLUMN student_id TEXT
            """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS staff (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
        """)

        if "student_account_id" not in columns:
            connection.execute("""
                ALTER TABLE tokens
                ADD COLUMN student_account_id INTEGER
                REFERENCES students(id)
            """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL
                    REFERENCES students(id) ON DELETE CASCADE,
                token_id INTEGER REFERENCES tokens(id),
                message TEXT NOT NULL,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                role TEXT NOT NULL,
                action TEXT NOT NULL,
                record_id INTEGER,
                created_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS user_sessions (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                login_at TEXT NOT NULL,
                last_seen INTEGER NOT NULL,
                logout_at TEXT
            )
        """)

        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_tokens_student "
            "ON tokens(student_account_id)",

            "CREATE INDEX IF NOT EXISTS idx_tokens_status "
            "ON tokens(status)",

            "CREATE INDEX IF NOT EXISTS idx_notifications_student "
            "ON notifications(student_id, is_read)",

            "CREATE INDEX IF NOT EXISTS idx_logs_created "
            "ON activity_logs(created_at)",

            "CREATE INDEX IF NOT EXISTS idx_sessions_seen "
            "ON user_sessions(last_seen)"
        ]

        for statement in indexes:
            connection.execute(statement)

        # Migrate old administrator accounts if necessary.
        old_table = connection.execute("""
            SELECT name FROM sqlite_master
            WHERE type = 'table' AND name = 'staff_users'
        """).fetchone()

        has_admin = connection.execute(
            "SELECT 1 FROM admins LIMIT 1"
        ).fetchone()

        if old_table and not has_admin:

            old_columns = {
                column["name"]
                for column in connection.execute(
                    "PRAGMA table_info(staff_users)"
                ).fetchall()
            }

            only_admins = (
                "WHERE role = 'admin'"
                if "role" in old_columns else ""
            )

            connection.execute(f"""
                INSERT OR IGNORE INTO admins (
                    username, password_hash, created_at
                )
                SELECT username, password_hash, created_at
                FROM staff_users
                {only_admins}
            """)

        connection.commit()

    finally:
        connection.close()


# ==================================================
# TOKEN CREATION
# ==================================================

def create_token(token):

    connection = get_db_connection()

    try:
        connection.execute("""
            INSERT INTO tokens (
                number, service, priority, status,
                pages, copies, colour, waitMinutes,
                createdAt, calledAt, student_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            token["number"],
            token["service"],
            token["priority"],
            token.get("status", "Waiting"),
            token.get("pages"),
            token.get("copies"),
            token.get("colour"),
            token.get("waitMinutes", 0),
            token["createdAt"],
            token.get("calledAt"),
            token.get("student_id")
        ))

        connection.commit()

    finally:
        connection.close()


# ==================================================
# GET ALL TOKENS
# ==================================================

def get_all_tokens():

    connection = get_db_connection()

    try:
        rows = connection.execute("""
            SELECT * FROM tokens
            ORDER BY id DESC
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


# ==================================================
# GET STUDENT TOKENS
# ==================================================

def get_student_tokens(student_id):

    connection = get_db_connection()

    try:
        rows = connection.execute("""
            SELECT * FROM tokens
            WHERE student_id = ?
            ORDER BY id DESC
        """, (student_id,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


# ==================================================
# CANCEL TOKEN
# ==================================================

def cancel_token(token_number, student_id):

    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            UPDATE tokens
            SET status = 'Cancelled'
            WHERE number = ?
              AND student_id = ?
              AND status = 'Waiting'
        """, (token_number, student_id))

        connection.commit()

        return cursor.rowcount > 0

    finally:
        connection.close()


# ==================================================
# UPDATE TOKEN STATUS
# ==================================================

def update_token_status(token_number, new_status):

    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            UPDATE tokens
            SET status = ?
            WHERE number = ?
        """, (new_status, token_number))

        connection.commit()

        return cursor.rowcount > 0

    finally:
        connection.close()


# ==================================================
# QUEUE ORDER
# ==================================================

def order_waiting(tokens):

    tokens = sorted(
        tokens,
        key=lambda token: token.get("id") or float("inf")
    )

    called = sorted(
        [
            token for token in tokens
            if token["calledAt"] is not None
        ],
        key=lambda token: token["calledAt"]
    )

    streak = 0

    for token in reversed(called):

        if token["priority"] != "Urgent":
            break

        streak += 1

    waiting = [
        token for token in tokens
        if token["status"] == "Waiting"
    ]

    urgent = [
        token for token in waiting
        if token["priority"] == "Urgent"
    ]

    normal = [
        token for token in waiting
        if token["priority"] != "Urgent"
    ]

    order = []

    while urgent or normal:

        if normal and (not urgent or streak >= 2):
            order.append(normal.pop(0))
            streak = 0

        else:
            order.append(urgent.pop(0))
            streak += 1

    return order


# ==================================================
# BOOK TOKEN
# ==================================================

def book_token(details, prefix, student_id):

    if prefix not in ("P", "O"):
        raise ValueError("Invalid queue prefix.")

    connection = get_db_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        rows = connection.execute("""
            SELECT * FROM tokens
            WHERE number LIKE ?
            ORDER BY id ASC
        """, (prefix + "-%",)).fetchall()

        existing = [dict(row) for row in rows]

        highest = 0

        for token in existing:

            try:
                suffix = int(token["number"].split("-")[1])
                highest = max(highest, suffix)

            except (ValueError, IndexError):
                continue

        number = prefix + "-" + str(highest + 1).zfill(3)

        token = {
            **details,
            "number": number,
            "status": "Waiting",
            "createdAt": datetime.now().astimezone().isoformat(
                timespec="seconds"
            ),
            "calledAt": None,
            "student_id": student_id
        }

        queue_order = order_waiting(existing + [token])

        position = next(
            i for i, item in enumerate(queue_order)
            if item["number"] == number
        )

        current = any(
            item["status"] in ("Serving", "Ready")
            for item in existing
        )

        people_ahead = position + (1 if current else 0)

        token["waitMinutes"] = people_ahead * 5

        connection.execute("""
            INSERT INTO tokens (
                number, service, priority, status,
                pages, copies, colour, waitMinutes,
                createdAt, calledAt, student_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            token["number"],
            token["service"],
            token["priority"],
            token["status"],
            token.get("pages"),
            token.get("copies"),
            token.get("colour"),
            token["waitMinutes"],
            token["createdAt"],
            token["calledAt"],
            token["student_id"]
        ))

        connection.commit()

        return token

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# ==================================================
# STAFF: CALL NEXT TOKEN
# ==================================================

def call_next_token(prefix):

    if prefix not in ("P", "O"):
        raise ValueError("Invalid queue.")

    connection = get_db_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        rows = connection.execute("""
            SELECT * FROM tokens
            WHERE number LIKE ?
            ORDER BY id ASC
        """, (prefix + "-%",)).fetchall()

        tokens = [dict(row) for row in rows]

        current = any(
            token["status"] in ("Serving", "Ready")
            for token in tokens
        )

        if current:
            return None

        queue_order = order_waiting(tokens)

        if not queue_order:
            return None

        next_token = queue_order[0]

        called_at = int(time.time() * 1000)

        cursor = connection.execute("""
            UPDATE tokens
            SET status = 'Serving',
                calledAt = ?
            WHERE number = ?
              AND status = 'Waiting'
        """, (called_at, next_token["number"]))

        if cursor.rowcount == 0:
            connection.rollback()
            return None

        connection.commit()

        next_token["status"] = "Serving"
        next_token["calledAt"] = called_at

        return next_token

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# ==================================================
# STAFF: UPDATE CURRENT TOKEN
# ==================================================

def update_current_token(prefix, new_status):

    if prefix not in ("P", "O"):
        raise ValueError("Invalid queue.")

    if new_status not in ("Ready", "Completed"):
        raise ValueError("Invalid status.")

    connection = get_db_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        current = connection.execute("""
            SELECT number, status
            FROM tokens
            WHERE number LIKE ?
              AND status IN ('Serving', 'Ready')
            ORDER BY id ASC
            LIMIT 1
        """, (prefix + "-%",)).fetchone()

        if not current:
            return False

        if new_status == "Ready" and current["status"] != "Serving":
            return False

        cursor = connection.execute("""
            UPDATE tokens
            SET status = ?
            WHERE number = ?
        """, (new_status, current["number"]))

        connection.commit()

        return cursor.rowcount > 0

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# ==================================================
# ACCOUNTS
# ==================================================

ROLE_TABLES = {
    "student": "students",
    "staff": "staff"
}


def _check_password(password):

    if len(password) < 12:
        raise ValueError(
            "Password must contain at least 12 characters."
        )


def register_user(role, name, email, password):

    if role not in ROLE_TABLES:
        raise ValueError("Invalid account type.")

    name = name.strip()
    email = email.strip().lower()

    if not 2 <= len(name) <= 80:
        raise ValueError("Enter your name (2 to 80 characters).")

    if len(email) > 254 or "@" not in email or " " in email:
        raise ValueError("Enter a valid email address.")

    _check_password(password)

    password_hash = generate_password_hash(password)

    connection = get_db_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        taken = connection.execute("""
            SELECT 1 FROM students WHERE email = ?
            UNION
            SELECT 1 FROM staff WHERE email = ?
        """, (email, email)).fetchone()

        if taken:
            raise ValueError("This email is already registered.")

        cursor = connection.execute(f"""
            INSERT INTO {ROLE_TABLES[role]} (
                name, email, password_hash, created_at
            )
            VALUES (?, ?, ?, ?)
        """, (name, email, password_hash, _now()))

        connection.commit()

        return cursor.lastrowid

    finally:
        connection.close()


def verify_user(role, email, password):

    if role not in ROLE_TABLES:
        return None

    connection = get_db_connection()

    try:
        user = connection.execute(f"""
            SELECT id, name, email, password_hash
            FROM {ROLE_TABLES[role]}
            WHERE email = ? AND is_active = 1
        """, (email.strip(),)).fetchone()

        if not user or not check_password_hash(
            user["password_hash"], password
        ):
            return None

        return {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"]
        }

    finally:
        connection.close()


# ==================================================
# ADMIN ACCOUNT CREATION
# ==================================================

def create_staff_user(username, password):

    username = username.strip()

    if not 3 <= len(username) <= 50:
        raise ValueError(
            "Username must contain 3 to 50 characters."
        )

    _check_password(password)

    connection = get_db_connection()

    try:
        connection.execute("""
            INSERT INTO admins (
                username, password_hash, created_at
            )
            VALUES (?, ?, ?)
        """, (
            username,
            generate_password_hash(password),
            _now()
        ))

        connection.commit()

    except sqlite3.IntegrityError:
        raise ValueError("That username is already taken.")

    finally:
        connection.close()


def verify_staff_user(username, password):

    connection = get_db_connection()

    try:
        admin = connection.execute("""
            SELECT password_hash FROM admins
            WHERE username = ? AND is_active = 1
        """, (username.strip(),)).fetchone()

        return bool(admin) and check_password_hash(
            admin["password_hash"], password
        )

    finally:
        connection.close()