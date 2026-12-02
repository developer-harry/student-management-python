# Flask မှ လိုအပ်တဲ့အရာတွေကို ယူသုံးမယ်။
from flask import Flask, jsonify, render_template, request, redirect, url_for
import hmac
import os

# ဒေတာတွေသိမ်းဖို့ SQLite ကို သုံးမယ်။
import sqlite3

# Flask app ကို ဖန်တီးမယ်။
app = Flask(__name__)
app.config["STUDENT_API_KEY"] = os.environ.get("STUDENT_API_KEY")
app.config["APP_ENV"] = os.environ.get("APP_ENV", "development")
DATABASE_PATH = os.path.abspath(
    os.environ.get("DATABASE_PATH", "students.db")
)


# အချက်အလက်ပြောင်းမယ့် တောင်းဆိုမှုတိုင်းမှာ API key စစ်မယ်။
@app.before_request
def protect_student_changes():
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return None

    api_key = app.config["STUDENT_API_KEY"]
    if not api_key:
        if app.config["APP_ENV"] == "production":
            return jsonify({"error": "Write access is not configured"}), 503
        return None

    supplied_key = request.headers.get("X-API-Key", "")
    authorization = request.authorization
    valid_api_key = hmac.compare_digest(supplied_key, api_key)
    valid_admin_login = (
        authorization is not None
        and authorization.username == "admin"
        and hmac.compare_digest(authorization.password or "", api_key)
    )

    if valid_api_key or valid_admin_login:
        return None

    if request.path.startswith("/api/"):
        return jsonify({"error": "A valid API key is required"}), 401

    return (
        "Sign in with the admin username and API key to make changes.",
        401,
        {"WWW-Authenticate": 'Basic realm="Student Management"'},
    )


# ဒေတာဘေ့စ်ကို ချိတ်ဆက်မယ်။
def connect_db():
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ဒေတာဘေ့စ်က ကျောင်းသားကို API အတွက် JSON ပုံစံပြောင်းမယ်။
def student_to_dict(student):
    return {
        "id": student["id"],
        "name": student["name"],
        "age": student["age"],
    }


# API က ပို့လာတဲ့ နာမည်နဲ့ အသက်ကို စစ်မယ်။
def read_student_data(require_all=False):
    if not request.is_json:
        return None, ({"error": "Content-Type must be application/json"}, 415)

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, ({"error": "Request body must be a JSON object"}, 400)

    allowed_fields = {"name", "age"}
    unknown_fields = set(data) - allowed_fields
    if unknown_fields:
        return None, ({"error": "Only name and age are allowed"}, 400)

    if require_all and not allowed_fields.issubset(data):
        return None, ({"error": "Both name and age are required"}, 400)

    if not data:
        return None, ({"error": "Provide a name or age to update"}, 400)

    if "name" in data:
        if not isinstance(data["name"], str) or not data["name"].strip():
            return None, ({"error": "Name must be a non-empty string"}, 400)
        data["name"] = data["name"].strip()

    if "age" in data:
        if type(data["age"]) is not int or data["age"] < 1:
            return None, ({"error": "Age must be a positive integer"}, 400)

    return data, None


# ကျောင်းသားစာရင်းအတွက် ဇယားကို ဖန်တီးမယ်။
conn = connect_db()
conn.execute("""
    CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        age INTEGER NOT NULL,
        image TEXT
    )
""")
student_columns = {
    column["name"] for column in conn.execute("PRAGMA table_info(students)").fetchall()
}
if "image" not in student_columns:
    conn.execute("ALTER TABLE students ADD COLUMN image TEXT")
conn.close()


# ပင်မစာမျက်နှာဖွင့်ရင် ကျောင်းသားစာရင်းကို သွားမယ်။
@app.route("/")
def home():
    return redirect(url_for("bootstrap_students"))


# ကျောင်းသားစာရင်းကို ရှာပြီး ပြမယ်။
@app.route("/bootstrap_students")
def bootstrap_students():
    # ရှာမယ့်နာမည်နဲ့ စာမျက်နှာနံပါတ်ကို ယူမယ်။
    search = request.args.get("search", "")
    page = request.args.get("page", 1, type=int)

    # စာမျက်နှာတစ်ခုမှာ ကျောင်းသား ၅ ယောက်ပြမယ်။
    per_page = 5
    offset = (page - 1) * per_page

    # ကိုက်ညီတဲ့ ကျောင်းသားအရေအတွက်နဲ့ စာမျက်နှာကိုတွက်မယ်။
    conn = connect_db()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT COUNT(*) FROM students WHERE name LIKE ?", ("%" + search + "%",)
    )

    total = cursor.fetchone()[0]
    total_pages = (total + per_page - 1) // per_page

    # ဒီစာမျက်နှာမှာပြမယ့် ကျောင်းသားတွေကိုယူမယ်။
    cursor.execute(
        """
        SELECT * FROM students
        WHERE name LIKE ?
        LIMIT ? OFFSET ?
        """,
        ("%" + search + "%", per_page, offset),
    )

    students = cursor.fetchall()
    conn.close()

    # ကျောင်းသားစာရင်းကို ဝဘ်စာမျက်နှာမှာပြမယ်။
    return render_template(
        "bootstrap_students.html",
        students=students,
        search=search,
        page=page,
        total_pages=total_pages,
    )


# ကျောင်းသားအသစ်ထည့်မယ်။
@app.route("/bootstrap_add", methods=["GET", "POST"])
def bootstrap_add():
    if request.method == "POST":
        # ဖောင်ထဲက နာမည်နဲ့ အသက်ကို သိမ်းမယ်။
        name = request.form["name"]
        age = request.form["age"]

        conn = connect_db()
        conn.execute("INSERT INTO students (name, age) VALUES (?, ?)", (name, age))
        conn.commit()
        conn.close()

        return redirect(url_for("bootstrap_students"))

    # ကျောင်းသားအသစ်ထည့်ဖို့ ဖောင်ပြမယ်။
    return render_template("bootstrap_add.html")


# ကျောင်းသားအချက်အလက်ကို ပြင်မယ်။
@app.route("/bootstrap_edit/<int:student_id>", methods=["GET", "POST"])
def bootstrap_edit(student_id):
    conn = connect_db()
    cursor = conn.cursor()

    if request.method == "POST":
        # ပြင်ထားတဲ့ နာမည်နဲ့ အသက်ကို သိမ်းမယ်။
        name = request.form["name"]
        age = request.form["age"]

        cursor.execute(
            "UPDATE students SET name = ?, age = ? WHERE id = ?",
            (name, age, student_id),
        )

        conn.commit()
        conn.close()

        return redirect(url_for("bootstrap_students"))

    # ပြင်မယ့် ကျောင်းသားကို ရှာမယ်။
    cursor.execute("SELECT * FROM students WHERE id = ?", (student_id,))

    student = cursor.fetchone()
    conn.close()

    if student is None:
        return "Student not found", 404

    # ကျောင်းသားအချက်အလက်ကို ဖောင်မှာပြမယ်။
    return render_template("bootstrap_edit.html", student=student)


# ကျောင်းသားကို ဖျက်မယ်။
@app.route("/bootstrap_delete/<int:student_id>", methods=["POST"])
def bootstrap_delete(student_id):
    conn = connect_db()
    conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
    conn.commit()
    conn.close()

    return redirect(url_for("bootstrap_students"))


# ကျောင်းသားစာရင်းအကျဉ်းကို ပြမယ်။
@app.route("/bootstrap_dashboard")
def bootstrap_dashboard():
    conn = connect_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            COUNT(*),
            AVG(age),
            MIN(age),
            MAX(age)
        FROM students
    """)

    stats = cursor.fetchone()
    conn.close()

    # အရေအတွက်နဲ့ အသက်စာရင်းကို ဒက်ရှ်ဘုတ်မှာပြမယ်။
    return render_template(
        "bootstrap_dashboard.html",
        total=stats[0],
        average=round(stats[1] or 0, 1),
        youngest=stats[2] or 0,
        oldest=stats[3] or 0,
    )


# ကျောင်းသားအားလုံးကို ပြမယ်၊ ဒါမှမဟုတ် ကျောင်းသားအသစ် ထည့်မယ်။
@app.route("/api/students", methods=["GET", "POST"])
def api_students():
    if request.method == "GET":
        conn = connect_db()
        students = conn.execute(
            "SELECT id, name, age FROM students ORDER BY id"
        ).fetchall()
        conn.close()
        return jsonify([student_to_dict(student) for student in students])

    data, error = read_student_data(require_all=True)
    if error:
        return jsonify(error[0]), error[1]

    conn = connect_db()
    cursor = conn.execute(
        "INSERT INTO students (name, age) VALUES (?, ?)",
        (data["name"], data["age"]),
    )
    student_id = cursor.lastrowid
    conn.commit()
    student = conn.execute(
        "SELECT id, name, age FROM students WHERE id = ?", (student_id,)
    ).fetchone()
    conn.close()

    response = jsonify(student_to_dict(student))
    response.status_code = 201
    response.headers["Location"] = url_for("api_student", student_id=student_id)
    return response


# ID နဲ့ ကျောင်းသားတစ်ယောက်ကို ရှာ၊ ပြင်၊ ဒါမှမဟုတ် ဖျက်မယ်။
@app.route(
    "/api/students/<int:student_id>",
    methods=["GET", "PUT", "PATCH", "DELETE"],
)
def api_student(student_id):
    conn = connect_db()
    student = conn.execute(
        "SELECT id, name, age FROM students WHERE id = ?", (student_id,)
    ).fetchone()

    if student is None:
        conn.close()
        return jsonify({"error": "Student not found"}), 404

    if request.method == "GET":
        conn.close()
        return jsonify(student_to_dict(student))

    if request.method == "DELETE":
        conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
        conn.commit()
        conn.close()
        return "", 204

    data, error = read_student_data(require_all=request.method == "PUT")
    if error:
        conn.close()
        return jsonify(error[0]), error[1]

    name = data.get("name", student["name"])
    age = data.get("age", student["age"])
    conn.execute(
        "UPDATE students SET name = ?, age = ? WHERE id = ?",
        (name, age, student_id),
    )
    conn.commit()
    updated_student = conn.execute(
        "SELECT id, name, age FROM students WHERE id = ?", (student_id,)
    ).fetchone()
    conn.close()
    return jsonify(student_to_dict(updated_student))


# ဒီဖိုင်ကို run လုပ်ရင် ဝဘ်ဆိုက်စမယ်။
if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        debug=app.config["APP_ENV"] != "production",
        port=int(os.environ.get("PORT", "8081")),
    )
