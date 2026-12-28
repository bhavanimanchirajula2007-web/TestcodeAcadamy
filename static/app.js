/* Student Task Management System Frontend */

const state = {
  student: null,
  categories: ["Academic", "Assignment", "Exam", "Project", "Personal", "Study", "Other"],
  activePage: "dashboard",
  tasks: [],
  dashboard: null,
  deleteTargetId: null,
};

const els = {
  authView: document.getElementById("auth-view"),
  appView: document.getElementById("app-view"),
  tabLogin: document.getElementById("tab-login"),
  tabRegister: document.getElementById("tab-register"),
  loginForm: document.getElementById("login-form"),
  registerForm: document.getElementById("register-form"),
  authError: document.getElementById("auth-error"),

  navDashboard: document.getElementById("nav-dashboard"),
  navTasks: document.getElementById("nav-tasks"),
  navAdmin: document.getElementById("nav-admin"),
  pageDashboard: document.getElementById("page-dashboard"),
  pageTasks: document.getElementById("page-tasks"),
  pageAdmin: document.getElementById("page-admin"),

  studentAvatar: document.getElementById("student-avatar"),
  studentName: document.getElementById("student-name"),
  studentSub: document.getElementById("student-sub"),
  welcomeHeading: document.getElementById("welcome-heading"),

  statTotal: document.getElementById("stat-total"),
  statRateBar: document.getElementById("stat-rate-bar"),
  statRateText: document.getElementById("stat-rate-text"),
  statPending: document.getElementById("stat-pending"),
  statInProcess: document.getElementById("stat-in-process"),
  statCompleted: document.getElementById("stat-completed"),
  statOverdueFoot: document.getElementById("stat-overdue-foot"),
  upcomingList: document.getElementById("upcoming-list"),
  prioritySummary: document.getElementById("priority-summary"),
  categoryBreakdown: document.getElementById("category-breakdown"),

  filterSearch: document.getElementById("filter-search"),
  filterCategory: document.getElementById("filter-category"),
  filterPriority: document.getElementById("filter-priority"),
  filterStatus: document.getElementById("filter-status"),
  filterSort: document.getElementById("filter-sort"),
  tasksCountLabel: document.getElementById("tasks-count-label"),
  tasksList: document.getElementById("tasks-list"),

  taskModal: document.getElementById("task-modal"),
  modalTitle: document.getElementById("modal-title"),
  modalError: document.getElementById("modal-error"),
  taskForm: document.getElementById("task-form"),
  taskId: document.getElementById("task-id"),
  taskTitle: document.getElementById("task-title"),
  taskDesc: document.getElementById("task-desc"),
  taskCategory: document.getElementById("task-category"),
  taskDue: document.getElementById("task-due"),
  taskPriority: document.getElementById("task-priority"),
  taskStatus: document.getElementById("task-status"),
  taskProgress: document.getElementById("task-progress"),
  taskProgressLabel: document.getElementById("task-progress-label"),

  deleteModal: document.getElementById("delete-modal"),
  deleteModalMsg: document.getElementById("delete-modal-msg"),
  toastContainer: document.getElementById("toast-container"),
};

async function api(url, options = {}) {
  const res = await fetch(url, {
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || "Request failed.");
    err.status = res.status;
    throw err;
  }
  return data;
}

function showToast(message, isError = false) {
  const toast = document.createElement("div");
  toast.className = `toast${isError ? " toast-error" : ""}`;
  toast.textContent = message;
  els.toastContainer.appendChild(toast);
  setTimeout(() => toast.remove(), 3200);
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text ?? "";
  return div.innerHTML;
}

function formatDueBadge(dueDate, status) {
  if (!dueDate) return "";
  if (status === "completed") {
    return `<span class="badge">Due ${escapeHtml(dueDate)}</span>`;
  }
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const due = new Date(`${dueDate}T00:00:00`);
  const diffDays = Math.round((due - today) / 86400000);

  if (diffDays < 0) {
    return `<span class="badge badge-overdue">Overdue (${Math.abs(diffDays)}d)</span>`;
  }
  if (diffDays === 0) {
    return `<span class="badge badge-overdue">Due Today</span>`;
  }
  if (diffDays === 1) {
    return `<span class="badge badge-prio-medium">Due Tomorrow</span>`;
  }
  return `<span class="badge">Due ${escapeHtml(dueDate)}</span>`;
}

function statusLabel(status) {
  if (status === "in-process") return "In-Process";
  if (status === "completed") return "Completed";
  return "Pending";
}

function priorityLabel(priority) {
  return priority.charAt(0).toUpperCase() + priority.slice(1);
}

function populateCategories() {
  const filterOpts = ['<option value="all">All Categories</option>'];
  const modalOpts = [];
  for (const cat of state.categories) {
    filterOpts.push(`<option value="${escapeHtml(cat)}">${escapeHtml(cat)}</option>`);
    modalOpts.push(`<option value="${escapeHtml(cat)}">${escapeHtml(cat)}</option>`);
  }
  els.filterCategory.innerHTML = filterOpts.join("");
  els.taskCategory.innerHTML = modalOpts.join("");
}

function setAuthMode(mode) {
  els.authError.classList.add("hidden");
  const isLogin = mode === "login";
  els.tabLogin.classList.toggle("active", isLogin);
  els.tabRegister.classList.toggle("active", !isLogin);
  els.loginForm.classList.toggle("hidden", !isLogin);
  els.registerForm.classList.toggle("hidden", isLogin);
}

function showAuth() {
  state.student = null;
  els.appView.classList.add("hidden");
  els.authView.classList.remove("hidden");
  setAuthMode("login");
}

function showApp(student) {
  state.student = student;
  els.authView.classList.add("hidden");
  els.appView.classList.remove("hidden");

  els.studentName.textContent = student.full_name;
  els.studentSub.textContent = student.student_code || student.email;
  els.studentAvatar.textContent = student.full_name.charAt(0).toUpperCase();
  els.welcomeHeading.textContent = `Welcome back, ${student.full_name.split(" ")[0]}`;

  els.navAdmin.classList.toggle("hidden", student.role !== "admin");

  populateCategories();
  switchPage("dashboard");
}

function switchPage(page) {
  state.activePage = page;
  const isDash = page === "dashboard";
  const isTasks = page === "tasks";
  const isAdmin = page === "admin";
  els.navDashboard.classList.toggle("active", isDash);
  els.navTasks.classList.toggle("active", isTasks);
  els.navAdmin.classList.toggle("active", isAdmin);
  els.pageDashboard.classList.toggle("hidden", !isDash);
  els.pageTasks.classList.toggle("hidden", !isTasks);
  els.pageAdmin.classList.toggle("hidden", !isAdmin);

  if (isDash) {
    loadDashboard();
  } else if (isTasks) {
    loadTasks();
  } else if (isAdmin) {
    loadAdminOverview();
  }
}

async function loadDashboard() {
  try {
    const data = await api("/api/dashboard");
    state.dashboard = data;
    renderDashboard(data);
  } catch (err) {
    if (err.status === 401) showAuth();
    else showToast(err.message, true);
  }
}

function renderDashboard(data) {
  const c = data.counts;
  els.statTotal.textContent = c.total;
  els.statPending.textContent = c.pending;
  els.statInProcess.textContent = c.in_process;
  els.statCompleted.textContent = c.completed;
  els.statRateBar.style.width = `${c.completion_rate}%`;
  els.statRateText.textContent = `${c.completion_rate}% overall completion`;
  els.statOverdueFoot.textContent =
    c.overdue > 0 ? `${c.overdue} overdue task${c.overdue > 1 ? "s" : ""}` : "No overdue tasks";

  if (!data.upcoming_tasks.length) {
    els.upcomingList.innerHTML = `
      <div class="empty-state">
        <div>No upcoming tasks yet. Create one or load sample academic tasks to explore.</div>
        <div class="empty-actions">
          <button class="btn btn-primary btn-sm" onclick="openTaskModal()">+ Create Task</button>
          <button class="btn btn-secondary btn-sm" onclick="loadSampleTasks()">Load Sample Tasks</button>
        </div>
      </div>`;
  } else {
    els.upcomingList.innerHTML = data.upcoming_tasks
      .map(
        (t) => `
      <div class="upcoming-item">
        <div>
          <div class="upcoming-title">${escapeHtml(t.title)}</div>
          <div class="upcoming-meta">
            <span class="badge badge-cat">${escapeHtml(t.category)}</span>
            <span class="badge badge-prio-${escapeHtml(t.priority)}">${priorityLabel(t.priority)}</span>
            <span class="badge badge-status-${escapeHtml(t.status)}">${statusLabel(t.status)}</span>
            ${formatDueBadge(t.due_date, t.status)}
            <span class="muted">${t.progress}%</span>
          </div>
        </div>
        <div class="action-group">
          ${
            t.status === "pending"
              ? `<button class="btn btn-secondary btn-sm" onclick="quickStatus(${t.id}, 'in-process')">Start</button>`
              : ""
          }
          <button class="btn btn-primary btn-sm" onclick="quickStatus(${t.id}, 'completed')">Complete</button>
        </div>
      </div>`
      )
      .join("");
  }

  const prio = data.active_priority_breakdown || {};
  els.prioritySummary.innerHTML = `
    <span class="badge badge-prio-high">High Active: ${prio.high || 0}</span>
    <span class="badge badge-prio-medium">Medium Active: ${prio.medium || 0}</span>
    <span class="badge badge-prio-low">Low Active: ${prio.low || 0}</span>
  `;

  if (!data.category_breakdown.length) {
    els.categoryBreakdown.innerHTML =
      '<div class="empty-state">Add tasks to see your category breakdown.</div>';
  } else {
    const total = Math.max(c.total, 1);
    els.categoryBreakdown.innerHTML = data.category_breakdown
      .map((item) => {
        const pct = Math.round((item.count / total) * 100);
        return `
        <div class="breakdown-row">
          <div class="breakdown-label">
            <span>${escapeHtml(item.category)}</span>
            <span>${item.count} (${pct}%)</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill" style="width: ${pct}%"></div>
          </div>
        </div>`;
      })
      .join("");
  }
}

async function loadTasks() {
  const params = new URLSearchParams({
    search: els.filterSearch.value.trim(),
    category: els.filterCategory.value,
    priority: els.filterPriority.value,
    status: els.filterStatus.value,
    sort: els.filterSort.value,
  });

  try {
    const data = await api(`/api/tasks?${params.toString()}`);
    state.tasks = data.tasks;
    renderTasks(data.tasks);
  } catch (err) {
    if (err.status === 401) showAuth();
    else showToast(err.message, true);
  }
}

function renderTasks(tasks) {
  els.tasksCountLabel.textContent = `Showing ${tasks.length} task${tasks.length === 1 ? "" : "s"}`;
  if (!tasks.length) {
    els.tasksList.innerHTML =
      '<div class="empty-state">No tasks match your current filters. Try clearing filters or creating a new task.</div>';
    return;
  }

  els.tasksList.innerHTML = tasks
    .map((t) => {
      const isDone = t.status === "completed";
      const nextBtn = isDone
        ? `<button class="btn btn-secondary btn-sm" onclick="quickStatus(${t.id}, 'pending')">Reopen</button>`
        : t.status === "pending"
        ? `<button class="btn btn-secondary btn-sm" onclick="quickStatus(${t.id}, 'in-process')">Start</button>
           <button class="btn btn-primary btn-sm" onclick="quickStatus(${t.id}, 'completed')">Complete</button>`
        : `<button class="btn btn-primary btn-sm" onclick="quickStatus(${t.id}, 'completed')">Complete</button>`;

      return `
      <article class="task-card${isDone ? " is-completed" : ""}">
        <div>
          <div class="task-card-top">
            <div class="task-title">${escapeHtml(t.title)}</div>
          </div>
          ${t.description ? `<p class="task-desc">${escapeHtml(t.description)}</p>` : ""}
          <div class="task-badges">
            <span class="badge badge-cat">${escapeHtml(t.category)}</span>
            <span class="badge badge-prio-${escapeHtml(t.priority)}">${priorityLabel(t.priority)}</span>
            <span class="badge badge-status-${escapeHtml(t.status)}">${statusLabel(t.status)}</span>
            ${formatDueBadge(t.due_date, t.status)}
          </div>
          <div class="task-progress-row">
            <span>Progress</span>
            <span><strong>${t.progress}%</strong></span>
          </div>
          <div class="progress-track">
            <div class="progress-fill" style="width: ${t.progress}%"></div>
          </div>
        </div>
        <div class="task-card-actions">
          <div class="action-group">${nextBtn}</div>
          <div class="action-group">
            <button class="btn btn-ghost btn-sm" onclick="openEditModal(${t.id})">Edit</button>
            <button class="btn btn-ghost btn-sm" onclick="openDeleteModal(${t.id})">Delete</button>
          </div>
        </div>
      </article>`;
    })
    .join("");
}

window.loadSampleTasks = async function () {
  try {
    const data = await api("/api/tasks/seed", { method: "POST", body: JSON.stringify({}) });
    showToast(data.message || "Sample tasks loaded.");
    if (state.activePage === "dashboard") await loadDashboard();
    else await loadTasks();
  } catch (err) {
    showToast(err.message, true);
  }
};

window.quickStatus = async function (taskId, newStatus) {
  try {
    await api(`/api/tasks/${taskId}`, {
      method: "PATCH",
      body: JSON.stringify({ status: newStatus }),
    });
    showToast(
      newStatus === "completed"
        ? "Task marked as completed (100%)."
        : `Task moved to ${statusLabel(newStatus)}.`
    );
    if (state.activePage === "dashboard") await loadDashboard();
    else await loadTasks();
  } catch (err) {
    showToast(err.message, true);
  }
};

function openTaskModal(task = null) {
  els.modalError.classList.add("hidden");
  if (task) {
    els.modalTitle.textContent = "Edit Task";
    els.taskId.value = task.id;
    els.taskTitle.value = task.title;
    els.taskDesc.value = task.description || "";
    els.taskCategory.value = task.category;
    els.taskDue.value = task.due_date;
    els.taskPriority.value = task.priority;
    els.taskStatus.value = task.status;
    els.taskProgress.value = task.progress;
    els.taskProgressLabel.textContent = `${task.progress}%`;
  } else {
    els.modalTitle.textContent = "Create New Task";
    els.taskId.value = "";
    els.taskForm.reset();
    const today = new Date().toISOString().split("T")[0];
    els.taskDue.value = today;
    els.taskPriority.value = "medium";
    els.taskStatus.value = "pending";
    els.taskProgress.value = 0;
    els.taskProgressLabel.textContent = "0%";
  }
  els.taskModal.classList.remove("hidden");
  els.taskTitle.focus();
}

window.openEditModal = async function (taskId) {
  const existing = state.tasks.find((t) => t.id === taskId);
  if (existing) {
    openTaskModal(existing);
    return;
  }
  try {
    const data = await api(`/api/tasks/${taskId}`);
    openTaskModal(data.task);
  } catch (err) {
    showToast(err.message, true);
  }
};

window.openDeleteModal = function (taskId) {
  const task = state.tasks.find((t) => t.id === taskId);
  state.deleteTargetId = taskId;
  els.deleteModalMsg.textContent = task
    ? `Are you sure you want to delete "${task.title}"? This action cannot be undone.`
    : "Are you sure you want to delete this task?";
  els.deleteModal.classList.remove("hidden");
};

function closeTaskModal() {
  els.taskModal.classList.add("hidden");
}

function closeDeleteModal() {
  state.deleteTargetId = null;
  els.deleteModal.classList.add("hidden");
}

// Event Listeners
els.tabLogin.addEventListener("click", () => setAuthMode("login"));
els.tabRegister.addEventListener("click", () => setAuthMode("register"));

els.loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  els.authError.classList.add("hidden");
  try {
    const data = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({
        email: document.getElementById("login-email").value,
        password: document.getElementById("login-password").value,
      }),
    });
    if (data.categories) state.categories = data.categories;
    showToast(`Welcome back, ${data.student.full_name}!`);
    showApp(data.student);
  } catch (err) {
    els.authError.textContent = err.message;
    els.authError.classList.remove("hidden");
  }
});

els.registerForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  els.authError.classList.add("hidden");
  const password = document.getElementById("reg-password").value;
  const confirm = document.getElementById("reg-confirm").value;
  if (password !== confirm) {
    els.authError.textContent = "Passwords do not match.";
    els.authError.classList.remove("hidden");
    return;
  }

  try {
    const data = await api("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({
        full_name: document.getElementById("reg-name").value,
        student_code: document.getElementById("reg-code").value,
        email: document.getElementById("reg-email").value,
        password,
      }),
    });
    if (data.categories) state.categories = data.categories;
    showToast("Account created! Welcome to STMS.");
    showApp(data.student);
  } catch (err) {
    els.authError.textContent = err.message;
    els.authError.classList.remove("hidden");
  }
});

document.getElementById("btn-logout").addEventListener("click", async () => {
  await api("/api/auth/logout", { method: "POST" }).catch(() => {});
  showToast("Logged out successfully.");
  showAuth();
});

els.navDashboard.addEventListener("click", () => switchPage("dashboard"));
els.navTasks.addEventListener("click", () => switchPage("tasks"));
els.navAdmin.addEventListener("click", () => switchPage("admin"));
document.getElementById("btn-dash-view-all").addEventListener("click", () => switchPage("tasks"));

document.getElementById("btn-new-task").addEventListener("click", () => openTaskModal());
document.getElementById("btn-tasks-new").addEventListener("click", () => openTaskModal());
document.getElementById("btn-close-modal").addEventListener("click", closeTaskModal);
document.getElementById("btn-cancel-modal").addEventListener("click", closeTaskModal);

els.taskStatus.addEventListener("change", () => {
  const val = els.taskStatus.value;
  if (val === "completed") {
    els.taskProgress.value = 100;
  } else if (val === "pending") {
    els.taskProgress.value = 0;
  } else if (Number(els.taskProgress.value) === 0 || Number(els.taskProgress.value) === 100) {
    els.taskProgress.value = 50;
  }
  els.taskProgressLabel.textContent = `${els.taskProgress.value}%`;
});

els.taskProgress.addEventListener("input", () => {
  const prog = Number(els.taskProgress.value);
  els.taskProgressLabel.textContent = `${prog}%`;
  if (prog === 100) els.taskStatus.value = "completed";
  else if (prog === 0 && els.taskStatus.value === "completed") els.taskStatus.value = "pending";
  else if (prog > 0 && prog < 100 && els.taskStatus.value !== "in-process") {
    els.taskStatus.value = "in-process";
  }
});

els.taskForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  els.modalError.classList.add("hidden");
  const id = els.taskId.value;
  const payload = {
    title: els.taskTitle.value,
    description: els.taskDesc.value,
    category: els.taskCategory.value,
    due_date: els.taskDue.value,
    priority: els.taskPriority.value,
    status: els.taskStatus.value,
    progress: Number(els.taskProgress.value),
  };

  try {
    if (id) {
      await api(`/api/tasks/${id}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("Task updated successfully.");
    } else {
      await api("/api/tasks", { method: "POST", body: JSON.stringify(payload) });
      showToast("Task created successfully.");
    }
    closeTaskModal();
    if (state.activePage === "dashboard") await loadDashboard();
    else await loadTasks();
  } catch (err) {
    els.modalError.textContent = err.message;
    els.modalError.classList.remove("hidden");
  }
});

document.getElementById("btn-close-delete").addEventListener("click", closeDeleteModal);
document.getElementById("btn-cancel-delete").addEventListener("click", closeDeleteModal);
document.getElementById("btn-confirm-delete").addEventListener("click", async () => {
  if (!state.deleteTargetId) return;
  try {
    await api(`/api/tasks/${state.deleteTargetId}`, { method: "DELETE" });
    showToast("Task deleted.");
    closeDeleteModal();
    if (state.activePage === "dashboard") await loadDashboard();
    else await loadTasks();
  } catch (err) {
    showToast(err.message, true);
  }
});

let searchTimer = null;
els.filterSearch.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadTasks, 220);
});

let adminSearchTimer = null;
const adminSearchInput = document.getElementById("admin-search");
adminSearchInput.addEventListener("input", () => {
  clearTimeout(adminSearchTimer);
  adminSearchTimer = setTimeout(loadAdminOverview, 220);
});

async function loadAdminOverview() {
  try {
    const q = encodeURIComponent(adminSearchInput.value.trim());
    const data = await api(`/api/admin/overview?search=${q}`);
    renderAdminOverview(data);
  } catch (err) {
    if (err.status === 401) showAuth();
    else showToast(err.message, true);
  }
}

function renderAdminOverview(data) {
  const s = data.stats;
  document.getElementById("admin-stat-students").textContent = s.total_students;
  document.getElementById("admin-stat-admins").textContent = `${s.total_admins} admin${s.total_admins === 1 ? "" : "s"}`;
  document.getElementById("admin-stat-tasks").textContent = s.total_tasks;
  document.getElementById("admin-stat-active").textContent = `${s.pending} pending • ${s.in_process} in-process`;
  document.getElementById("admin-stat-completed").textContent = s.completed;
  document.getElementById("admin-stat-rate").textContent = `${s.completion_rate}% completion rate`;
  document.getElementById("admin-stat-overdue").textContent = s.overdue;

  document.getElementById("admin-students-count").textContent = `${data.students.length} account${data.students.length === 1 ? "" : "s"}`;
  const tbody = document.getElementById("admin-students-body");
  if (!data.students.length) {
    tbody.innerHTML = '<tr><td colspan="6" class="muted">No matching accounts found.</td></tr>';
    return;
  }

  tbody.innerHTML = data.students
    .map((u) => {
      const isSelf = state.student && u.id === state.student.id;
      const nextRole = u.role === "admin" ? "student" : "admin";
      const roleBtnLabel = u.role === "admin" ? "Make Student" : "Make Admin";
      const joined = (u.created_at || "").split(" ")[0];
      return `
      <tr>
        <td>
          <strong>${escapeHtml(u.full_name)}</strong>
          <div class="small muted">${escapeHtml(u.email)}</div>
        </td>
        <td>${escapeHtml(u.student_code || "—")}</td>
        <td><span class="badge badge-role-${escapeHtml(u.role)}">${escapeHtml(u.role)}</span></td>
        <td>
          <strong>${u.total_tasks}</strong>
          <span class="small muted">(${u.pending_tasks} / ${u.in_process_tasks} / ${u.completed_tasks})</span>
        </td>
        <td class="small muted">${escapeHtml(joined)}</td>
        <td>
          <div class="action-group">
            <button class="btn btn-secondary btn-sm" ${isSelf ? "disabled" : ""} onclick="adminToggleRole(${u.id}, '${nextRole}')">${roleBtnLabel}</button>
            <button class="btn btn-danger btn-sm" ${isSelf ? "disabled" : ""} onclick="adminDeleteStudent(${u.id}, '${escapeHtml(u.full_name).replace(/'/g, "&#39;")}')">Delete</button>
          </div>
        </td>
      </tr>`;
    })
    .join("");
}

window.adminToggleRole = async function (userId, nextRole) {
  try {
    await api(`/api/admin/students/${userId}`, {
      method: "PATCH",
      body: JSON.stringify({ role: nextRole }),
    });
    showToast(`Role updated to ${nextRole}.`);
    await loadAdminOverview();
  } catch (err) {
    showToast(err.message, true);
  }
};

window.adminDeleteStudent = async function (userId, name) {
  if (!window.confirm(`Delete account "${name}" and all their tasks? This cannot be undone.`)) {
    return;
  }
  try {
    await api(`/api/admin/students/${userId}`, { method: "DELETE" });
    showToast("Account deleted.");
    await loadAdminOverview();
  } catch (err) {
    showToast(err.message, true);
  }
};
[els.filterCategory, els.filterPriority, els.filterStatus, els.filterSort].forEach((el) => {
  el.addEventListener("change", loadTasks);
});
document.getElementById("btn-reset-filters").addEventListener("click", () => {
  els.filterSearch.value = "";
  els.filterCategory.value = "all";
  els.filterPriority.value = "all";
  els.filterStatus.value = "all";
  els.filterSort.value = "due_date";
  loadTasks();
});

document.getElementById("btn-export-csv").addEventListener("click", () => {
  window.location.href = "/api/tasks/export";
});

const themeBtn = document.getElementById("btn-theme-toggle");
function applyTheme(theme) {
  const isDark = theme === "dark";
  document.body.classList.toggle("dark-theme", isDark);
  themeBtn.textContent = isDark ? "☀️" : "🌙";
  localStorage.setItem("stms_theme", theme);
}
applyTheme(localStorage.getItem("stms_theme") || "light");
themeBtn.addEventListener("click", () => {
  applyTheme(document.body.classList.contains("dark-theme") ? "light" : "dark");
});

// Initialize session on load
(async function init() {
  try {
    const data = await api("/api/auth/me");
    if (data.categories) state.categories = data.categories;
    showApp(data.student);
  } catch {
    showAuth();
  }
})();
