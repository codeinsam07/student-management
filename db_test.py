import sqlite3

conn = sqlite3.connect("students.db")
conn.execute("CREATE TABLE IF NOT EXISTS students (id INTEGER PRIMARY KEY, name TEXT, roll_no TEXT)")
conn.execute("INSERT INTO students (name, roll_no) VALUES ('Rahul', '101')")
conn.commit()

for row in conn.execute("SELECT * FROM students"):
    print(row)
conn.close()