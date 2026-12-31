
import os
import io
import getpass
from functools import wraps
from datetime import timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

from flask import (
    send_file,
    Flask,
    render_template,
    request,
    jsonify,
    session,
    redirect,
    url_for
)

from flask_wtf.csrf import CSRFProtect, CSRFError
import psycopg
from psycopg_pool import PoolTimeout
from flask_socketio import SocketIO, join_room

from werkzeug.utils import secure_filename

from database import (
    recall_token,
    save_token_file,
    get_token_file,
    init_db,
    get_db_connection,
    get_all_tokens,
    get_active_tokens,
    account_access,
    get_student_tokens,
    book_token,
    cancel_token,
    call_next_token,
    update_current_token,
    create_staff_user,
    verify_staff_user,
    register_user,
    order_waiting,
    verify_user,
    is_staff_approved,
    approve_staff,
    account_is_active,
    calculate_print_price
)


# ==================================================
# PAGE MAPPINGS
# ==================================================

LOGIN_PAGES = {
    "student": "student_login",
    "staff": "staff_login",
    "admin": "admin_login"
}

HOME_PAGES = {
    "student": "booking",
    "staff": "staff",
    "admin": "admin"
}


# ==================================================
# APPLICATION CONFIGURATION
# ==================================================

app = Flask(__name__)

secret_key = os.environ.get("CAMPUSQUEUE_SECRET")

if not secret_key:
    raise RuntimeError(
        "CAMPUSQUEUE_SECRET is missing. "
        "Set the environment variable before starting CampusQueue."
    )

app.config["SECRET_KEY"] = secret_key
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["WTF_CSRF_HEADERS"] = ["X-CSRFToken"]
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=7)
app.config["WTF_CSRF_TIME_LIMIT"] = None
app.config["MAX_CONTENT_LENGTH"] = 11 * 1024 * 1024

csrf = CSRFProtect(app)


@app.errorhandler(CSRFError)
def handle_csrf_error(e):
    app.logger.error("CSRF validation failed: %s", e.description)
    return "CSRF validation failed. Check the server terminal.", 400


@app.errorhandler(PoolTimeout)
@app.errorhandler(psycopg.OperationalError)
def handle_db_unavailable(e):
    app.logger.error("Database unavailable: %s", e)
    if request.path.startswith("/api/"):
        return jsonify({"error": "Server busy. Please try again in a moment."}), 503
    return "Server busy. Please try again in a moment.", 503


socketio = SocketIO(app, async_mode="threading")

init_db()

from password_reset import register_password_reset
register_password_reset(app)


# ==================================================
# SOCKET.IO CONNECTION
# ==================================================

@socketio.on("connect")
def handle_socket_connect(auth=None):

    connected = False

    for role, user in session.get("logins", {}).items():

        active, approved = account_access(role, user["id"])
        if not active:
            continue

        if role == "staff" and not approved:
            continue

        join_room("queue_updates")
        connected = True

        if role == "student":
            join_room(f"student:{user['id']}")

    return connected


def emit_queue_update(prefix):

    socketio.emit(
        "queue_updated",
        {"prefix": prefix},
        to="queue_updates"
    )


# ==================================================
# ACTIVITY LOG
# ==================================================

def log_activity(user_id, role, action, record_id=None):

    connection = get_db_connection()

    try:
        connection.execute("""
            INSERT INTO activity_logs (
                user_id, role, action, record_id, created_at
            )
            VALUES (%s, %s, %s, %s, CURRENT_TIMESTAMP)
        """, (user_id, role, action, record_id))

        connection.commit()

    finally:
        connection.close()


# ==================================================
# NOTIFICATIONS
# ==================================================

def notify(token_number, message, once=False):

    connection = get_db_connection()

    try:
        token = connection.execute("""
            SELECT id, student_account_id
            FROM tokens
            WHERE number = %s
        """, (token_number,)).fetchone()

        if not token or not token["student_account_id"]:
            return False

        if once:
            duplicate = connection.execute("""
                SELECT 1 FROM notifications
                WHERE token_id = %s AND message = %s
            """, (token["id"], message)).fetchone()

            if duplicate:
                return False

        connection.execute("""
            INSERT INTO notifications (
                student_id, token_id, message, created_at
            )
            VALUES (%s, %s, %s, CURRENT_TIMESTAMP)
        """, (
            token["student_account_id"],
            token["id"],
            message
        ))

        connection.commit()

        socketio.emit(
            "new_notification",
            {"refresh": True},
            to=f"student:{token['student_account_id']}"
        )

        return True

    finally:
        connection.close()


def notify_approaching(prefix):

    tokens = [
        token for token in get_active_tokens()
        if token["number"].startswith(prefix + "-")
    ]

    for token in order_waiting(tokens)[:2]:

        notify(
            token["number"],
            f"Token {token['number']}: your turn is coming soon.",
            once=True
        )


# ==================================================
# ROLE PROTECTION
# ==================================================

def role_required(role):

    def decorator(function):

        @wraps(function)
        def decorated_function(*args, **kwargs):

            if not activate(role):
                active, approved = False, None
            else:
                active, approved = account_access(role, session["user_id"])

            if not active:

                if request.path.startswith("/api/"):
                    return jsonify({
                        "error": f"Please log in as {role}."
                    }), 401

                return redirect(url_for(LOGIN_PAGES[role]))

            if role == "staff" and not approved:

                if request.path.startswith("/api/"):
                    return jsonify({
                        "error": "Your staff account is waiting for approval."
                    }), 403

                return redirect(url_for("staff_approve"))

            return function(*args, **kwargs)

        return decorated_function

    return decorator


student_required = role_required("student")
staff_required = role_required("staff")
admin_required = role_required("admin")


def activate(role):

    user = session.get("logins", {}).get(role)

    if not user:
        return False

    session["role"] = role
    session["user_id"] = user["id"]
    session["name"] = user["name"]
    return True


def start_session(role, user_id, name):

    logins = dict(session.get("logins", {}))
    logins[role] = {"id": user_id, "name": name}

    session["logins"] = logins
    session.permanent = True
    activate(role)

    log_activity(user_id, role, "Logged in")


def student_key():
    return f"student:{session['user_id']}"


# ==================================================
# HOME PAGE
# ==================================================

@app.route("/")
def home():
    return render_template("index.html")


# ==================================================
# STUDENT PAGES
# ==================================================

@app.route("/booking")
@student_required
def booking():
    return render_template("booking.html")


@app.route("/my-token")
@student_required
def my_token():
    return render_template("my-token.html")


# ==================================================
# AUTHENTICATION
# ==================================================

def show_auth(role, mode, error=None, status=200):

    return render_template(
        "auth.html",
        role=role,
        mode=mode,
        error=error
    ), status


def signup(role):

    if request.method == "GET":
        return show_auth(role, "signup")

    name = request.form.get("name", "")
    email = request.form.get("email", "")
    password = request.form.get("password", "")

    try:

        user_id = register_user(
            role,
            name,
            email,
            password
        )

    except ValueError as error:

        return show_auth(
            role,
            "signup",
            str(error),
            400
        )

    log_activity(
        user_id,
        role,
        "Account created"
    )

    start_session(
        role,
        user_id,
        name.strip()
    )

    return redirect(url_for(HOME_PAGES[role]))


def _login(role):

    if request.method == "GET":

        if activate(role) and account_is_active(role, session["user_id"]):
            return redirect(url_for(HOME_PAGES[role]))

        return show_auth(role, "login")

    user = verify_user(
        role,
        request.form.get("email", ""),
        request.form.get("password", "")
    )

    if not user:

        return show_auth(
            role,
            "login",
            "Wrong email or password.",
            401
        )

    start_session(
        role,
        user["id"],
        user["name"]
    )

    return redirect(url_for(HOME_PAGES[role]))


def login(role):
    try:
        return _login(role)
    except (PoolTimeout, psycopg.OperationalError):
        app.logger.exception("Login database unavailable")
        return show_auth(role, "login",
                         "Server busy. Please try again in a moment.", 503)


@app.route("/student/signup", methods=["GET", "POST"])
def student_signup():
    return signup("student")


@app.route("/student/login", methods=["GET", "POST"])
def student_login():
    return login("student")


@app.route("/staff/signup", methods=["GET", "POST"])
def staff_signup():
    return signup("staff")


@app.route("/staff/login", methods=["GET", "POST"])
def staff_login():
    return login("staff")


# ==================================================
# ADMIN LOGIN
# ==================================================

def _admin_login():

    if request.method == "GET":

        if activate("admin") and account_is_active("admin", session["user_id"]):
            return redirect(url_for("admin"))

        return show_auth("admin", "login")

    username = request.form.get(
        "username", ""
    ).strip()

    password = request.form.get("password", "")

    if not verify_staff_user(username, password):

        return show_auth(
            "admin",
            "login",
            "Wrong username or password.",
            401
        )

    connection = get_db_connection()

    try:

        row = connection.execute("""
            SELECT id FROM admins
            WHERE username = %s AND is_active = TRUE
        """, (username,)).fetchone()

    finally:
        connection.close()

    if not row:
        return show_auth(
            "admin",
            "login",
            "Administrator account is unavailable.",
            401
        )

    start_session(
        "admin",
        row["id"],
        username
    )

    return redirect(url_for("admin"))


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    try:
        return _admin_login()
    except (PoolTimeout, psycopg.OperationalError):
        app.logger.exception("Admin login database unavailable")
        return show_auth("admin", "login",
                         "Server busy. Please try again in a moment.", 503)


# ==================================================
# ADMIN DASHBOARD
# ==================================================

def show_admin():

    connection = get_db_connection()

    try:

        students = connection.execute("""
            SELECT name, email, created_at
            FROM students
            ORDER BY id DESC
        """).fetchall()

        staff_list = connection.execute("""
            SELECT id, name, email, created_at, is_approved
            FROM staff
            ORDER BY id DESC
        """).fetchall()

        activity = connection.execute("""
            SELECT
                a.created_at,
                a.role,
                a.action,
                COALESCE(
                    st.name,
                    sf.name,
                    ad.username
                ) AS name

            FROM activity_logs a

            LEFT JOIN students st
                ON a.role = 'student'
                AND st.id = a.user_id

            LEFT JOIN staff sf
                ON a.role = 'staff'
                AND sf.id = a.user_id

            LEFT JOIN admins ad
                ON a.role = 'admin'
                AND ad.id = a.user_id

            ORDER BY a.id DESC
            LIMIT 50
        """).fetchall()

    finally:
        connection.close()

    return render_template(
        "admin.html",
        students=students,
        staff_list=staff_list,
        activity=activity,
        tokens=get_all_tokens(50)
    )


@app.route("/admin")
@admin_required
def admin():
    return show_admin()


# ==================================================
# ADMIN: MANUALLY APPROVE STAFF
# ==================================================

@app.route("/admin/staff/<int:staff_id>/approve", methods=["POST"])
@admin_required
def admin_approve_staff(staff_id):

    approved = approve_staff(staff_id)

    if approved:
        log_activity(
            session["user_id"],
            "admin",
            "Approved staff account",
            staff_id
        )

    return redirect(url_for("admin"))


# ==================================================
# STAFF: PENDING APPROVAL PAGE
# ==================================================

@app.route("/staff/approve")
def staff_approve():

    if not activate("staff"):
        return redirect(url_for("staff_login"))

    active, approved = account_access("staff", session["user_id"])
    if not active:
        return redirect(url_for("staff_login"))

    if approved:
        return redirect(url_for("staff"))

    return render_template("staff-approve.html")


# ==================================================
# LOGOUT
# ==================================================

@app.route("/logout", methods=["POST"])
def logout():

    role = request.form.get("role")

    if role not in LOGIN_PAGES:
        session.clear()

    elif activate(role):
        log_activity(session["user_id"], role, "Logged out")

        logins = dict(session["logins"])
        logins.pop(role)
        session["logins"] = logins

        for key in ("role", "user_id", "name"):
            session.pop(key, None)

    return redirect(url_for("home"))


# ==================================================
# STAFF DASHBOARD
# ==================================================

@app.route("/staff")
@staff_required
def staff():
    return render_template("staff.html")


# ==================================================
# PUBLIC QUEUE BOARD API
# ==================================================

@app.route("/api/queue-board", methods=["GET"])
def api_queue_board():

    try:

        tokens = get_active_tokens()

        public_tokens = []

        for token in tokens:

            public_tokens.append({
                "id": token["id"],
                "number": token["number"],
                "service": token["service"],
                "priority": token["priority"],
                "status": token["status"],
                "waitMinutes": token["waitMinutes"],
                "calledAt": token["calledAt"],
                "recalled": bool(token.get("recalled")),
                "pages": token.get("pages"),
                "copies": token.get("copies"),
                "colour": token.get("colour"),
                "price": token.get("price"),
                "recall_count": token.get("recall_count") or 0
            })

        return jsonify({
            "tokens": public_tokens
        })

    except Exception:

        app.logger.exception(
            "Loading public queue board failed"
        )

        return jsonify({
            "error": "Unable to load queue information."
        }), 500


# ==================================================
# STAFF API: GET ALL TOKENS
# ==================================================

@app.route("/api/tokens", methods=["GET"])
@staff_required
def api_get_tokens():

    try:

        return jsonify({
            "tokens": get_active_tokens()
        })

    except Exception:

        app.logger.exception(
            "Fetching staff tokens failed"
        )

        return jsonify({
            "error": "Unable to load tokens."
        }), 500


# ==================================================
# STUDENT API: GET OWN TOKENS
# ==================================================

@app.route("/api/my-tokens", methods=["GET"])
@student_required
def api_my_tokens():

    try:

        tokens = get_student_tokens(
            student_key()
        )

        return jsonify({
            "tokens": tokens
        })

    except Exception:

        app.logger.exception(
            "Fetching student tokens failed"
        )

        return jsonify({
            "error": "Unable to load your tokens."
        }), 500


# ==================================================
# STUDENT API: BOOK TOKEN
# ==================================================

@app.route("/api/tokens", methods=["POST"])
@student_required
def api_book_token():

    details = request.get_json(silent=True)

    if not isinstance(details, dict):

        return jsonify({
            "error": "Invalid booking data."
        }), 400

    service_type = details.get("serviceType")
    priority = details.get("priority")

    if service_type not in ("print", "office"):

        return jsonify({
            "error": "Invalid service type."
        }), 400

    if priority not in ("Normal", "Urgent"):

        return jsonify({
            "error": "Invalid priority."
        }), 400

    if service_type == "print":

        pages = details.get("pages")
        copies = details.get("copies")
        colour = details.get("colour")

        try:
            # Server calculates price; any browser-sent price is ignored.
            price = calculate_print_price(pages, copies, colour)
        except ValueError as error:
            return jsonify({"error": str(error)}), 400

        prefix = "P"

        token_details = {
            "service": "Print Shop",
            "priority": priority,
            "pages": pages,
            "copies": copies,
            "colour": colour,
            "price": price
        }

    else:

        service = details.get("service")

        allowed_services = (
            "Admission",
            "Fees",
            "Exam Form",
            "Hall Ticket",
            "ID Card",
            "Certificate"
        )

        if service not in allowed_services:

            return jsonify({
                "error": "Invalid office service."
            }), 400

        prefix = "O"

        token_details = {
            "service": service,
            "priority": priority
        }

    try:

        token = book_token(
            token_details,
            prefix,
            student_key(),
            session["user_id"]
        )

        log_activity(
            session["user_id"],
            "student",
            "Booked " + token["number"]
        )

        notify(
            token["number"],
            f"Token {token['number']} is booked."
        )

        emit_queue_update(prefix)

        return jsonify({
            "message": "Token booked successfully.",
            "token": token
        }), 201

    except Exception:

        app.logger.exception(
            "Token booking failed"
        )

        return jsonify({
            "error": "Unable to book token. Please try again."
        }), 500


# ==================================================
# STUDENT API: CANCEL TOKEN
# ==================================================

@app.route(
    "/api/tokens/<token_number>/cancel",
    methods=["POST"]
)
@student_required
def api_cancel_token(token_number):

    student_id = student_key()

    try:

        cancelled = cancel_token(
            token_number,
            student_id
        )

        if not cancelled:

            return jsonify({
                "error": "Token not found or cannot be cancelled."
            }), 404

        log_activity(
            session["user_id"],
            "student",
            "Cancelled " + token_number
        )

        notify(
            token_number,
            f"Token {token_number} is cancelled."
        )

        notify_approaching(token_number[0])

        emit_queue_update(token_number[0])

        return jsonify({
            "message": "Token cancelled successfully."
        })

    except Exception:

        app.logger.exception(
            "Token cancellation failed"
        )

        return jsonify({
            "error": "Unable to cancel token."
        }), 500


# ==================================================
# STAFF API: CALL NEXT TOKEN
# ==================================================

@app.route(
    "/api/staff/<prefix>/next",
    methods=["POST"]
)
@staff_required
def api_staff_next(prefix):

    if prefix not in ("P", "O"):

        return jsonify({
            "error": "Invalid queue."
        }), 400

    try:

        token = call_next_token(prefix)

        if not token:

            return jsonify({
                "error": (
                    "No waiting token available or "
                    "a token is already at the counter."
                )
            }), 409

        emit_queue_update(prefix)

        # Baaki kaam background mein, taaki button jaldi respond kare
        def after_call(staff_id, number):
            log_activity(staff_id, "staff", "Called " + number)
            notify(number, f"Token {number} is called. Go to the counter.")
            notify_approaching(prefix)

        socketio.start_background_task(after_call, session["user_id"], token["number"])

        return jsonify({
            "message": "Next token called successfully.",
            "token": token
        })

    except Exception:

        app.logger.exception(
            "Calling next token failed"
        )

        return jsonify({
            "error": "Unable to call next token."
        }), 500


# ==================================================
# STAFF API: UPDATE TOKEN STATUS
# ==================================================

@app.route(
    "/api/staff/<prefix>/status",
    methods=["POST"]
)
@staff_required
def api_staff_status(prefix):

    if prefix not in ("P", "O"):

        return jsonify({
            "error": "Invalid queue."
        }), 400

    data = request.get_json(silent=True) or {}

    new_status = data.get("status")

    if new_status not in ("Ready", "Completed", "Skipped"):

        return jsonify({
            "error": "Invalid token status."
        }), 400

    try:

        current = next(
            (
                token for token in get_active_tokens()
                if token["number"].startswith(prefix + "-")
                and token["status"] in ("Serving", "Ready")
            ),
            None
        )

        if not current:

            return jsonify({
                "error": "No suitable current token found."
            }), 409

        updated = update_current_token(
            prefix,
            new_status
        )

        if not updated:

            return jsonify({
                "error": "No suitable current token found."
            }), 409

        number = current["number"]
        emit_queue_update(prefix)

        def after_update(staff_id):
            log_activity(staff_id, "staff", f"Marked {number} {new_status}")
            text = {
                "Ready": "is ready.",
                "Completed": "is completed.",
                "Skipped": "was skipped because you were not at the counter. Please visit staff."
            }[new_status]
            notify(number, f"Token {number} {text}")

        socketio.start_background_task(after_update, session["user_id"])

        return jsonify({
            "message": "Token status updated successfully."
        })

    except Exception:

        app.logger.exception(
            "Updating token status failed"
        )

        return jsonify({
            "error": "Unable to update token status."
        }), 500


# ==================================================
# STUDENT NOTIFICATION API
# ==================================================

@app.route(
    "/api/notifications",
    methods=["GET"]
)
@student_required
def api_notifications():

    connection = get_db_connection()

    try:

        rows = connection.execute("""
            SELECT id, message, is_read, created_at
            FROM notifications
            WHERE student_id = %s
            ORDER BY id DESC
            LIMIT 30
        """, (session["user_id"],)).fetchall()

        unread = connection.execute("""
            SELECT COUNT(*) AS total
            FROM notifications
            WHERE student_id = %s
            AND is_read = FALSE
        """, (session["user_id"],)).fetchone()["total"]

    finally:
        connection.close()

    return jsonify({
        "notifications": [
            {**row, "created_at": row["created_at"].astimezone(IST).strftime("%d %b %Y, %I:%M %p")} for row in rows
        ],
        "unread": unread
    })


@app.route(
    "/api/notifications/read",
    methods=["POST"]
)
@student_required
def api_notifications_read():

    connection = get_db_connection()

    try:

        connection.execute("""
            UPDATE notifications
            SET is_read = TRUE
            WHERE student_id = %s
        """, (session["user_id"],))

        connection.commit()

    finally:
        connection.close()

    return jsonify({
        "message": "Marked as read."
    })


# ==================================================
# STAFF: SEND NOTIFICATION
# ==================================================

@app.route(
    "/api/staff/notify",
    methods=["POST"]
)
@staff_required
def api_staff_notify():

    data = request.get_json(silent=True) or {}

    number = str(
        data.get("number", "")
    ).strip().upper()

    message = str(
        data.get("message", "")
    ).strip()

    if not number or not 1 <= len(message) <= 200:

        return jsonify({
            "error": (
                "Enter a token number and a message "
                "(1 to 200 characters)."
            )
        }), 400

    if not notify(
        number,
        f"Token {number}: {message}"
    ):

        return jsonify({
            "error": "This token has no student account."
        }), 404

    log_activity(
        session["user_id"],
        "staff",
        "Sent message to " + number
    )

    return jsonify({
        "message": "Message sent."
    })


# ==================================================
# CREATE ADMIN COMMAND
# ==================================================

@app.route("/api/staff/recall/<number>", methods=["POST"])
@staff_required
def api_staff_recall(number):

    result = recall_token(number)

    if result is None:
        return jsonify({"error": "This token cannot be recalled."}), 409

    if result == "cancelled":
        log_activity(session["user_id"], "staff",
                     "Recall limit reached, cancelled " + number)
        emit_queue_update(number[0])
        return jsonify({
            "status": "cancelled",
            "message": "Recall limit reached (3/3). Token " + number + " has been cancelled.",
        })

    log_activity(session["user_id"], "staff", "Recalled " + number)
    emit_queue_update(number[0])
    return jsonify({"status": "recalled", "message": "Token recalled."})


@app.route("/api/tokens/<number>/file", methods=["POST"])
@student_required
def api_upload_file(number):

    upload = request.files.get("file")
    data = upload.read() if upload else b""
    types = {b"%PDF": ".pdf", b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg"}
    extension = next((e for start, e in types.items() if data.startswith(start)), None)

    if not extension or len(data) > 10 * 1024 * 1024:
        return jsonify({"error": "Upload a PDF, JPG or PNG up to 10 MB."}), 400

    stem = secure_filename(upload.filename.rsplit(".", 1)[0]) or "document"

    if not save_token_file(number, student_key(), stem[:80] + extension, data):
        return jsonify({"error": "File cannot be added to this token."}), 404

    emit_queue_update("P")
    return jsonify({"message": "File uploaded."})


@app.route("/api/staff/file/<number>")
@staff_required
def api_download_file(number):

    row = get_token_file(number)

    if not row:
        return "File not found.", 404

    return send_file(io.BytesIO(bytes(row["data"])),
                     as_attachment=True, download_name=row["filename"])


@app.cli.command("create-admin")
def create_admin():

    """
    Create the first administrator account.

    Run:
    flask --app app create-admin
    """

    connection = get_db_connection()

    try:

        existing = connection.execute("""
            SELECT COUNT(*) AS total
            FROM admins
        """).fetchone()

        if existing["total"] > 0:

            print("An administrator account already exists.")
            print("Public registration is disabled.")

            return

    finally:
        connection.close()

    print("\nCampusQueue Administrator Setup")
    print("--------------------------------")

    username = input(
        "Enter administrator username: "
    ).strip()

    if not 3 <= len(username) <= 50:

        print(
            "Username must contain 3 to 50 characters."
        )

        return

    password = getpass.getpass(
        "Enter password (minimum 8 characters): "
    )

    confirm_password = getpass.getpass(
        "Confirm password: "
    )

    if password != confirm_password:

        print("Passwords do not match.")

        return

    try:

        create_staff_user(
            username,
            password
        )

        print(
            "\nAdministrator account created successfully."
        )

        print(
            "You can now log in at /admin/login"
        )

    except ValueError as error:

        print(f"Error: {error}")

    except Exception:

        app.logger.exception(
            "Administrator creation failed"
        )

        print(
            "Unable to create administrator account."
        )


# ==================================================
# START APPLICATION
# ==================================================

if __name__ == "__main__":

    socketio.run(
        app,
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )

