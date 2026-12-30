import os
from flask import Flask, render_template, request, redirect, url_for, flash, session
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import re

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-local-key")
@app.template_filter("ist")
def convert_to_ist(value):
    if not value:
        return ""

    utc_time = datetime.strptime(
        value, "%Y-%m-%d %H:%M:%S"
    ).replace(tzinfo=timezone.utc)

    ist_time = utc_time.astimezone(ZoneInfo("Asia/Kolkata"))

    return ist_time.strftime("%d-%m-%Y, %I:%M %p")
DATABASE = "campus.db"

# Create database and tables
def init_db():
    conn = sqlite3.connect(DATABASE)

    # Items table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_name TEXT NOT NULL,
            item_type TEXT NOT NULL,
            description TEXT NOT NULL,
            location TEXT NOT NULL,
            contact TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Users table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        )
    """)

    # Add role column to users table
    try:
        conn.execute("""
            ALTER TABLE users
            ADD COLUMN role TEXT DEFAULT 'student'
        """)
    except sqlite3.OperationalError:
        pass

    # Claims table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS claims (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            message TEXT NOT NULL,
            status TEXT DEFAULT 'Pending'
        )
    """)
    # Add created_at column to existing items table
    try:
        conn.execute("""
            ALTER TABLE items
            ADD COLUMN created_at DATETIME
        """)
    except sqlite3.OperationalError:
        pass

    conn.execute("""
        UPDATE items
        SET created_at = CURRENT_TIMESTAMP
        WHERE created_at IS NULL
    """)
    conn.commit()
    conn.close()

# User Registration
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not full_name or not email or not password:
            flash("Please fill in all the fields.")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must be at least 8 characters.")
            return redirect(url_for("register"))

        password_hash = generate_password_hash(password)

        conn = sqlite3.connect(DATABASE)

        try:
            conn.execute("""
                INSERT INTO users (full_name, email, password_hash)
                VALUES (?, ?, ?)
            """, (full_name, email, password_hash))

            conn.commit()

        except sqlite3.IntegrityError:
            flash("This email is already registered.")
            return redirect(url_for("register"))

        finally:
            conn.close()

        flash("Registration successful! Please login.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")

# User Login
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row

        user = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        conn.close()

        if user and check_password_hash(user["password_hash"], password):

            session["user_id"] = user["id"]
            session["user_name"] = user["full_name"]
            session["user_role"] = user["role"]

            flash("Login successful! Welcome to CampusFind.", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "error")
        return redirect(url_for("login"))

    return render_template("login.html")

# User Logout
@app.route("/logout")
def logout():

    session.clear()

    flash("You have been logged out successfully.", "success")

    return redirect(url_for("home"))


# User Dashboard
@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        flash("Please login first to access your dashboard.", "error")
        return redirect(url_for("login"))

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    claims = conn.execute("""
        SELECT claims.id, claims.message, claims.status,
               items.item_name
        FROM claims
        JOIN items ON claims.item_id = items.id
        WHERE claims.user_id = ?
    """, (session["user_id"],)).fetchall()

    conn.close()

    return render_template(
        "dashboard.html",
        user_name=session["user_name"],
        claims=claims
    )


# Claim Request
@app.route("/claim/<int:item_id>", methods=["GET", "POST"])
def claim_item(item_id):

    if "user_id" not in session:
        flash("Please login first to claim an item.", "error")
        return redirect(url_for("login"))

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    item = conn.execute(
        "SELECT * FROM items WHERE id = ? AND item_type = 'Found'",
        (item_id,)
    ).fetchone()

    if item is None:
        conn.close()
        flash("Found item not available.", "error")
        return redirect(url_for("home"))

    if request.method == "POST":

        message = request.form.get("message", "").strip()

        if not message:
            conn.close()
            flash("Please enter your claim message.", "error")
            return redirect(url_for("claim_item", item_id=item_id))

        existing_claim = conn.execute("""
            SELECT id FROM claims
            WHERE item_id = ? AND user_id = ? AND status = 'Pending'
        """, (item_id, session["user_id"])).fetchone()

        if existing_claim:
            conn.close()
            flash("You already have a pending claim for this item.", "error")
            return redirect(url_for("home"))

        conn.execute("""
            INSERT INTO claims (item_id, user_id, message)
            VALUES (?, ?, ?)
        """, (item_id, session["user_id"], message))

        conn.commit()
        conn.close()

        flash("Your claim request has been submitted!", "success")
        return redirect(url_for("home"))

    conn.close()

    return render_template("claim.html", item=item)

# Admin Dashboard
@app.route("/admin")
def admin_dashboard():

    if "user_id" not in session or session.get("user_role") != "admin":
        flash("Access denied! Admin permission required.", "error")
        return redirect(url_for("home"))

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    claims = conn.execute("""
        SELECT
            claims.id,
            claims.message,
            claims.status,
            items.item_name,
            users.full_name,
            users.email
        FROM claims
        JOIN items ON claims.item_id = items.id
        JOIN users ON claims.user_id = users.id
        ORDER BY claims.id DESC
    """).fetchall()

    conn.close()

    return render_template("admin.html", claims=claims)

# Update Claim Status
@app.route("/admin/update-claim/<int:claim_id>", methods=["POST"])
def update_claim(claim_id):

    if "user_id" not in session or session.get("user_role") != "admin":
        flash("Access denied! Admin permission required.", "error")
        return redirect(url_for("home"))

    status = request.form.get("status")

    if status not in ["Approved", "Rejected"]:
        flash("Invalid claim status.", "error")
        return redirect(url_for("admin_dashboard"))

    conn = sqlite3.connect(DATABASE)

    result = conn.execute("""
        UPDATE claims
        SET status = ?
        WHERE id = ?
    """, (status, claim_id))

    conn.commit()
    conn.close()

    if result.rowcount == 0:
        flash("Claim request not found.", "error")
    else:
        flash("Claim status updated successfully!", "success")

    return redirect(url_for("admin_dashboard"))

# Homepage
@app.route("/")
def home():

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    lost_items = conn.execute(
        "SELECT * FROM items WHERE item_type = 'Lost' ORDER BY id DESC"
    ).fetchall()

    found_items = conn.execute(
        "SELECT * FROM items WHERE item_type = 'Found' ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template(
        "index.html",
        lost_items=lost_items,
        found_items=found_items
    )


# Report item page
@app.route("/report", methods=["GET", "POST"])
def report():
    if request.method == "POST":

        item_name = request.form.get("item_name", "").strip()
        item_type = request.form.get("item_type", "").strip()
        description = request.form.get("description", "").strip()
        location = request.form.get("location", "").strip()
        contact = request.form.get("contact", "").strip()
        email_pattern = r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$'
        phone_pattern = r'^[6-9][0-9]{9}$'

        if not (re.match(email_pattern, contact) or re.match(phone_pattern, contact)):
            flash("Please enter a valid email or 10-digit mobile number.", "error")
            return redirect(url_for("report"))

        if not all([item_name, item_type, description, location, contact]):
            flash("Please fill in all the fields.", "error")
            return redirect(url_for("report"))
        if item_type not in ["Lost", "Found"]:
            flash("Please select a valid report type.", "error")
            return redirect(url_for("report"))

        if len(item_name) < 2 or len(item_name) > 50:
            flash("Item name must be between 2 and 50 characters.", "error")
            return redirect(url_for("report"))

        if len(description) < 5 or len(description) > 300:
            flash("Description must be between 5 and 300 characters.", "error")
            return redirect(url_for("report"))

        if len(location) < 2 or len(location) > 100:
            flash("Location must be between 2 and 100 characters.", "error")
            return redirect(url_for("report"))

        conn = sqlite3.connect(DATABASE)

        conn.execute("""
            INSERT INTO items
            (item_name, item_type, description, location, contact, created_at)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (item_name, item_type, description, location, contact))

        conn.commit()
        conn.close()

        flash("Your item report has been submitted successfully!", "success")
        return redirect(url_for("home"))

    return render_template("report.html")


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
