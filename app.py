import os
import sqlite3
from functools import wraps
from flask import Flask, request, redirect, url_for, render_template, flash, session

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-badal-dena")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "students.db")


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            roll_no TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            class_name TEXT,
            phone TEXT
        )
    """)
    conn.commit()
    conn.close()


def validate_student(form):
    errors = []
    roll_no = form.get("roll_no", "").strip()
    name = form.get("name", "").strip()
    phone = form.get("phone", "").strip()

    if not roll_no:
        errors.append("Roll number zaroori hai.")
    if not name:
        errors.append("Naam zaroori hai.")
    if phone and not phone.isdigit():
        errors.append("Phone mein sirf numbers hone chahiye.")
    return errors


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            flash("Pehle admin login karo.", "error")
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return wrapper


# ================= PUBLIC (sab ke liye) =================

@app.route("/")
def check():
    roll = request.args.get("roll", "").strip()
    student = None
    if roll:
        conn = get_db()
        student = conn.execute(
            "SELECT * FROM students WHERE roll_no = ?", (roll,)
        ).fetchone()
        conn.close()
    return render_template("check.html", roll=roll, student=student, searched=bool(roll))


# ================= ADMIN LOGIN =================

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if request.form.get("password") == ADMIN_PASSWORD:
            session["admin"] = True
            return redirect(url_for("admin_list"))
        flash("Password galat hai.", "error")
    return render_template("login.html")


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin", None)
    flash("Logout ho gaye.", "success")
    return redirect(url_for("check"))


# ================= ADMIN (login zaroori) =================

@app.route("/admin")
@login_required
def admin_list():
    q = request.args.get("q", "").strip()
    conn = get_db()
    students = conn.execute(
        "SELECT * FROM students WHERE name LIKE ? OR roll_no LIKE ? ORDER BY roll_no",
        (f"%{q}%", f"%{q}%"),
    ).fetchall()
    conn.close()
    return render_template("index.html", students=students, q=q)


@app.route("/add", methods=["GET", "POST"])
@login_required
def add_student():
    if request.method == "POST":
        errors = validate_student(request.form)
        if not errors:
            conn = get_db()
            try:
                conn.execute(
                    "INSERT INTO students (roll_no, name, class_name, phone) VALUES (?, ?, ?, ?)",
                    (request.form["roll_no"].strip(), request.form["name"].strip(),
                     request.form.get("class_name", "").strip(),
                     request.form.get("phone", "").strip()),
                )
                conn.commit()
                flash("Student add ho gaya!", "success")
                return redirect(url_for("admin_list"))
            except sqlite3.IntegrityError:
                errors.append("Ye roll number pehle se maujood hai.")
            finally:
                conn.close()

        for e in errors:
            flash(e, "error")
        return render_template("form.html", student=request.form,
                               title="Naya Student Add Karo", action=url_for("add_student"))

    return render_template("form.html", student={},
                           title="Naya Student Add Karo", action=url_for("add_student"))


@app.route("/edit/<int:student_id>", methods=["GET", "POST"])
@login_required
def edit_student(student_id):
    conn = get_db()
    student = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()

    if student is None:
        conn.close()
        flash("Student nahi mila.", "error")
        return redirect(url_for("admin_list"))

    if request.method == "POST":
        errors = validate_student(request.form)
        if not errors:
            try:
                conn.execute(
                    "UPDATE students SET roll_no = ?, name = ?, class_name = ?, phone = ? WHERE id = ?",
                    (request.form["roll_no"].strip(), request.form["name"].strip(),
                     request.form.get("class_name", "").strip(),
                     request.form.get("phone", "").strip(), student_id),
                )
                conn.commit()
                conn.close()
                flash("Student update ho gaya!", "success")
                return redirect(url_for("admin_list"))
            except sqlite3.IntegrityError:
                errors.append("Ye roll number kisi aur student ka hai.")

        conn.close()
        for e in errors:
            flash(e, "error")
        return render_template("form.html", student=request.form,
                               title="Student Edit Karo",
                               action=url_for("edit_student", student_id=student_id))

    conn.close()
    return render_template("form.html", student=student,
                           title="Student Edit Karo",
                           action=url_for("edit_student", student_id=student_id))


@app.route("/delete/<int:student_id>", methods=["POST"])
@login_required
def delete_student(student_id):
    conn = get_db()
    conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
    conn.commit()
    conn.close()
    flash("Student delete ho gaya.", "success")
    return redirect(url_for("admin_list"))


# Ye line deploy par bhi chalegi (sirf local nahi)
init_db()

if __name__ == "__main__":
    app.run(debug=True)