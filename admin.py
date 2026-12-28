"""Admin overview, user management, and platform-wide task analytics."""

from datetime import date
from typing import Any, Dict, Optional

from db import get_connection


class AdminError(ValueError):
    """Raised for admin validation or authorization errors."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def get_admin_overview(
    search: str = "", db_path: Optional[str] = None
) -> Dict[str, Any]:
    """Return system-wide metrics, category distribution, and student directory."""
    today_str = date.today().isoformat()
    clean_search = (search or "").strip().lower()

    with get_connection(db_path) as conn:
        user_counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total_accounts,
                COALESCE(SUM(CASE WHEN role = 'student' THEN 1 ELSE 0 END), 0) AS total_students,
                COALESCE(SUM(CASE WHEN role = 'admin' THEN 1 ELSE 0 END), 0) AS total_admins
            FROM students
            """
        ).fetchone()

        task_counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total_tasks,
                COALESCE(SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END), 0) AS pending,
                COALESCE(SUM(CASE WHEN status = 'in-process' THEN 1 ELSE 0 END), 0) AS in_process,
                COALESCE(SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END), 0) AS completed,
                COALESCE(SUM(CASE WHEN status != 'completed' AND due_date < ? THEN 1 ELSE 0 END), 0) AS overdue
            FROM tasks
            """,
            (today_str,),
        ).fetchone()

        cat_rows = conn.execute(
            """
            SELECT category, COUNT(*) AS count
            FROM tasks
            GROUP BY category
            ORDER BY count DESC
            """
        ).fetchall()

        student_query = """
            SELECT
                s.id,
                s.full_name,
                s.email,
                s.student_code,
                s.role,
                s.created_at,
                COUNT(t.id) AS total_tasks,
                COALESCE(SUM(CASE WHEN t.status = 'pending' THEN 1 ELSE 0 END), 0) AS pending_tasks,
                COALESCE(SUM(CASE WHEN t.status = 'in-process' THEN 1 ELSE 0 END), 0) AS in_process_tasks,
                COALESCE(SUM(CASE WHEN t.status = 'completed' THEN 1 ELSE 0 END), 0) AS completed_tasks
            FROM students s
            LEFT JOIN tasks t ON t.student_id = s.id
        """
        params: list[Any] = []
        if clean_search:
            student_query += " WHERE LOWER(s.full_name) LIKE ? OR LOWER(s.email) LIKE ? OR LOWER(s.student_code) LIKE ?"
            pat = f"%{clean_search}%"
            params.extend([pat, pat, pat])

        student_query += " GROUP BY s.id ORDER BY s.created_at DESC, s.id DESC"
        student_rows = conn.execute(student_query, params).fetchall()

    total_tasks = task_counts["total_tasks"]
    completed = task_counts["completed"]
    completion_rate = round((completed / total_tasks) * 100) if total_tasks > 0 else 0

    return {
        "stats": {
            "total_accounts": user_counts["total_accounts"],
            "total_students": user_counts["total_students"],
            "total_admins": user_counts["total_admins"],
            "total_tasks": total_tasks,
            "pending": task_counts["pending"],
            "in_process": task_counts["in_process"],
            "completed": completed,
            "overdue": task_counts["overdue"],
            "completion_rate": completion_rate,
        },
        "category_breakdown": [dict(r) for r in cat_rows],
        "students": [dict(r) for r in student_rows],
    }


def update_student_role(
    admin_id: int, target_id: int, role: str, db_path: Optional[str] = None
) -> Dict[str, Any]:
    """Promote or demote a user account between student and admin."""
    norm_role = (role or "").strip().lower()
    if norm_role not in ("student", "admin"):
        raise AdminError("Role must be 'student' or 'admin'.")
    if admin_id == target_id and norm_role != "admin":
        raise AdminError("You cannot remove your own admin role.")

    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id FROM students WHERE id = ?", (target_id,)
        ).fetchone()
        if not row:
            raise AdminError("Student account not found.", status_code=404)

        conn.execute(
            "UPDATE students SET role = ? WHERE id = ?", (norm_role, target_id)
        )
        updated = conn.execute(
            "SELECT id, full_name, email, student_code, role, created_at FROM students WHERE id = ?",
            (target_id,),
        ).fetchone()
        return dict(updated)


def delete_student_account(
    admin_id: int, target_id: int, db_path: Optional[str] = None
) -> None:
    """Delete a student account and all their associated sessions and tasks."""
    if admin_id == target_id:
        raise AdminError("You cannot delete your own admin account.")

    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id FROM students WHERE id = ?", (target_id,)
        ).fetchone()
        if not row:
            raise AdminError("Student account not found.", status_code=404)
        conn.execute("DELETE FROM students WHERE id = ?", (target_id,))
