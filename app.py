import os
import sqlite3
from functools import wraps
from flask import Flask, request, redirect, url_for, render_template, flash, session

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")  # Apna password yahan badlo
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "students.db")

FIELDS = ["roll_no", "name", "father_name", "mother_name", "course", "branch", "phone", "address"]
LABELS = {
    "roll_no": "Roll Number",
    "name": "Full Name",
    "father_name": "Father's Name",
    "mother_name": "Mother's Name",
    "course": "Course",
    "branch": "Branch",
    "phone": "Phone Number",
    "address": "Address",
}


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Table banata hai aur agar naye columns chahiye to bina data hataye add karta hai."""
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            roll_no TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL DEFAULT ''
        )
    """)
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(students)")}
    for col in FIELDS:
        if col not in existing:
            conn.execute(f"ALTER TABLE students ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
    conn.commit()
    conn.close()


def get_form_data(form):
    return {f: form.get(f, "").strip() for f in FIELDS}


def validate_student(data):
    errors = [f"{LABELS[f]} is required." for f in FIELDS if not data[f]]
    if data["phone"] and (not data["phone"].isdigit() or len(data["phone"]) != 10):
        errors.append("Phone number must be exactly 10 digits.")
    return errors


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            flash("Please log in as admin first.", "error")
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return wrapper


# ================= PUBLIC =================

@app.route("/")
def check():
    roll = request.args.get("roll", "").strip()
    student = None
    if roll:
        conn = get_db()
        student = conn.execute("SELECT * FROM students WHERE roll_no = ?", (roll,)).fetchone()
        conn.close()
    return render_template("check.html", roll=roll, student=student, searched=bool(roll))


# ================= ADMIN LOGIN =================

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if request.form.get("password") == ADMIN_PASSWORD:
            session["admin"] = True
            return redirect(url_for("admin_list"))
        flash("Incorrect password.", "error")
    return render_template("login.html")


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin", None)
    flash("You have been logged out.", "success")
    return redirect(url_for("check"))


# ================= ADMIN (login required) =================

@app.route("/admin")
@login_required
def admin_list():
    q = request.args.get("q", "").strip()
    conn = get_db()
    students = conn.execute(
        "SELECT * FROM students WHERE name LIKE ? OR roll_no LIKE ? ORDER BY roll_no",
        (f"%{q}%", f"%{q}%"),
    ).fetchall()
    total = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    conn.close()
    return render_template("index.html", students=students, total=total, q=q)


@app.route("/add", methods=["GET", "POST"])
@login_required
def add_student():
    if request.method == "POST":
        data = get_form_data(request.form)
        errors = validate_student(data)
        if not errors:
            conn = get_db()
            try:
                conn.execute(
                    "INSERT INTO students (roll_no, name, father_name, mother_name, course, branch, phone, address) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [data[f] for f in FIELDS],
                )
                conn.commit()
                flash("Student added successfully.", "success")
                return redirect(url_for("admin_list"))
            except sqlite3.IntegrityError:
                errors.append("This roll number already exists.")
            finally:
                conn.close()

        for e in errors:
            flash(e, "error")
        return render_template("form.html", student=data,
                               title="Add New Student", action=url_for("add_student"))

    return render_template("form.html", student={},
                           title="Add New Student", action=url_for("add_student"))


@app.route("/edit/<int:student_id>", methods=["GET", "POST"])
@login_required
def edit_student(student_id):
    conn = get_db()
    student = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
    if student is None:
        conn.close()
        flash("Student not found.", "error")
        return redirect(url_for("admin_list"))

    action = url_for("edit_student", student_id=student_id)

    if request.method == "POST":
        data = get_form_data(request.form)
        errors = validate_student(data)
        if not errors:
            try:
                conn.execute(
                    "UPDATE students SET roll_no = ?, name = ?, father_name = ?, mother_name = ?, "
                    "course = ?, branch = ?, phone = ?, address = ? WHERE id = ?",
                    [data[f] for f in FIELDS] + [student_id],
                )
                conn.commit()
                conn.close()
                flash("Student updated successfully.", "success")
                return redirect(url_for("admin_list"))
            except sqlite3.IntegrityError:
                errors.append("This roll number belongs to another student.")

        conn.close()
        for e in errors:
            flash(e, "error")
        return render_template("form.html", student=data, title="Edit Student", action=action)

    conn.close()
    return render_template("form.html", student=student, title="Edit Student", action=action)


@app.route("/delete/<int:student_id>", methods=["POST"])
@login_required
def delete_student(student_id):
    conn = get_db()
    conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
    conn.commit()
    conn.close()
    flash("Student deleted.", "success")
    return redirect(url_for("admin_list"))


# Server start hote hi table check/update ho jaati hai
init_db()

if __name__ == "__main__":
    app.run(debug=True)