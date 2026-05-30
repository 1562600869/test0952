import json
import os
import re
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = 5182


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _serve_static(self, path):
        if path == "/" or path == "":
            path = "/index.html"
        filepath = os.path.join(BASE_DIR, path.lstrip("/"))
        if not os.path.isfile(filepath):
            self.send_response(404)
            self.end_headers()
            return
        ext = os.path.splitext(filepath)[1]
        mime = {
            ".html": "text/html; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".png": "image/png",
            ".ico": "image/x-icon",
        }.get(ext, "application/octet-stream")
        with open(filepath, "rb") as f:
            content = f.read()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        routes = [
            (r"^/api/students$", self._get_students),
            (r"^/api/students/(\d+)$", self._get_student),
            (r"^/api/works$", self._get_works),
            (r"^/api/works/(\d+)$", self._get_work),
            (r"^/api/stats/direction$", self._get_direction_stats),
        ]

        for pattern, handler in routes:
            m = re.match(pattern, path)
            if m:
                handler(m, qs)
                return

        self._serve_static(path)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_body()

        routes = [
            (r"^/api/students$", self._create_student),
            (r"^/api/works$", self._create_work),
            (r"^/api/processes$", self._create_process),
        ]

        for pattern, handler in routes:
            m = re.match(pattern, path)
            if m:
                handler(body)
                return

        self.send_response(404)
        self.end_headers()

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_body()

        routes = [
            (r"^/api/students/(\d+)$", self._update_student),
            (r"^/api/works/(\d+)$", self._update_work),
        ]

        for pattern, handler in routes:
            m = re.match(pattern, path)
            if m:
                handler(m, body)
                return

        self.send_response(404)
        self.end_headers()

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path

        routes = [
            (r"^/api/students/(\d+)$", self._delete_student),
            (r"^/api/works/(\d+)$", self._delete_work),
            (r"^/api/processes/(\d+)$", self._delete_process),
        ]

        for pattern, handler in routes:
            m = re.match(pattern, path)
            if m:
                handler(m)
                return

        self.send_response(404)
        self.end_headers()

    def _get_students(self, m, qs):
        self._send_json(db.list_students())

    def _get_student(self, m, qs):
        s = db.get_student(int(m.group(1)))
        if s:
            self._send_json(s)
        else:
            self._send_json({"error": "not found"}, 404)

    def _create_student(self, body):
        try:
            sid = db.add_student(
                body.get("nickname", ""),
                body.get("direction", ""),
                body.get("join_date", ""),
            )
            self._send_json({"id": sid}, 201)
        except db.ValidationError as e:
            self._send_json({"error": str(e)}, 400)

    def _update_student(self, m, body):
        try:
            db.update_student(
                int(m.group(1)),
                body.get("nickname", ""),
                body.get("direction", ""),
                body.get("join_date", ""),
            )
            self._send_json({"ok": True})
        except db.ValidationError as e:
            self._send_json({"error": str(e)}, 400)

    def _delete_student(self, m):
        db.delete_student(int(m.group(1)))
        self._send_json({"ok": True})

    def _get_works(self, m, qs):
        student_id = qs.get("student_id", [None])[0]
        self._send_json(db.list_works(student_id=int(student_id) if student_id else None))

    def _get_work(self, m, qs):
        w = db.get_work(int(m.group(1)))
        if w:
            self._send_json(w)
        else:
            self._send_json({"error": "not found"}, 404)

    def _create_work(self, body):
        try:
            wid = db.add_work(
                body.get("student_id"),
                body.get("name", ""),
                body.get("base_material", ""),
                body.get("start_date", ""),
                body.get("expected_end_date", ""),
            )
            self._send_json({"id": wid}, 201)
        except db.ValidationError as e:
            self._send_json({"error": str(e)}, 400)

    def _update_work(self, m, body):
        try:
            db.update_work(
                int(m.group(1)),
                body.get("name", ""),
                body.get("base_material", ""),
                body.get("start_date", ""),
                body.get("expected_end_date", ""),
            )
            self._send_json({"ok": True})
        except db.ValidationError as e:
            self._send_json({"error": str(e)}, 400)

    def _delete_work(self, m):
        db.delete_work(int(m.group(1)))
        self._send_json({"ok": True})

    def _create_process(self, body):
        try:
            pid = db.add_process(
                body.get("work_id"),
                body.get("step", ""),
                body.get("completed_date", ""),
            )
            self._send_json({"id": pid}, 201)
        except db.ValidationError as e:
            self._send_json({"error": str(e)}, 400)

    def _delete_process(self, m):
        db.delete_process(int(m.group(1)))
        self._send_json({"ok": True})

    def _get_direction_stats(self, m, qs):
        self._send_json(db.direction_stats())


def main():
    db.init_db()
    server = HTTPServer(("127.0.0.1", PORT), Handler)
    print(f"漆艺工作坊管理工具已启动: http://localhost:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止")
        server.server_close()


if __name__ == "__main__":
    main()
