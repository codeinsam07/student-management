import csv
import io
import os
import re
import sqlite3
from functools import wraps
from flask import Flask, request, redirect, url_for, render_template, flash, session

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")  # Apna password yahan badlo
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "students.db")

# Yahan course, branch, year aur status ki list badal sakte ho
COURSES = ["B.Tech", "M.Tech", "BCA", "MCA", "B.Sc", "M.Sc", "B.Com", "BBA", "MBA", "Diploma"]
BRANCHES = ["Computer Science", "Electronics", "Electrical", "Mechanical", "Civil"]
YEARS = {
    "1st Year": ["1st Semester", "2nd Semester"],
    "2nd Year": ["3rd Semester", "4th Semester"],
    "3rd Year": ["5th Semester", "6th Semester"],
    "4th Year": ["7th Semester", "8th Semester"],
}
ALL_SEMESTERS = [s for sems in YEARS.values() for s in sems]
STATUSES = ["Ongoing", "Completed"]

# Session format: 2022-2026
SESSION_RE = re.compile(r"^\d{4}-\d{4}$")

FIELDS = ["roll_no", "registration_no", "name", "father_name", "mother_name", "course",
          "branch", "session", "year", "semester", "status", "phone", "address"]

# Ye fields khali chhodne par bhi save honge
OPTIONAL = {"mother_name", "phone"}

# Ye fields save hote waqt CAPITAL letters mein convert hongi
UPPER_FIELDS = {"roll_no", "registration_no", "name", "father_name", "mother_name", "address"}

LABELS = {
    "roll_no": "Roll Number",
    "registration_no": "Registration Number",
    "name": "Full Name",
    "father_name": "Father's Name",
    "mother_name": "Mother's Name",
    "course": "Course",
    "branch": "Branch",
    "session": "Session",
    "year": "Year",
    "semester": "Semester",
    "status": "Course Status",
    "phone": "Phone Number",
    "address": "Address",
}


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Table banata hai. Naye columns ho to bina data hataye add karta hai."""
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
            default = "Ongoing" if col == "status" else ""
            conn.execute(f"ALTER TABLE students ADD COLUMN {col} TEXT NOT NULL DEFAULT '{default}'")
    conn.commit()
    conn.close()


def get_form_data(form):
    data = {}
    for f in FIELDS:
        value = form.get(f, "").strip()
        data[f] = value.upper() if f in UPPER_FIELDS else value
    return data


def validate_student(data):
    errors = [f"{LABELS[f]} is required." for f in FIELDS
              if f not in OPTIONAL and not data[f]]

    if data["session"] and not SESSION_RE.match(data["session"]):
        errors.append("Session must be in format 2022-2026.")

    if data["phone"] and (not data["phone"].isdigit() or len(data["phone"]) != 10):
        errors.append("Phone number must be exactly 10 digits.")

    if data["course"] and data["course"] not in COURSES:
        errors.append("Please select a valid course.")

    if data["branch"] and data["branch"] not in BRANCHES:
        errors.append("Please select a valid branch.")

    if data["year"] and data["year"] not in YEARS:
        errors.append("Please select a valid year.")
    elif data["year"] and data["semester"] not in YEARS[data["year"]]:
        errors.append("Semester does not belong to the selected year.")

    if data["status"] and data["status"] not in STATUSES:
        errors.append("Please select a valid status.")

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
    roll = request.args.get("roll", "").strip().upper()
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
    branch = request.args.get("branch", "")
    year = request.args.get("year", "")
    semester = request.args.get("semester", "")
    status = request.args.get("status", "")
    sess_filter = request.args.get("session", "")

    sql = "SELECT * FROM students WHERE (name LIKE ? OR roll_no LIKE ? OR registration_no LIKE ?)"
    params = [f"%{q}%", f"%{q}%", f"%{q}%"]
    if branch:
        sql += " AND branch = ?"
        params.append(branch)
    if sess_filter:
        sql += " AND session = ?"
        params.append(sess_filter)
    if year:
        sql += " AND year = ?"
        params.append(year)
    if semester:
        sql += " AND semester = ?"
        params.append(semester)
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY roll_no"

    conn = get_db()
    students = conn.execute(sql, params).fetchall()
    total = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    completed_total = conn.execute(
        "SELECT COUNT(*) FROM students WHERE status = 'Completed'").fetchone()[0]
    ongoing_total = total - completed_total

    branch_counts = {r["branch"]: r["cnt"] for r in conn.execute(
        "SELECT branch, COUNT(*) AS cnt FROM students GROUP BY branch")}
    branch_completed = {r["branch"]: r["cnt"] for r in conn.execute(
        "SELECT branch, COUNT(*) AS cnt FROM students WHERE status = 'Completed' GROUP BY branch")}
    year_counts = {r["year"]: r["cnt"] for r in conn.execute(
        "SELECT year, COUNT(*) AS cnt FROM students GROUP BY year")}
    year_completed = {r["year"]: r["cnt"] for r in conn.execute(
        "SELECT year, COUNT(*) AS cnt FROM students WHERE status = 'Completed' GROUP BY year")}
    semester_counts = {r["semester"]: r["cnt"] for r in conn.execute(
        "SELECT semester, COUNT(*) AS cnt FROM students GROUP BY semester")}

    session_rows = conn.execute(
        "SELECT session, COUNT(*) AS total, "
        "SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END) AS completed "
        "FROM students WHERE session != '' GROUP BY session ORDER BY session DESC").fetchall()
    conn.close()

    sessions = []
    for r in session_rows:
        sessions.append({
            "session": r["session"],
            "total": r["total"],
            "completed": r["completed"] or 0,
            "ongoing": r["total"] - (r["completed"] or 0),
        })

    return render_template(
        "index.html",
        students=students, total=total, q=q,
        completed_total=completed_total, ongoing_total=ongoing_total,
        branch=branch, year=year, semester=semester, status=status,
        session_filter=sess_filter, sessions=sessions,
        branches=BRANCHES, years=YEARS, all_semesters=ALL_SEMESTERS, statuses=STATUSES,
        branch_counts=branch_counts, branch_completed=branch_completed,
        year_counts=year_counts, year_completed=year_completed,
        semester_counts=semester_counts,
    )


@app.route("/admin/group/<kind>")
@login_required
def group_list(kind):
    sess_filter = request.args.get("session", "")
    conn = get_db()

    if kind == "completed":
        cond = "status = 'Completed'"
        title = "Course Completed Students"
    elif kind == "ongoing":
        cond = "status != 'Completed'"
        title = "Ongoing Students"
    else:
        kind = "total"
        cond = "1 = 1"
        title = "All Students"

    params = []
    if sess_filter:
        cond += " AND session = ?"
        params.append(sess_filter)
        title += f" - Session {sess_filter}"

    rows = conn.execute(
        f"SELECT * FROM students WHERE {cond} ORDER BY roll_no", params).fetchall()
    conn.close()
    return render_template("group.html", students=rows, title=title, kind=kind)


@app.route("/admin/import", methods=["GET", "POST"])
@login_required
def import_students():
    if request.method == "GET":
        return render_template("import.html", result=None)

    file = request.files.get("csvfile")
    if not file or not file.filename.lower().endswith(".csv"):
        flash("Please upload a .csv file.", "error")
        return render_template("import.html", result=None)

    text = file.stream.read().decode("utf-8-sig", errors="ignore")
    reader = csv.DictReader(io.StringIO(text))

    added, errors = 0, []
    conn = get_db()
    for line_no, row in enumerate(reader, start=2):
        data = {f: (row.get(f) or "").strip() for f in FIELDS}
        for f in UPPER_FIELDS:
            data[f] = data[f].upper()
        if not data["status"]:
            data["status"] = "Ongoing"

        row_errors = validate_student(data)
        if row_errors:
            errors.append(f"Line {line_no} ({data['roll_no'] or 'no roll'}): " + "; ".join(row_errors))
            continue
        try:
            conn.execute(
                f"INSERT INTO students ({', '.join(FIELDS)}) "
                f"VALUES ({', '.join(['?'] * len(FIELDS))})",
                [data[f] for f in FIELDS],
            )
            added += 1
        except sqlite3.IntegrityError:
            errors.append(f"Line {line_no} ({data['roll_no']}): roll number already exists.")
    conn.commit()
    conn.close()

    flash(f"{added} students import ho gaye.", "success")
    return render_template("import.html", result={"added": added, "errors": errors})


@app.route("/add", methods=["GET", "POST"])
@login_required
def add_student():
    form_ctx = dict(title="Add New Student", action=url_for("add_student"),
                    years=YEARS, branches=BRANCHES, statuses=STATUSES, courses=COURSES)
    if request.method == "POST":
        data = get_form_data(request.form)
        errors = validate_student(data)
        if not errors:
            conn = get_db()
            try:
                conn.execute(
                    f"INSERT INTO students ({', '.join(FIELDS)}) "
                    f"VALUES ({', '.join(['?'] * len(FIELDS))})",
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
        return render_template("form.html", student=data, **form_ctx)

    return render_template("form.html", student={"status": "Ongoing"}, **form_ctx)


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
    form_ctx = dict(title="Edit Student", action=action,
                    years=YEARS, branches=BRANCHES, statuses=STATUSES, courses=COURSES)

    if request.method == "POST":
        data = get_form_data(request.form)
        errors = validate_student(data)
        if not errors:
            try:
                conn.execute(
                    f"UPDATE students SET {', '.join(f + ' = ?' for f in FIELDS)} WHERE id = ?",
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
        return render_template("form.html", student=data, **form_ctx)

    conn.close()
    return render_template("form.html", student=student, **form_ctx)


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