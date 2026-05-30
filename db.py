import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lacquer.db")

STEPS = ["批灰", "上底漆", "打磨", "装饰", "推光"]
DIRECTIONS = ["推光漆", "螺钿", "彩绘", "雕漆"]
MATERIALS = ["木胎", "陶胎", "布胎", "金属胎"]


class ValidationError(Exception):
    pass


def validate_direction(direction):
    if direction not in DIRECTIONS:
        raise ValidationError(f"学习方向必须是以下之一: {', '.join(DIRECTIONS)}")


def validate_material(material):
    if material not in MATERIALS:
        raise ValidationError(f"胎体材料必须是以下之一: {', '.join(MATERIALS)}")


def validate_step(step):
    if step not in STEPS:
        raise ValidationError(f"工序必须是以下之一: {', '.join(STEPS)}")


def validate_date_order(start_date, end_date):
    if end_date and start_date:
        try:
            s = datetime.strptime(start_date, "%Y-%m-%d")
            e = datetime.strptime(end_date, "%Y-%m-%d")
            if e < s:
                raise ValidationError("预计完成日期必须晚于开始日期")
        except ValueError:
            pass


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nickname TEXT NOT NULL,
            direction TEXT NOT NULL,
            join_date TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS works (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            base_material TEXT NOT NULL,
            start_date TEXT NOT NULL,
            expected_end_date TEXT,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS processes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            work_id INTEGER NOT NULL,
            step TEXT NOT NULL,
            completed_date TEXT NOT NULL,
            FOREIGN KEY (work_id) REFERENCES works(id) ON DELETE CASCADE
        );
    """)
    conn.commit()
    conn.close()


def add_student(nickname, direction, join_date):
    validate_direction(direction)
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO students (nickname, direction, join_date) VALUES (?, ?, ?)",
        (nickname, direction, join_date),
    )
    conn.commit()
    sid = c.lastrowid
    conn.close()
    return sid


def list_students():
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, nickname, direction, join_date FROM students ORDER BY id"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_student(sid):
    conn = get_conn()
    row = conn.execute(
        "SELECT id, nickname, direction, join_date FROM students WHERE id=?", (sid,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def update_student(sid, nickname, direction, join_date):
    validate_direction(direction)
    conn = get_conn()
    conn.execute(
        "UPDATE students SET nickname=?, direction=?, join_date=? WHERE id=?",
        (nickname, direction, join_date, sid),
    )
    conn.commit()
    conn.close()


def delete_student(sid):
    conn = get_conn()
    conn.execute("DELETE FROM students WHERE id=?", (sid,))
    conn.commit()
    conn.close()


def add_work(student_id, name, base_material, start_date, expected_end_date):
    validate_material(base_material)
    validate_date_order(start_date, expected_end_date)
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO works (student_id, name, base_material, start_date, expected_end_date) VALUES (?, ?, ?, ?, ?)",
        (student_id, name, base_material, start_date, expected_end_date),
    )
    conn.commit()
    wid = c.lastrowid
    conn.close()
    return wid


def list_works(student_id=None):
    conn = get_conn()
    if student_id:
        rows = conn.execute(
            "SELECT w.*, s.nickname AS student_nickname, s.direction FROM works w JOIN students s ON w.student_id=s.id WHERE w.student_id=? ORDER BY w.id",
            (student_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT w.*, s.nickname AS student_nickname, s.direction FROM works w JOIN students s ON w.student_id=s.id ORDER BY w.id"
        ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["progress"] = _work_progress(conn, d["id"])
        result.append(d)
    conn.close()
    return result


def get_work(wid):
    conn = get_conn()
    row = conn.execute(
        "SELECT w.*, s.nickname AS student_nickname, s.direction FROM works w JOIN students s ON w.student_id=s.id WHERE w.id=?",
        (wid,),
    ).fetchone()
    if not row:
        conn.close()
        return None
    d = dict(row)
    d["progress"] = _work_progress(conn, d["id"])
    d["processes"] = [
        dict(r)
        for r in conn.execute(
            "SELECT id, step, completed_date FROM processes WHERE work_id=? ORDER BY id",
            (wid,),
        ).fetchall()
    ]
    conn.close()
    return d


def update_work(wid, name, base_material, start_date, expected_end_date):
    validate_material(base_material)
    validate_date_order(start_date, expected_end_date)
    conn = get_conn()
    conn.execute(
        "UPDATE works SET name=?, base_material=?, start_date=?, expected_end_date=? WHERE id=?",
        (name, base_material, start_date, expected_end_date, wid),
    )
    conn.commit()
    conn.close()


def delete_work(wid):
    conn = get_conn()
    conn.execute("DELETE FROM processes WHERE work_id=?", (wid,))
    conn.execute("DELETE FROM works WHERE id=?", (wid,))
    conn.commit()
    conn.close()


def _work_progress(conn, wid):
    completed = conn.execute(
        "SELECT step FROM processes WHERE work_id=?", (wid,)
    ).fetchall()
    completed_steps = {r["step"] for r in completed}
    done = sum(1 for s in STEPS if s in completed_steps)
    return {"done": done, "total": len(STEPS), "steps": STEPS, "completed_steps": list(completed_steps)}


def add_process(work_id, step, completed_date):
    validate_step(step)
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO processes (work_id, step, completed_date) VALUES (?, ?, ?)",
        (work_id, step, completed_date),
    )
    conn.commit()
    pid = c.lastrowid
    conn.close()
    return pid


def delete_process(pid):
    conn = get_conn()
    conn.execute("DELETE FROM processes WHERE id=?", (pid,))
    conn.commit()
    conn.close()


def direction_stats():
    conn = get_conn()
    rows = conn.execute(
        """
        SELECT s.direction,
               COUNT(w.id) AS total_works,
               AVG(CAST(julianday(p2.last_date) - julianday(w.start_date) AS REAL)) AS avg_days
        FROM students s
        JOIN works w ON w.student_id = s.id
        JOIN (
            SELECT work_id, MAX(completed_date) AS last_date
            FROM processes
            GROUP BY work_id
        ) p2 ON p2.work_id = w.id
        WHERE w.start_date IS NOT NULL AND p2.last_date IS NOT NULL
        GROUP BY s.direction
        """
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
