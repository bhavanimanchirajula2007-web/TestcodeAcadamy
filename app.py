"""HTTP server and REST API entry point for Student Task Management System."""

import argparse
import json
import mimetypes
import os
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from admin import (
    AdminError,
    delete_student_account,
    get_admin_overview,
    update_student_role,
)
from auth import (
    AuthError,
    SESSION_DURATION_DAYS,
    ensure_default_admin,
    get_student_by_session,
    login_student,
    logout_session,
    register_student,
)
from db import init_db
from tasks import (
    TaskError,
    VALID_CATEGORIES,
    create_task,
    delete_task,
    export_tasks_csv,
    get_dashboard_summary,
    get_task,
    list_tasks,
    seed_sample_tasks,
    update_task,
)

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
SESSION_COOKIE_NAME = "stms_session"


class STMSHandler(BaseHTTPRequestHandler):
    """REST API and static file request handler."""

    db_path: Optional[str] = None

    def log_message(self, format: str, *args: Any) -> None:
        """Suppress noisy default stderr logging during tests when quiet."""
        if os.environ.get("STMS_QUIET") == "1":
            return
        super().log_message(format, *args)

    def _send_json(
        self,
        status_code: int,
        payload: Dict[str, Any],
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Dict[str, Any]:
        length_header = self.headers.get("Content-Length", "0")
        try:
            length = int(length_header)
        except ValueError:
            raise AuthError("Invalid Content-Length header.")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise AuthError("Request body must be valid JSON.")
        if not isinstance(data, dict):
            raise AuthError("JSON body must be an object.")
        return data

    def _get_session_token(self) -> Optional[str]:
        cookie_header = self.headers.get("Cookie")
        if not cookie_header:
            return None
        jar = cookies.SimpleCookie()
        jar.load(cookie_header)
        morsel = jar.get(SESSION_COOKIE_NAME)
        return morsel.value if morsel else None

    def _require_student(self) -> Optional[Dict[str, Any]]:
        token = self._get_session_token()
        student = get_student_by_session(token, db_path=self.db_path)
        if not student:
            self._send_json(401, {"error": "Authentication required. Please log in."})
            return None
        return student

    def _require_admin(self) -> Optional[Dict[str, Any]]:
        student = self._require_student()
        if not student:
            return None
        if student.get("role") != "admin":
            self._send_json(403, {"error": "Admin access required."})
            return None
        return student

    def _build_session_cookie(self, token: str, max_age: int) -> str:
        return (
            f"{SESSION_COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Lax; "
            f"Max-Age={max_age}"
        )

    def _serve_static(self, path: str) -> None:
        rel_path = "index.html" if path in ("", "/") else path.lstrip("/")
        safe_path = os.path.normpath(os.path.join(STATIC_DIR, rel_path))
        if not safe_path.startswith(STATIC_DIR) or not os.path.isfile(safe_path):
            self._send_json(404, {"error": "Resource not found."})
            return

        mime_type, _ = mimetypes.guess_type(safe_path)
        if not mime_type:
            mime_type = "application/octet-stream"
        with open(safe_path, "rb") as f:
            content = f.read()

        self.send_response(200)
        self.send_header("Content-Type", f"{mime_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if not path.startswith("/api/"):
            self._serve_static(path)
            return

        if path == "/api/health":
            self._send_json(200, {"status": "ok"})
            return

        if path == "/api/auth/me":
            student = self._require_student()
            if student:
                self._send_json(
                    200, {"student": student, "categories": VALID_CATEGORIES}
                )
            return

        if path == "/api/admin/overview":
            admin = self._require_admin()
            if not admin:
                return
            qs = parse_qs(parsed.query)
            overview = get_admin_overview(
                search=qs.get("search", [""])[0], db_path=self.db_path
            )
            self._send_json(200, overview)
            return

        if path == "/api/dashboard":
            student = self._require_student()
            if not student:
                return
            summary = get_dashboard_summary(student["id"], db_path=self.db_path)
            self._send_json(200, summary)
            return

        if path == "/api/tasks/seed":
            student = self._require_student()
            if not student:
                return
            created = seed_sample_tasks(student["id"], db_path=self.db_path)
            self._send_json(
                201,
                {
                    "tasks": created,
                    "message": f"Added {len(created)} sample academic & personal tasks.",
                },
            )
            return

        if path == "/api/tasks":
            student = self._require_student()
            if not student:
                return
            qs = parse_qs(parsed.query)
            tasks = list_tasks(
                student_id=student["id"],
                search=qs.get("search", [""])[0],
                category=qs.get("category", [""])[0],
                priority=qs.get("priority", [""])[0],
                status=qs.get("status", [""])[0],
                sort_by=qs.get("sort", ["due_date"])[0],
                db_path=self.db_path,
            )
            self._send_json(200, {"tasks": tasks})
            return

        if path == "/api/tasks/export":
            student = self._require_student()
            if not student:
                return
            csv_body = export_tasks_csv(student["id"], db_path=self.db_path).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header(
                "Content-Disposition", 'attachment; filename="student_tasks.csv"'
            )
            self.send_header("Content-Length", str(len(csv_body)))
            self.end_headers()
            self.wfile.write(csv_body)
            return

        if path.startswith("/api/tasks/"):
            student = self._require_student()
            if not student:
                return
            task_id = self._parse_task_id(path)
            if task_id is None:
                return
            try:
                task = get_task(student["id"], task_id, db_path=self.db_path)
                self._send_json(200, {"task": task})
            except TaskError as exc:
                self._send_json(exc.status_code, {"error": str(exc)})
            return

        self._send_json(404, {"error": "API endpoint not found."})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json_body()
        except AuthError as exc:
            self._send_json(exc.status_code, {"error": str(exc)})
            return

        if path == "/api/auth/register":
            try:
                student = register_student(
                    full_name=body.get("full_name", ""),
                    email=body.get("email", ""),
                    password=body.get("password", ""),
                    student_code=body.get("student_code", ""),
                    db_path=self.db_path,
                )
                session_data = login_student(
                    email=body.get("email", ""),
                    password=body.get("password", ""),
                    db_path=self.db_path,
                )
                cookie_val = self._build_session_cookie(
                    session_data["token"], SESSION_DURATION_DAYS * 86400
                )
                self._send_json(
                    201,
                    {
                        "message": "Registration successful.",
                        "student": student,
                        "categories": VALID_CATEGORIES,
                    },
                    extra_headers={"Set-Cookie": cookie_val},
                )
            except AuthError as exc:
                self._send_json(exc.status_code, {"error": str(exc)})
            return

        if path == "/api/auth/login":
            try:
                session_data = login_student(
                    email=body.get("email", ""),
                    password=body.get("password", ""),
                    db_path=self.db_path,
                )
                cookie_val = self._build_session_cookie(
                    session_data["token"], SESSION_DURATION_DAYS * 86400
                )
                self._send_json(
                    200,
                    {
                        "message": "Login successful.",
                        "student": session_data["student"],
                        "categories": VALID_CATEGORIES,
                    },
                    extra_headers={"Set-Cookie": cookie_val},
                )
            except AuthError as exc:
                self._send_json(exc.status_code, {"error": str(exc)})
            return

        if path == "/api/auth/logout":
            token = self._get_session_token()
            logout_session(token, db_path=self.db_path)
            expired_cookie = self._build_session_cookie("", 0)
            self._send_json(
                200,
                {"message": "Logged out successfully."},
                extra_headers={"Set-Cookie": expired_cookie},
            )
            return

        if path == "/api/tasks/seed":
            student = self._require_student()
            if not student:
                return
            created = seed_sample_tasks(student["id"], db_path=self.db_path)
            self._send_json(
                201,
                {
                    "tasks": created,
                    "message": f"Added {len(created)} sample academic & personal tasks.",
                },
            )
            return

        if path == "/api/tasks":
            student = self._require_student()
            if not student:
                return
            try:
                task = create_task(
                    student_id=student["id"],
                    title=body.get("title", ""),
                    description=body.get("description", ""),
                    category=body.get("category", "Academic"),
                    due_date=body.get("due_date", ""),
                    priority=body.get("priority", "medium"),
                    status=body.get("status", "pending"),
                    progress=body.get("progress"),
                    db_path=self.db_path,
                )
                self._send_json(201, {"task": task, "message": "Task created."})
            except TaskError as exc:
                self._send_json(exc.status_code, {"error": str(exc)})
            return

        self._send_json(404, {"error": "API endpoint not found."})

    def do_PUT(self) -> None:
        self._handle_update()

    def do_PATCH(self) -> None:
        self._handle_update()

    def _handle_update(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path.startswith("/api/admin/students/"):
            admin = self._require_admin()
            if not admin:
                return
            target_id = self._parse_id_suffix(path, "/api/admin/students/")
            if target_id is None:
                return
            try:
                body = self._read_json_body()
                updated = update_student_role(
                    admin_id=admin["id"],
                    target_id=target_id,
                    role=body.get("role", ""),
                    db_path=self.db_path,
                )
                self._send_json(200, {"student": updated, "message": "Role updated."})
            except (AuthError, AdminError) as exc:
                self._send_json(exc.status_code, {"error": str(exc)})
            return

        if not path.startswith("/api/tasks/"):
            self._send_json(404, {"error": "API endpoint not found."})
            return

        student = self._require_student()
        if not student:
            return

        task_id = self._parse_task_id(path)
        if task_id is None:
            return

        try:
            body = self._read_json_body()
            task = update_task(
                student_id=student["id"],
                task_id=task_id,
                updates=body,
                db_path=self.db_path,
            )
            self._send_json(200, {"task": task, "message": "Task updated."})
        except (AuthError, TaskError) as exc:
            self._send_json(exc.status_code, {"error": str(exc)})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path.startswith("/api/admin/students/"):
            admin = self._require_admin()
            if not admin:
                return
            target_id = self._parse_id_suffix(path, "/api/admin/students/")
            if target_id is None:
                return
            try:
                delete_student_account(admin["id"], target_id, db_path=self.db_path)
                self._send_json(200, {"message": "Student account deleted."})
            except AdminError as exc:
                self._send_json(exc.status_code, {"error": str(exc)})
            return

        if not path.startswith("/api/tasks/"):
            self._send_json(404, {"error": "API endpoint not found."})
            return

        student = self._require_student()
        if not student:
            return

        task_id = self._parse_task_id(path)
        if task_id is None:
            return

        try:
            delete_task(student["id"], task_id, db_path=self.db_path)
            self._send_json(200, {"message": "Task deleted."})
        except TaskError as exc:
            self._send_json(exc.status_code, {"error": str(exc)})

    def _parse_id_suffix(self, path: str, prefix: str) -> Optional[int]:
        raw_id = path[len(prefix):].strip("/")
        try:
            return int(raw_id)
        except ValueError:
            self._send_json(400, {"error": "Invalid ID."})
            return None

    def _parse_task_id(self, path: str) -> Optional[int]:
        return self._parse_id_suffix(path, "/api/tasks/")


def create_server(
    host: str = "127.0.0.1", port: int = 8000, db_path: Optional[str] = None
) -> ThreadingHTTPServer:
    """Initialize database and return a configured HTTP server."""
    init_db(db_path)
    ensure_default_admin(db_path)

    class ConfiguredHandler(STMSHandler):
        pass

    ConfiguredHandler.db_path = db_path
    return ThreadingHTTPServer((host, port), ConfiguredHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Student Task Management System Server")
    parser.add_argument(
        "--host",
        default=os.environ.get("HOST", "0.0.0.0"),
        help="Bind host (default: 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", "8000")),
        help="Bind port (default: 8000)",
    )
    args = parser.parse_args()

    server = create_server(host=args.host, port=args.port)
    print(f"Student Task Management System running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.server_close()


if __name__ == "__main__":
    main()
