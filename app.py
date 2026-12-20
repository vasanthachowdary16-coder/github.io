
from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3
import os
import uuid
from werkzeug.utils import secure_filename

app = Flask(__name__)

# Admin login settings
app.secret_key = "change-this-to-a-long-random-secret-key"
ADMIN_USERNAME = "communityadmin"
ADMIN_PASSWORD = "Community@2026"

# Project folders
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "community.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# Create database
def create_database():
    conn = sqlite3.connect(DATABASE)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            location TEXT NOT NULL,
            photo TEXT,
            status TEXT DEFAULT 'Pending'
        )
    """)

    columns = conn.execute(
        "PRAGMA table_info(complaints)"
    ).fetchall()

    column_names = [column[1] for column in columns]

    if "status" not in column_names:
        conn.execute("""
            ALTER TABLE complaints
            ADD COLUMN status TEXT DEFAULT 'Pending'
        """)

    conn.commit()
    conn.close()


# Home page
@app.route("/")
def home():
    return render_template("index.html")


# View all complaints
@app.route("/complaints")
def view_complaints():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    complaints = conn.execute(
        "SELECT * FROM complaints ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template(
        "complaints.html",
        complaints=complaints
    )


# Individual complaint details
@app.route("/complaint/<int:complaint_id>")
def complaint_details(complaint_id):
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    complaint = conn.execute(
        "SELECT * FROM complaints WHERE id = ?",
        (complaint_id,)
    ).fetchone()

    conn.close()

    if complaint is None:
        return "Complaint not found!", 404

    return render_template(
        "complaint_detail.html",
        complaint=complaint
    )


# Page 2 - Report a Problem
@app.route("/report")
def report():
    return render_template("report.html")


# Page 5 - Track Complaint
@app.route("/track", methods=["GET", "POST"])
def track():
    complaint = None
    searched = False

    if request.method == "POST":
        complaint_id = request.form.get("complaint_id")
        searched = True

        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row

        complaint = conn.execute(
            "SELECT * FROM complaints WHERE id = ?",
            (complaint_id,)
        ).fetchone()

        conn.close()

    return render_template(
        "track.html",
        complaint=complaint,
        searched=searched
    )


# Page 3 - Review Complaint
@app.route("/review", methods=["POST"])
def review():
    username = request.form.get("username", "").strip()
    category = request.form.get("category", "").strip()
    description = request.form.get("description", "").strip()
    location = request.form.get("location", "").strip()

    if not username or not category or not description or not location:
        return "Please fill in all required fields.", 400

    # Handle uploaded photo
    photo = request.files.get("photo")
    filename = ""

    if photo and photo.filename:
        original_name = secure_filename(photo.filename)
        extension = os.path.splitext(original_name)[1].lower()

        if extension not in [".jpg", ".jpeg", ".png", ".webp"]:
            return "Please upload a JPG, JPEG, PNG or WEBP image.", 400

        filename = str(uuid.uuid4()) + extension
        photo.save(os.path.join(UPLOAD_FOLDER, filename))

    # Store complaint details temporarily
    session["pending_complaint"] = {
        "username": username,
        "category": category,
        "description": description,
        "location": location,
        "photo": filename
    }

    return render_template(
        "review.html",
        username=username,
        category=category,
        description=description,
        location=location,
        photo=filename
    )


# Page 4 - Submit Confirmed Complaint
@app.route("/submit", methods=["POST"])
def submit():
    complaint = session.get("pending_complaint")

    if not complaint:
        return redirect(url_for("report"))

    conn = sqlite3.connect(DATABASE)

    conn.execute("""
        INSERT INTO complaints
        (username, category, description, location, photo, status)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        complaint["username"],
        complaint["category"],
        complaint["description"],
        complaint["location"],
        complaint["photo"],
        "Pending"
    ))

    conn.commit()
    conn.close()

    session.pop("pending_complaint", None)

    return render_template("success.html")


# Admin login
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session["admin"] = True
            return redirect(url_for("admin"))

        return render_template(
            "admin_login.html",
            error="Invalid username or password!"
        )

    return render_template("admin_login.html")


# Admin dashboard
@app.route("/admin")
def admin():
    if not session.get("admin"):
        return redirect(url_for("admin_login"))

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    complaints = conn.execute(
        "SELECT * FROM complaints ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template(
        "admin.html",
        complaints=complaints
    )


# Update complaint status
@app.route("/admin/update/<int:complaint_id>", methods=["POST"])
def update_status(complaint_id):
    if not session.get("admin"):
        return redirect(url_for("admin_login"))

    status = request.form.get("status")

    if status not in ["Pending", "In Progress", "Resolved"]:
        return "Invalid status!", 400

    conn = sqlite3.connect(DATABASE)

    conn.execute(
        "UPDATE complaints SET status = ? WHERE id = ?",
        (status, complaint_id)
    )

    conn.commit()
    conn.close()

    return redirect(url_for("admin"))


# Delete complaint
@app.route("/admin/delete/<int:complaint_id>", methods=["POST"])
def delete_complaint(complaint_id):

    # Only admin can delete complaints
    if not session.get("admin"):
        return redirect(url_for("admin_login"))

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    complaint = conn.execute(
        "SELECT photo FROM complaints WHERE id = ?",
        (complaint_id,)
    ).fetchone()

    if complaint is not None:

        photo = complaint["photo"]

        # Delete complaint from database
        conn.execute(
            "DELETE FROM complaints WHERE id = ?",
            (complaint_id,)
        )

        conn.commit()

        # Delete uploaded photo if it exists
        if photo:
            photo_path = os.path.join(
                UPLOAD_FOLDER,
                os.path.basename(photo)
            )

            if os.path.isfile(photo_path):
                os.remove(photo_path)

    conn.close()

    return redirect(url_for("admin"))


# Admin logout
@app.route("/admin/logout")
def admin_logout():
    session.pop("admin", None)
    return redirect(url_for("admin_login"))


# Complaint Statistics
@app.route("/statistics")
def statistics():
    conn = sqlite3.connect(DATABASE)

    total = conn.execute(
        "SELECT COUNT(*) FROM complaints"
    ).fetchone()[0]

    pending = conn.execute(
        "SELECT COUNT(*) FROM complaints WHERE status = 'Pending'"
    ).fetchone()[0]

    in_progress = conn.execute(
        "SELECT COUNT(*) FROM complaints WHERE status = 'In Progress'"
    ).fetchone()[0]

    resolved = conn.execute(
        "SELECT COUNT(*) FROM complaints WHERE status = 'Resolved'"
    ).fetchone()[0]

    conn.close()

    return render_template(
        "statistics.html",
        total=total,
        pending=pending,
        in_progress=in_progress,
        resolved=resolved
    )


# Run application
if __name__ == "__main__":
    create_database()
    app.run(debug=True, use_reloader=False)
