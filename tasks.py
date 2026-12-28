"""Task CRUD, status & progress management, search/filter, and dashboard analytics."""

import csv
import io
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from db import get_connection

VALID_CATEGORIES = [
    "Academic",
    "Assignment",
    "Exam",
    "Project",
    "Personal",
    "Study",
    "Other",
]
VALID_PRIORITIES = ("low", "medium", "high")
VALID_STATUSES = ("pending", "in-process", "completed")

_CATEGORY_MAP = {c.lower(): c for c in VALID_CATEGORIES}


class TaskError(ValueError):
    """Raised for task validation, not-found, or authorization errors."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _normalize_category(value: str) -> str:
    cleaned = (value or "").strip()
    mapped = _CATEGORY_MAP.get(cleaned.lower())
    if not mapped:
        raise TaskError(
            f"Invalid category. Choose one of: {', '.join(VALID_CATEGORIES)}."
        )
    return mapped


def _normalize_priority(value: str) -> str:
    cleaned = (value or "").strip().lower()
    if cleaned not in VALID_PRIORITIES:
        raise TaskError("Priority must be low, medium, or high.")
    return cleaned


def _normalize_status(value: str) -> str:
    cleaned = (value or "").strip().lower()
    if cleaned not in VALID_STATUSES:
        raise TaskError("Status must be pending, in-process, or completed.")
    return cleaned


def _validate_due_date(value: str) -> str:
    cleaned = (value or "").strip()
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError:
        raise TaskError("Due date must be a valid date in YYYY-MM-DD format.")
    return cleaned


def _resolve_status_and_progress(
    status: str, progress: Optional[int], existing_progress: int = 0
) -> tuple[str, int, Optional[str]]:
    """Keep task status, progress percentage, and completed_at consistent."""
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    if progress is not None:
        try:
            prog = int(progress)
        except (TypeError, ValueError):
            raise TaskError("Progress must be an integer between 0 and 100.")
        if prog < 0 or prog > 100:
            raise TaskError("Progress must be between 0 and 100.")
    else:
        prog = None

    if status == "completed":
        return "completed", 100, now_str

    if prog == 100:
        return "completed", 100, now_str

    if status == "pending":
        resolved_prog = 0 if prog is None or prog == 100 else prog
        return "pending", resolved_prog, None

    # status == "in-process"
    if prog is None:
        resolved_prog = existing_progress if 0 < existing_progress < 100 else 50
    else:
        resolved_prog = prog
    return "in-process", resolved_prog, None


def create_task(
    student_id: int,
    title: str,
    description: str = "",
    category: str = "Academic",
    due_date: str = "",
    priority: str = "medium",
    status: str = "pending",
    progress: Optional[int] = None,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a new task owned by the given student."""
    clean_title = (title or "").strip()
    if len(clean_title) < 2:
        raise TaskError("Task title must be at least 2 characters.")
    if len(clean_title) > 160:
        raise TaskError("Task title must be 160 characters or fewer.")

    clean_desc = (description or "").strip()
    norm_cat = _normalize_category(category)
    norm_due = _validate_due_date(due_date)
    norm_prio = _normalize_priority(priority)
    norm_status = _normalize_status(status)
    final_status, final_progress, completed_at = _resolve_status_and_progress(
        norm_status, progress
    )

    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO tasks (
                student_id, title, description, category, due_date,
                priority, status, progress, completed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                student_id,
                clean_title,
                clean_desc,
                norm_cat,
                norm_due,
                norm_prio,
                final_status,
                final_progress,
                completed_at,
            ),
        )
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(row)


def _get_owned_task_row(conn: Any, task_id: int, student_id: int) -> Any:
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not row:
        raise TaskError("Task not found.", status_code=404)
    if row["student_id"] != student_id:
        raise TaskError("You do not have permission to access this task.", status_code=403)
    return row


def get_task(
    student_id: int, task_id: int, db_path: Optional[str] = None
) -> Dict[str, Any]:
    """Return a single task if owned by the student."""
    with get_connection(db_path) as conn:
        row = _get_owned_task_row(conn, task_id, student_id)
        return dict(row)


def update_task(
    student_id: int,
    task_id: int,
    updates: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Update fields, status, or progress of an existing task owned by the student."""
    with get_connection(db_path) as conn:
        existing = _get_owned_task_row(conn, task_id, student_id)

        title = existing["title"]
        if "title" in updates:
            title = (updates["title"] or "").strip()
            if len(title) < 2:
                raise TaskError("Task title must be at least 2 characters.")
            if len(title) > 160:
                raise TaskError("Task title must be 160 characters or fewer.")

        description = (
            (updates["description"] or "").strip()
            if "description" in updates
            else existing["description"]
        )
        category = (
            _normalize_category(updates["category"])
            if "category" in updates
            else existing["category"]
        )
        due_date = (
            _validate_due_date(updates["due_date"])
            if "due_date" in updates
            else existing["due_date"]
        )
        priority = (
            _normalize_priority(updates["priority"])
            if "priority" in updates
            else existing["priority"]
        )
        target_status = (
            _normalize_status(updates["status"])
            if "status" in updates
            else existing["status"]
        )
        target_progress = updates.get("progress") if "progress" in updates else None

        final_status, final_progress, completed_at = _resolve_status_and_progress(
            target_status, target_progress, existing_progress=existing["progress"]
        )
        if final_status == "completed" and existing["completed_at"] and target_status == existing["status"]:
            completed_at = existing["completed_at"]

        conn.execute(
            """
            UPDATE tasks
            SET title = ?, description = ?, category = ?, due_date = ?,
                priority = ?, status = ?, progress = ?, completed_at = ?,
                updated_at = datetime('now')
            WHERE id = ? AND student_id = ?
            """,
            (
                title,
                description,
                category,
                due_date,
                priority,
                final_status,
                final_progress,
                completed_at,
                task_id,
                student_id,
            ),
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row)


def delete_task(
    student_id: int, task_id: int, db_path: Optional[str] = None
) -> None:
    """Delete a task owned by the student."""
    with get_connection(db_path) as conn:
        _get_owned_task_row(conn, task_id, student_id)
        conn.execute(
            "DELETE FROM tasks WHERE id = ? AND student_id = ?",
            (task_id, student_id),
        )


def list_tasks(
    student_id: int,
    search: str = "",
    category: str = "",
    priority: str = "",
    status: str = "",
    sort_by: str = "due_date",
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """List a student's tasks with optional search and category/priority/status filters."""
    clauses = ["student_id = ?"]
    params: List[Any] = [student_id]

    clean_search = (search or "").strip().lower()
    if clean_search:
        clauses.append("(LOWER(title) LIKE ? OR LOWER(description) LIKE ?)")
        pattern = f"%{clean_search}%"
        params.extend([pattern, pattern])

    if category and category.lower() != "all":
        clauses.append("LOWER(category) = ?")
        params.append(category.strip().lower())

    if priority and priority.lower() != "all":
        clauses.append("LOWER(priority) = ?")
        params.append(priority.strip().lower())

    if status and status.lower() != "all":
        clauses.append("LOWER(status) = ?")
        params.append(status.strip().lower())

    order_map = {
        "due_date": "due_date ASC, CASE priority WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, id DESC",
        "priority": "CASE priority WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, due_date ASC, id DESC",
        "newest": "created_at DESC, id DESC",
    }
    order_sql = order_map.get(sort_by, order_map["due_date"])

    query = f"SELECT * FROM tasks WHERE {' AND '.join(clauses)} ORDER BY {order_sql}"
    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def get_dashboard_summary(
    student_id: int, db_path: Optional[str] = None
) -> Dict[str, Any]:
    """Compute task counts, completion rate, breakdowns, and upcoming tasks for a student."""
    today_str = date.today().isoformat()

    with get_connection(db_path) as conn:
        counts_row = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END), 0) AS pending,
                COALESCE(SUM(CASE WHEN status = 'in-process' THEN 1 ELSE 0 END), 0) AS in_process,
                COALESCE(SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END), 0) AS completed,
                COALESCE(SUM(CASE WHEN status != 'completed' AND due_date < ? THEN 1 ELSE 0 END), 0) AS overdue
            FROM tasks
            WHERE student_id = ?
            """,
            (today_str, student_id),
        ).fetchone()

        upcoming_rows = conn.execute(
            """
            SELECT *
            FROM tasks
            WHERE student_id = ? AND status != 'completed'
            ORDER BY due_date ASC, CASE priority WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END
            LIMIT 6
            """,
            (student_id,),
        ).fetchall()

        cat_rows = conn.execute(
            """
            SELECT category, COUNT(*) AS count
            FROM tasks
            WHERE student_id = ?
            GROUP BY category
            ORDER BY count DESC
            """,
            (student_id,),
        ).fetchall()

        prio_rows = conn.execute(
            """
            SELECT priority, COUNT(*) AS count
            FROM tasks
            WHERE student_id = ? AND status != 'completed'
            GROUP BY priority
            """,
            (student_id,),
        ).fetchall()

    total = counts_row["total"]
    completed = counts_row["completed"]
    completion_rate = round((completed / total) * 100) if total > 0 else 0

    return {
        "counts": {
            "total": total,
            "pending": counts_row["pending"],
            "in_process": counts_row["in_process"],
            "completed": completed,
            "overdue": counts_row["overdue"],
            "completion_rate": completion_rate,
        },
        "upcoming_tasks": [dict(r) for r in upcoming_rows],
        "category_breakdown": [dict(r) for r in cat_rows],
        "active_priority_breakdown": {r["priority"]: r["count"] for r in prio_rows},
    }


def seed_sample_tasks(
    student_id: int, db_path: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Create a realistic set of sample academic and personal tasks for a student."""
    today = date.today()
    samples = [
        {
            "title": "Database Management Systems Lab Report",
            "description": "Complete ER diagram normalization and SQL join queries for Lab 4.",
            "category": "Assignment",
            "due_date": (today + timedelta(days=2)).isoformat(),
            "priority": "high",
            "status": "in-process",
            "progress": 60,
        },
        {
            "title": "Data Structures Midterm Revision",
            "description": "Review binary search trees, AVL rotations, and graph traversal algorithms.",
            "category": "Exam",
            "due_date": (today + timedelta(days=5)).isoformat(),
            "priority": "high",
            "status": "pending",
            "progress": 0,
        },
        {
            "title": "Capstone Web App UI Prototype",
            "description": "Design dashboard wireframes and responsive task cards.",
            "category": "Project",
            "due_date": (today + timedelta(days=9)).isoformat(),
            "priority": "medium",
            "status": "in-process",
            "progress": 35,
        },
        {
            "title": "Linear Algebra Weekly Practice",
            "description": "Solve eigenvalue and eigenvector exercises from Chapter 5.",
            "category": "Study",
            "due_date": (today - timedelta(days=1)).isoformat(),
            "priority": "medium",
            "status": "completed",
            "progress": 100,
        },
        {
            "title": "Renew University Library Books",
            "description": "Return or renew reference textbooks before weekend.",
            "category": "Personal",
            "due_date": (today + timedelta(days=1)).isoformat(),
            "priority": "low",
            "status": "pending",
            "progress": 0,
        },
    ]

    created = []
    for item in samples:
        created.append(
            create_task(
                student_id=student_id,
                title=item["title"],
                description=item["description"],
                category=item["category"],
                due_date=item["due_date"],
                priority=item["priority"],
                status=item["status"],
                progress=item["progress"],
                db_path=db_path,
            )
        )
    return created


def export_tasks_csv(student_id: int, db_path: Optional[str] = None) -> str:
    """Export all tasks owned by the student as a CSV string."""
    tasks = list_tasks(student_id=student_id, sort_by="due_date", db_path=db_path)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "ID",
            "Title",
            "Description",
            "Category",
            "Due Date",
            "Priority",
            "Status",
            "Progress (%)",
            "Completed At",
            "Created At",
        ]
    )
    for t in tasks:
        writer.writerow(
            [
                t["id"],
                t["title"],
                t["description"],
                t["category"],
                t["due_date"],
                t["priority"],
                t["status"],
                t["progress"],
                t["completed_at"] or "",
                t["created_at"],
            ]
        )
    return output.getvalue()
