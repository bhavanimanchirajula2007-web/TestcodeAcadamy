"""End-to-end unit and API integration tests for Student Task Management System."""

import http.cookiejar
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta

from app import create_server
from auth import hash_password, verify_password


class HttpClient:
    """Simple cookie-aware HTTP test client."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url
        self.cookie_jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookie_jar)
        )

    def request(self, method: str, path: str, body: dict = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with self.opener.open(req) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8")
            return err.code, json.loads(raw) if raw else {}


class TestStudentTaskManagementSystem(unittest.TestCase):
    """Covers auth, session isolation, task CRUD, status/progress, search/filter, and dashboard."""

    def setUp(self) -> None:
        os.environ["STMS_QUIET"] = "1"
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_stms.db")
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp_dir.cleanup()

    def test_password_hashing_uses_unique_salts(self) -> None:
        h1 = hash_password("Secret123")
        h2 = hash_password("Secret123")
        self.assertNotEqual(h1, h2)
        self.assertTrue(h1.startswith("pbkdf2_sha256$"))
        self.assertTrue(verify_password("Secret123", h1))
        self.assertFalse(verify_password("WrongPass", h1))

    def test_auth_lifecycle_and_protected_routes(self) -> None:
        client = HttpClient(self.base_url)

        # Unauthenticated access is blocked
        status, _ = client.request("GET", "/api/tasks")
        self.assertEqual(status, 401)

        # Register student
        status, data = client.request(
            "POST",
            "/api/auth/register",
            {
                "full_name": "Aarav Sharma",
                "student_code": "STU101",
                "email": "aarav@university.edu",
                "password": "password123",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(data["student"]["email"], "aarav@university.edu")

        # Duplicate email rejected
        status, _ = client.request(
            "POST",
            "/api/auth/register",
            {
                "full_name": "Aarav Clone",
                "email": "aarav@university.edu",
                "password": "password123",
            },
        )
        self.assertEqual(status, 409)

        # Session works on /api/auth/me
        status, me = client.request("GET", "/api/auth/me")
        self.assertEqual(status, 200)
        self.assertEqual(me["student"]["full_name"], "Aarav Sharma")

        # Logout invalidates session
        status, _ = client.request("POST", "/api/auth/logout")
        self.assertEqual(status, 200)
        status, _ = client.request("GET", "/api/auth/me")
        self.assertEqual(status, 401)

        # Wrong password rejected
        status, _ = client.request(
            "POST",
            "/api/auth/login",
            {"email": "aarav@university.edu", "password": "wrong"},
        )
        self.assertEqual(status, 401)

        # Valid login restores session
        status, _ = client.request(
            "POST",
            "/api/auth/login",
            {"email": "aarav@university.edu", "password": "password123"},
        )
        self.assertEqual(status, 200)
        status, _ = client.request("GET", "/api/tasks")
        self.assertEqual(status, 200)

    def test_student_task_isolation(self) -> None:
        student_a = HttpClient(self.base_url)
        student_b = HttpClient(self.base_url)

        student_a.request(
            "POST",
            "/api/auth/register",
            {"full_name": "Student A", "email": "a@edu.com", "password": "password123"},
        )
        student_b.request(
            "POST",
            "/api/auth/register",
            {"full_name": "Student B", "email": "b@edu.com", "password": "password123"},
        )

        due = (date.today() + timedelta(days=3)).isoformat()
        status, created = student_a.request(
            "POST",
            "/api/tasks",
            {
                "title": "A Private Thesis",
                "description": "Confidential draft",
                "category": "Academic",
                "due_date": due,
                "priority": "high",
            },
        )
        self.assertEqual(status, 201)
        task_id = created["task"]["id"]

        # Student B cannot see it in list
        status, b_list = student_b.request("GET", "/api/tasks")
        self.assertEqual(status, 200)
        self.assertEqual(len(b_list["tasks"]), 0)

        # Student B cannot view, edit, or delete Student A's task
        status, _ = student_b.request("GET", f"/api/tasks/{task_id}")
        self.assertEqual(status, 403)
        status, _ = student_b.request(
            "PUT", f"/api/tasks/{task_id}", {"title": "Hacked"}
        )
        self.assertEqual(status, 403)
        status, _ = student_b.request("DELETE", f"/api/tasks/{task_id}")
        self.assertEqual(status, 403)

    def test_task_crud_status_progress_search_filter_and_dashboard(self) -> None:
        client = HttpClient(self.base_url)
        client.request(
            "POST",
            "/api/auth/register",
            {"full_name": "Maya Lin", "email": "maya@edu.com", "password": "password123"},
        )

        today = date.today()
        d1 = (today + timedelta(days=1)).isoformat()
        d2 = (today + timedelta(days=5)).isoformat()
        d_past = (today - timedelta(days=1)).isoformat()

        # Create 3 tasks
        _, t1 = client.request(
            "POST",
            "/api/tasks",
            {
                "title": "Calculus Problem Set",
                "description": "Integrals chapter 4",
                "category": "Assignment",
                "due_date": d1,
                "priority": "high",
                "status": "pending",
            },
        )
        _, t2 = client.request(
            "POST",
            "/api/tasks",
            {
                "title": "OS Kernel Project",
                "description": "Implement scheduler",
                "category": "Project",
                "due_date": d2,
                "priority": "medium",
                "status": "in-process",
                "progress": 40,
            },
        )
        _, t3 = client.request(
            "POST",
            "/api/tasks",
            {
                "title": "Grocery Shopping",
                "description": "Weekly groceries",
                "category": "Personal",
                "due_date": d_past,
                "priority": "low",
                "status": "pending",
            },
        )

        # Dashboard initial counts
        status, dash = client.request("GET", "/api/dashboard")
        self.assertEqual(status, 200)
        self.assertEqual(dash["counts"]["total"], 3)
        self.assertEqual(dash["counts"]["pending"], 2)
        self.assertEqual(dash["counts"]["in_process"], 1)
        self.assertEqual(dash["counts"]["completed"], 0)
        self.assertEqual(dash["counts"]["overdue"], 1)
        self.assertEqual(len(dash["upcoming_tasks"]), 3)

        # Mark t1 completed -> progress becomes 100 and completed_at is populated
        t1_id = t1["task"]["id"]
        status, updated = client.request(
            "PATCH", f"/api/tasks/{t1_id}", {"status": "completed"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["task"]["progress"], 100)
        self.assertIsNotNone(updated["task"]["completed_at"])

        # Search by title
        status, res = client.request("GET", "/api/tasks?search=Kernel")
        self.assertEqual(status, 200)
        self.assertEqual(len(res["tasks"]), 1)
        self.assertEqual(res["tasks"][0]["title"], "OS Kernel Project")

        # Filter by category, priority, status
        _, res_cat = client.request("GET", "/api/tasks?category=Assignment")
        self.assertEqual(len(res_cat["tasks"]), 1)
        _, res_prio = client.request("GET", "/api/tasks?priority=low")
        self.assertEqual(len(res_prio["tasks"]), 1)
        _, res_stat = client.request("GET", "/api/tasks?status=completed")
        self.assertEqual(len(res_stat["tasks"]), 1)

        # Delete t3
        t3_id = t3["task"]["id"]
        status, _ = client.request("DELETE", f"/api/tasks/{t3_id}")
        self.assertEqual(status, 200)

        # Dashboard reflects updated counts
        _, dash_after = client.request("GET", "/api/dashboard")
        self.assertEqual(dash_after["counts"]["total"], 2)
        self.assertEqual(dash_after["counts"]["completed"], 1)
        self.assertEqual(dash_after["counts"]["in_process"], 1)
        self.assertEqual(dash_after["counts"]["pending"], 0)
        self.assertEqual(dash_after["counts"]["completion_rate"], 50)

    def test_seed_sample_tasks_csv_export_and_validation(self) -> None:
        client = HttpClient(self.base_url)
        client.request(
            "POST",
            "/api/auth/register",
            {"full_name": "Sam Patel", "email": "sam@edu.com", "password": "password123"},
        )

        # Validation checks
        status, _ = client.request(
            "POST",
            "/api/tasks",
            {"title": "Bad Date", "category": "Academic", "due_date": "not-a-date"},
        )
        self.assertEqual(status, 400)
        status, _ = client.request(
            "POST",
            "/api/tasks",
            {
                "title": "Bad Priority",
                "category": "Academic",
                "due_date": date.today().isoformat(),
                "priority": "urgent",
            },
        )
        self.assertEqual(status, 400)

        # Seed sample tasks
        status, seeded = client.request("POST", "/api/tasks/seed", {})
        self.assertEqual(status, 201)
        self.assertEqual(len(seeded["tasks"]), 5)

        # CSV export contains seeded tasks
        req = urllib.request.Request(f"{self.base_url}/api/tasks/export", method="GET")
        with client.opener.open(req) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/csv", resp.headers.get("Content-Type", ""))
            csv_text = resp.read().decode("utf-8")
            self.assertIn("Database Management Systems Lab Report", csv_text)
            self.assertIn("Capstone Web App UI Prototype", csv_text)

    def test_admin_panel_access_control_and_management(self) -> None:
        student = HttpClient(self.base_url)
        admin = HttpClient(self.base_url)

        # Register a regular student and seed tasks
        _, reg = student.request(
            "POST",
            "/api/auth/register",
            {"full_name": "Neha Rao", "email": "neha@edu.com", "password": "password123"},
        )
        student_id = reg["student"]["id"]
        self.assertEqual(reg["student"]["role"], "student")
        student.request("POST", "/api/tasks/seed", {})

        # Regular student is blocked from admin endpoints
        status, _ = student.request("GET", "/api/admin/overview")
        self.assertEqual(status, 403)
        status, _ = student.request(
            "PATCH", f"/api/admin/students/{student_id}", {"role": "admin"}
        )
        self.assertEqual(status, 403)

        # Default admin logs in
        status, login_res = admin.request(
            "POST",
            "/api/auth/login",
            {"email": "admin@stms.edu", "password": "admin123"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(login_res["student"]["role"], "admin")
        admin_id = login_res["student"]["id"]

        # Admin overview returns platform stats and student directory
        status, ov = admin.request("GET", "/api/admin/overview")
        self.assertEqual(status, 200)
        self.assertEqual(ov["stats"]["total_students"], 1)
        self.assertEqual(ov["stats"]["total_tasks"], 5)

        # Admin cannot delete self
        status, _ = admin.request("DELETE", f"/api/admin/students/{admin_id}")
        self.assertEqual(status, 400)

        # Admin promotes then deletes student
        status, updated = admin.request(
            "PATCH", f"/api/admin/students/{student_id}", {"role": "admin"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["student"]["role"], "admin")

        status, _ = admin.request("DELETE", f"/api/admin/students/{student_id}")
        self.assertEqual(status, 200)

        status, ov_after = admin.request("GET", "/api/admin/overview")
        self.assertEqual(status, 200)
        self.assertEqual(ov_after["stats"]["total_students"], 0)
        self.assertEqual(ov_after["stats"]["total_tasks"], 0)


if __name__ == "__main__":
    unittest.main()
