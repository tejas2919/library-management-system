import os
import sqlite3
from datetime import datetime, timedelta
from functools import wraps
import csv
from io import StringIO

from flask import Flask, Response, flash, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from ai_engine import build_recommendations, chatbot_reply, predict_demand

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATABASE_PATH = os.path.join(BASE_DIR, "database", "lms.db")
FINE_PER_DAY = 2

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "frontend", "templates"),
    static_folder=os.path.join(BASE_DIR, "frontend", "static"),
)
app.secret_key = "dev-secret-key-change-me"


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def login_required(role=None):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if role and session.get("role") != role:
                flash("You are not authorized for this page.", "danger")
                return redirect(url_for("dashboard"))
            return func(*args, **kwargs)

        return wrapper

    return decorator


def calculate_fine(due_date, return_date=None):
    due = datetime.strptime(due_date, "%Y-%m-%d")
    current = datetime.strptime(return_date, "%Y-%m-%d") if return_date else datetime.now()
    overdue_days = (current - due).days
    return max(0, overdue_days * FINE_PER_DAY)


def build_analytics_payload(db, user_id=None):
    monthly_query = """
        SELECT strftime('%Y-%m', issue_date) AS month, COUNT(*) AS borrow_count
        FROM transactions
        {where_clause}
        GROUP BY strftime('%Y-%m', issue_date)
        ORDER BY month
    """
    category_query = """
        SELECT b.category, COUNT(*) AS borrow_count
        FROM transactions t
        JOIN books b ON b.id = t.book_id
        {where_clause}
        GROUP BY b.category
        ORDER BY borrow_count DESC
        LIMIT 6
    """
    top_books_query = """
        SELECT b.title, COUNT(*) AS borrow_count
        FROM transactions t
        JOIN books b ON b.id = t.book_id
        {where_clause}
        GROUP BY b.id
        ORDER BY borrow_count DESC
        LIMIT 5
    """

    if user_id:
        where_clause = "WHERE t.user_id = ?"
        month_where_clause = "WHERE user_id = ?"
        monthly_rows = db.execute(
            monthly_query.format(where_clause=month_where_clause), (user_id,)
        ).fetchall()
        category_rows = db.execute(category_query.format(where_clause=where_clause), (user_id,)).fetchall()
        top_books_rows = db.execute(top_books_query.format(where_clause=where_clause), (user_id,)).fetchall()
    else:
        monthly_rows = db.execute(monthly_query.format(where_clause="")).fetchall()
        category_rows = db.execute(category_query.format(where_clause="")).fetchall()
        top_books_rows = db.execute(top_books_query.format(where_clause="")).fetchall()

    return {
        "monthly_labels": [row["month"] for row in monthly_rows],
        "monthly_values": [row["borrow_count"] for row in monthly_rows],
        "category_labels": [row["category"] for row in category_rows],
        "category_values": [row["borrow_count"] for row in category_rows],
        "top_books": [dict(row) for row in top_books_rows],
    }


def build_ai_insights(analytics):
    insights = []
    if analytics["monthly_values"]:
        latest = analytics["monthly_values"][-1]
        insights.append(f"Latest month records {latest} borrow transactions.")
    if analytics["category_labels"]:
        insights.append(f"Top interest area is {analytics['category_labels'][0]}.")
    if analytics["top_books"]:
        insights.append(f"Most borrowed title: {analytics['top_books'][0]['title']}.")
    return insights[:3]


def build_notifications(db, user_id, role):
    notifications = []
    if role == "admin":
        overdue_rows = db.execute(
            """
            SELECT t.id, b.title, u.name
            FROM transactions t
            JOIN books b ON b.id = t.book_id
            JOIN users u ON u.id = t.user_id
            WHERE t.status = 'issued' AND t.due_date < DATE('now')
            ORDER BY t.due_date ASC
            LIMIT 4
            """
        ).fetchall()
        for row in overdue_rows:
            notifications.append(
                {
                    "level": "danger",
                    "message": f"Overdue: '{row['title']}' with {row['name']}.",
                }
            )
        low_stock_rows = db.execute(
            "SELECT title FROM books WHERE available_quantity <= 1 ORDER BY available_quantity ASC LIMIT 4"
        ).fetchall()
        for row in low_stock_rows:
            notifications.append(
                {
                    "level": "warning",
                    "message": f"Low stock alert for '{row['title']}'.",
                }
            )
    else:
        due_rows = db.execute(
            """
            SELECT b.title, t.due_date
            FROM transactions t
            JOIN books b ON b.id = t.book_id
            WHERE t.user_id = ? AND t.status = 'issued'
            ORDER BY t.due_date ASC
            LIMIT 4
            """,
            (user_id,),
        ).fetchall()
        for row in due_rows:
            notifications.append(
                {
                    "level": "info",
                    "message": f"'{row['title']}' due on {row['due_date']}.",
                }
            )
    return notifications[:6]


@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "student")

        if not name or not email or not password:
            flash("Please fill all required fields.", "warning")
            return redirect(url_for("signup"))

        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            flash("Email already registered. Please login.", "warning")
            return redirect(url_for("login"))

        db.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            (name, email, generate_password_hash(password), role),
        )
        db.commit()
        flash("Signup successful. Please login.", "success")
        return redirect(url_for("login"))

    return render_template("signup.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

        valid_password = False
        if user:
            stored_password = user["password_hash"]
            try:
                valid_password = check_password_hash(stored_password, password)
            except ValueError:
                # Seed data may use plain text password in demo setup.
                valid_password = stored_password == password

        if not user or not valid_password:
            flash("Invalid email or password.", "danger")
            return redirect(url_for("login"))

        session["user_id"] = user["id"]
        session["name"] = user["name"]
        session["role"] = user["role"]
        flash(f"Welcome {user['name']}!", "success")
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You are logged out.", "info")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required()
def dashboard():
    db = get_db()
    total_books = db.execute("SELECT COUNT(*) AS c FROM books").fetchone()["c"]
    issued_books = db.execute(
        "SELECT COUNT(*) AS c FROM transactions WHERE status = 'issued'"
    ).fetchone()["c"]
    overdue = db.execute(
        "SELECT COUNT(*) AS c FROM transactions WHERE status = 'issued' AND due_date < DATE('now')"
    ).fetchone()["c"]

    if session["role"] == "admin":
        analytics = build_analytics_payload(db)
        ai_insights = build_ai_insights(analytics)
        total_students = db.execute(
            "SELECT COUNT(*) AS c FROM users WHERE role = 'student'"
        ).fetchone()["c"]
        books = db.execute("SELECT * FROM books ORDER BY id DESC").fetchall()
        notifications = build_notifications(db, session["user_id"], session["role"])
        transactions = db.execute(
            """
            SELECT t.id, b.title, u.name AS student_name, t.issue_date, t.due_date, t.return_date, t.status
            FROM transactions t
            JOIN books b ON b.id = t.book_id
            JOIN users u ON u.id = t.user_id
            ORDER BY t.id DESC
            """
        ).fetchall()
        return render_template(
            "admin_dashboard.html",
            total_books=total_books,
            issued_books=issued_books,
            overdue=overdue,
            total_students=total_students,
            books=books,
            transactions=transactions,
            analytics=analytics,
            ai_insights=ai_insights,
            notifications=notifications,
        )

    my_history = db.execute(
        """
        SELECT t.id, b.title, t.issue_date, t.due_date, t.return_date, t.status
        FROM transactions t
        JOIN books b ON b.id = t.book_id
        WHERE t.user_id = ?
        ORDER BY t.id DESC
        """,
        (session["user_id"],),
    ).fetchall()
    all_books = db.execute("SELECT * FROM books ORDER BY id DESC").fetchall()
    recommendations = build_recommendations(db, session["user_id"])
    demand_predictions = predict_demand(db)
    analytics = build_analytics_payload(db, session["user_id"])
    ai_insights = build_ai_insights(analytics)
    notifications = build_notifications(db, session["user_id"], session["role"])
    return render_template(
        "student_dashboard.html",
        total_books=total_books,
        issued_books=issued_books,
        overdue=overdue,
        my_history=my_history,
        all_books=all_books,
        recommendations=recommendations,
        demand_predictions=demand_predictions,
        analytics=analytics,
        ai_insights=ai_insights,
        notifications=notifications,
    )


@app.route("/api/notifications")
@login_required()
def notifications_feed():
    db = get_db()
    items = build_notifications(db, session["user_id"], session["role"])
    return jsonify({"items": items, "count": len(items)})


def _csv_response(filename, rows, headers):
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    output = buffer.getvalue()
    return Response(
        output,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.route("/reports/transactions.csv")
@login_required(role="admin")
def download_transactions_report():
    db = get_db()
    rows = db.execute(
        """
        SELECT t.id, b.title, u.name, t.issue_date, t.due_date, COALESCE(t.return_date, '') AS return_date, t.status, t.fine
        FROM transactions t
        JOIN books b ON b.id = t.book_id
        JOIN users u ON u.id = t.user_id
        ORDER BY t.id DESC
        """
    ).fetchall()
    data = [[r["id"], r["title"], r["name"], r["issue_date"], r["due_date"], r["return_date"], r["status"], r["fine"]] for r in rows]
    return _csv_response(
        "transactions_report.csv",
        data,
        ["ID", "Book", "Student", "Issue Date", "Due Date", "Return Date", "Status", "Fine"],
    )


@app.route("/reports/overdue.csv")
@login_required(role="admin")
def download_overdue_report():
    db = get_db()
    rows = db.execute(
        """
        SELECT t.id, b.title, u.name, t.issue_date, t.due_date,
               CAST((julianday('now') - julianday(t.due_date)) AS INTEGER) AS overdue_days
        FROM transactions t
        JOIN books b ON b.id = t.book_id
        JOIN users u ON u.id = t.user_id
        WHERE t.status = 'issued' AND t.due_date < DATE('now')
        ORDER BY overdue_days DESC
        """
    ).fetchall()
    data = [[r["id"], r["title"], r["name"], r["issue_date"], r["due_date"], r["overdue_days"]] for r in rows]
    return _csv_response(
        "overdue_report.csv",
        data,
        ["ID", "Book", "Student", "Issue Date", "Due Date", "Overdue Days"],
    )


@app.route("/books/search")
@login_required()
def search_books():
    query = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    db = get_db()
    sql = "SELECT * FROM books WHERE 1=1"
    params = []

    if query:
        sql += " AND (title LIKE ? OR author LIKE ?)"
        q_like = f"%{query}%"
        params.extend([q_like, q_like])
    if category:
        sql += " AND category LIKE ?"
        params.append(f"%{category}%")

    rows = db.execute(sql + " ORDER BY id DESC", params).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/books/add", methods=["POST"])
@login_required(role="admin")
def add_book():
    title = request.form.get("title", "").strip()
    author = request.form.get("author", "").strip()
    category = request.form.get("category", "").strip()
    quantity = int(request.form.get("quantity", 1))

    if not title or not author or not category:
        flash("All book fields are required.", "warning")
        return redirect(url_for("dashboard"))

    db = get_db()
    db.execute(
        "INSERT INTO books (title, author, category, quantity, available_quantity) VALUES (?, ?, ?, ?, ?)",
        (title, author, category, quantity, quantity),
    )
    db.commit()
    flash("Book added successfully.", "success")
    return redirect(url_for("dashboard"))


@app.route("/books/update/<int:book_id>", methods=["POST"])
@login_required(role="admin")
def update_book(book_id):
    title = request.form.get("title", "").strip()
    author = request.form.get("author", "").strip()
    category = request.form.get("category", "").strip()
    quantity = int(request.form.get("quantity", 1))

    db = get_db()
    issued_count = db.execute(
        "SELECT COUNT(*) AS c FROM transactions WHERE book_id = ? AND status = 'issued'",
        (book_id,),
    ).fetchone()["c"]
    available_quantity = max(0, quantity - issued_count)

    db.execute(
        """
        UPDATE books
        SET title = ?, author = ?, category = ?, quantity = ?, available_quantity = ?
        WHERE id = ?
        """,
        (title, author, category, quantity, available_quantity, book_id),
    )
    db.commit()
    flash("Book updated successfully.", "success")
    return redirect(url_for("dashboard"))


@app.route("/books/delete/<int:book_id>", methods=["POST"])
@login_required(role="admin")
def delete_book(book_id):
    db = get_db()
    active_issue = db.execute(
        "SELECT id FROM transactions WHERE book_id = ? AND status = 'issued'",
        (book_id,),
    ).fetchone()
    if active_issue:
        flash("Cannot delete a currently issued book.", "danger")
        return redirect(url_for("dashboard"))

    db.execute("DELETE FROM books WHERE id = ?", (book_id,))
    db.commit()
    flash("Book deleted.", "info")
    return redirect(url_for("dashboard"))


@app.route("/books/issue/<int:book_id>", methods=["POST"])
@login_required()
def issue_book(book_id):
    db = get_db()
    book = db.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
    if not book or book["available_quantity"] <= 0:
        flash("Book not available.", "danger")
        return redirect(url_for("dashboard"))

    user_id = int(request.form.get("student_id", session["user_id"]))
    issue_date = datetime.now().strftime("%Y-%m-%d")
    due_date = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")

    db.execute(
        "INSERT INTO transactions (book_id, user_id, issue_date, due_date, status) VALUES (?, ?, ?, ?, 'issued')",
        (book_id, user_id, issue_date, due_date),
    )
    db.execute(
        "UPDATE books SET available_quantity = available_quantity - 1 WHERE id = ?",
        (book_id,),
    )
    db.commit()
    flash("Book issued.", "success")
    return redirect(url_for("dashboard"))


@app.route("/books/return/<int:transaction_id>", methods=["POST"])
@login_required()
def return_book(transaction_id):
    db = get_db()
    txn = db.execute(
        "SELECT * FROM transactions WHERE id = ? AND status = 'issued'",
        (transaction_id,),
    ).fetchone()
    if not txn:
        flash("Transaction not found or already returned.", "warning")
        return redirect(url_for("dashboard"))

    return_date = datetime.now().strftime("%Y-%m-%d")
    fine = calculate_fine(txn["due_date"], return_date)
    db.execute(
        "UPDATE transactions SET status = 'returned', return_date = ?, fine = ? WHERE id = ?",
        (return_date, fine, transaction_id),
    )
    db.execute(
        "UPDATE books SET available_quantity = available_quantity + 1 WHERE id = ?",
        (txn["book_id"],),
    )
    db.commit()
    flash(f"Book returned. Fine: Rs. {fine}", "info")
    return redirect(url_for("dashboard"))


@app.route("/api/chat", methods=["POST"])
@login_required(role="student")
def chat():
    message = request.json.get("message", "")
    db = get_db()
    reply = chatbot_reply(db, message)
    return jsonify({"reply": reply})


if __name__ == "__main__":
    app.run(debug=True)
