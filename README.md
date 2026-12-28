# Student Task Management System (STMS)

A full-stack web application built with Python and SQLite that helps students organize, track, and complete their academic and personal tasks through a secure, personal workspace.

## Features & Modules

### 1. User Authentication & Session Authorization (`auth.py`)
- **Student Registration & Login**: Students register with their full name, optional student ID, email address, and password.
- **Password Hashing**: Passwords are hashed using `PBKDF2-HMAC-SHA256` (120,000 iterations) with a unique 16-byte cryptographic salt per user and verified in constant time via `hmac.compare_digest`.
- **Session-Based Authorization**: Login issues a cryptographically random token stored in SQLite (`sessions` table) and delivered via an `HttpOnly`, `SameSite=Lax` cookie (`stms_session`).
- **Logout**: Invalidates the server-side session token and clears the browser cookie.
- **Strict Per-Student Isolation**: Every task query and mutation enforces `student_id = current_student.id` and returns `403 Forbidden` on cross-student access attempts.

### 2. Dashboard (`tasks.py` & `static/app.js`)
- Displays total tasks, overall completion percentage, **Pending**, **In-Process**, and **Completed** task counts, plus overdue task alerts.
- **Upcoming Tasks Summary**: Lists active tasks sorted by nearest due date and priority, with due-date countdown badges and one-click status actions.
- **Category Breakdown**: Visualizes task distribution across academic and personal categories.

### 3. Task Management (`tasks.py`)
- Full **Create, View, Edit, and Delete** support.
- Tracks **Title**, **Description**, **Category** (`Academic`, `Assignment`, `Exam`, `Project`, `Personal`, `Study`, `Other`), **Due Date**, **Priority** (`low`, `medium`, `high`), **Status** (`pending`, `in-process`, `completed`), and **Progress** (`0%–100%`).

### 4. Task Status & Progress Management (`tasks.py`)
- Supports transitioning tasks across `pending`, `in-process`, and `completed`.
- Automatically updates task progress to `100%` and records `completed_at` when a task is marked `completed` (and synchronizes status when progress reaches `100%`).

### 5. Search, Filter & Export (`tasks.py`)
- Search tasks by **title** (or description).
- Combine filters for **category**, **priority**, and **status**, plus sorting by due date, priority, or newest.
- **CSV Export**: Download all personal tasks as `student_tasks.csv` (`/api/tasks/export`).
- **One-Click Sample Tasks**: Populate 5 realistic academic & personal tasks (`/api/tasks/seed`) for quick demos, plus a **Dark / Light Theme Toggle** in the UI.

### 6. Admin Panel (`admin.py`)
- Role-based access control (`role = 'admin'`) protecting `/api/admin/*` endpoints (`403 Forbidden` for regular students).
- **System Overview**: Total registered students, platform-wide task counts (pending, in-process, completed, overdue), and completion rate.
- **Student Directory**: Search students, view per-student task breakdowns, promote/demote roles, or delete student accounts.
- Default admin credentials on fresh startup: `admin@stms.edu` / `admin123` (configurable via `STMS_ADMIN_EMAIL` and `STMS_ADMIN_PASSWORD` environment variables).

---

## Project Structure

```text
student task management system/
├── app.py                 # HTTP server, static file serving, and REST API routes
├── auth.py                # Registration, login, PBKDF2 hashing, and session management
├── db.py                  # SQLite schema initialization and connection context manager
├── tasks.py               # Task CRUD, status/progress sync, search/filter, dashboard stats
├── static/
│   ├── index.html         # Single-page web UI (Auth, Dashboard, Tasks, Modals)
│   ├── styles.css         # Responsive modern UI styling
│   └── app.js             # Frontend state, API client, and interactive views
├── tests/
│   └── test_app.py        # Automated unit & HTTP API integration tests
└── README.md              # Project documentation
```

---

## Database Schema (`db.py`)

- **`students`**: `id`, `full_name`, `email` (unique), `student_code`, `password_hash`, `created_at`
- **`sessions`**: `id`, `token` (unique), `student_id` (FK -> `students.id`), `created_at`, `expires_at`
- **`tasks`**: `id`, `student_id` (FK -> `students.id`), `title`, `description`, `category`, `due_date`, `priority`, `status`, `progress`, `completed_at`, `created_at`, `updated_at`

---

## Running the Application

Requires **Python 3.9+** (uses only the Python standard library—no external dependencies required).

```bash
python3 app.py --port 8000
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

---

## Running Automated Tests

```bash
python3 -m unittest discover -s tests -v
```
# TestcodeAcadamy
