"""Authentication, PBKDF2 password hashing, and session management."""

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from db import get_connection

PBKDF2_ITERATIONS = 120_000
SESSION_DURATION_DAYS = 7
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(ValueError):
    """Raised for authentication or validation failures."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash in constant time."""
    try:
        algorithm, iter_str, salt_hex, hash_hex = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False

    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(derived, expected)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_dt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def register_student(
    full_name: str,
    email: str,
    password: str,
    student_code: str = "",
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Register a new student account and return sanitized student profile."""
    name = (full_name or "").strip()
    norm_email = (email or "").strip().lower()
    code = (student_code or "").strip()

    if len(name) < 2:
        raise AuthError("Full name must be at least 2 characters.")
    if not EMAIL_RE.match(norm_email):
        raise AuthError("Please enter a valid email address.")
    if not password or len(password) < 6:
        raise AuthError("Password must be at least 6 characters.")

    pw_hash = hash_password(password)

    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM students WHERE email = ?", (norm_email,)
        ).fetchone()
        if existing:
            raise AuthError("An account with this email already exists.", status_code=409)

        cur = conn.execute(
            """
            INSERT INTO students (full_name, email, student_code, password_hash)
            VALUES (?, ?, ?, ?)
            """,
            (name, norm_email, code, pw_hash),
        )
        row = conn.execute(
            "SELECT id, full_name, email, student_code, role, created_at FROM students WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)


def login_student(
    email: str, password: str, db_path: Optional[str] = None
) -> Dict[str, Any]:
    """Authenticate a student and create a new session token."""
    norm_email = (email or "").strip().lower()
    if not norm_email or not password:
        raise AuthError("Email and password are required.", status_code=400)

    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, full_name, email, student_code, role, password_hash, created_at FROM students WHERE email = ?",
            (norm_email,),
        ).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            raise AuthError("Invalid email or password.", status_code=401)

        token = secrets.token_urlsafe(32)
        expires_at = _format_dt(_utc_now() + timedelta(days=SESSION_DURATION_DAYS))
        conn.execute(
            "INSERT INTO sessions (token, student_id, expires_at) VALUES (?, ?, ?)",
            (token, row["id"], expires_at),
        )

        return {
            "token": token,
            "expires_at": expires_at,
            "student": {
                "id": row["id"],
                "full_name": row["full_name"],
                "email": row["email"],
                "student_code": row["student_code"],
                "role": row["role"],
                "created_at": row["created_at"],
            },
        }


def get_student_by_session(
    token: Optional[str], db_path: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """Return the authenticated student for a valid, non-expired session token."""
    if not token:
        return None

    now_str = _format_dt(_utc_now())
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT s.id, s.full_name, s.email, s.student_code, s.role, s.created_at, sess.expires_at
            FROM sessions sess
            JOIN students s ON s.id = sess.student_id
            WHERE sess.token = ?
            """,
            (token,),
        ).fetchone()
        if not row:
            return None
        if row["expires_at"] <= now_str:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            return None

        return {
            "id": row["id"],
            "full_name": row["full_name"],
            "email": row["email"],
            "student_code": row["student_code"],
            "role": row["role"],
            "created_at": row["created_at"],
        }


def logout_session(token: Optional[str], db_path: Optional[str] = None) -> None:
    """Invalidate a session token."""
    if not token:
        return
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def ensure_default_admin(db_path: Optional[str] = None) -> None:
    """Create a default admin account if no admin user exists yet."""
    admin_email = os.environ.get("STMS_ADMIN_EMAIL", "admin@stms.edu").strip().lower()
    admin_password = os.environ.get("STMS_ADMIN_PASSWORD", "admin123")
    admin_name = os.environ.get("STMS_ADMIN_NAME", "System Admin")

    with get_connection(db_path) as conn:
        existing_admin = conn.execute(
            "SELECT id FROM students WHERE role = 'admin' LIMIT 1"
        ).fetchone()
        if existing_admin:
            return

        by_email = conn.execute(
            "SELECT id FROM students WHERE email = ?", (admin_email,)
        ).fetchone()
        if by_email:
            conn.execute(
                "UPDATE students SET role = 'admin' WHERE id = ?", (by_email["id"],)
            )
            return

        pw_hash = hash_password(admin_password)
        conn.execute(
            """
            INSERT INTO students (full_name, email, student_code, role, password_hash)
            VALUES (?, ?, 'ADMIN', 'admin', ?)
            """,
            (admin_name, admin_email, pw_hash),
        )
