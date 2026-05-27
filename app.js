async function fetchBooks() {
    const tableBody = document.getElementById("booksTableBody");
    if (!tableBody) return;

    const q = (document.getElementById("searchInput") || {}).value || "";
    const category = (document.getElementById("categoryInput") || {}).value || "";
    const url = `/books/search?q=${encodeURIComponent(q)}&category=${encodeURIComponent(category)}`;
    const resp = await fetch(url);
    const books = await resp.json();

    tableBody.innerHTML = "";
    const firstHeading = tableBody.closest("table").querySelector("thead th:first-child").innerText;
    const colSpan = firstHeading === "ID" ? 7 : 4;
    if (!books.length) {
        tableBody.innerHTML = `<tr><td colspan="${colSpan}" class="text-center text-muted py-4">No books match your search.</td></tr>`;
        return;
    }

    books.forEach((book) => {
        const tr = document.createElement("tr");
        if (firstHeading === "ID") {
            tr.innerHTML = `
                <td>${book.id}</td>
                <td>${book.title}</td>
                <td>${book.author}</td>
                <td>${book.category}</td>
                <td>${book.quantity}</td>
                <td>${book.available_quantity}</td>
                <td><span class="badge text-bg-secondary">Use full table for actions</span></td>
            `;
        } else {
            tr.innerHTML = `
                <td>${book.title}</td>
                <td>${book.author}</td>
                <td>${book.category}</td>
                <td>
                    <form method="POST" action="/books/issue/${book.id}">
                        <button class="btn btn-sm btn-primary" ${book.available_quantity <= 0 ? "disabled" : ""}>
                            ${book.available_quantity <= 0 ? "Unavailable" : "Borrow"}
                        </button>
                    </form>
                </td>
            `;
        }
        tableBody.appendChild(tr);
    });
}

function initSidebar() {
    const sidebar = document.getElementById("appSidebar");
    const openBtn = document.getElementById("sidebarOpenBtn");
    const closeBtn = document.getElementById("sidebarCloseBtn");
    if (!sidebar) return;
    if (openBtn) {
        openBtn.addEventListener("click", () => sidebar.classList.add("open"));
    }
    if (closeBtn) {
        closeBtn.addEventListener("click", () => sidebar.classList.remove("open"));
    }
}

function getAnalyticsData() {
    const adminDataNode = document.getElementById("admin-analytics-data");
    const studentDataNode = document.getElementById("student-analytics-data");
    const node = adminDataNode || studentDataNode;
    if (!node) return null;
    try {
        return JSON.parse(node.textContent);
    } catch (e) {
        return null;
    }
}

function createGradient(ctx, colorA, colorB) {
    const gradient = ctx.createLinearGradient(0, 0, 0, 250);
    gradient.addColorStop(0, colorA);
    gradient.addColorStop(1, colorB);
    return gradient;
}

function initCharts() {
    const analytics = getAnalyticsData();
    if (!analytics || typeof Chart === "undefined") return;

    const trendCanvas = document.getElementById("borrowTrendChart");
    if (trendCanvas) {
        const trendCtx = trendCanvas.getContext("2d");
        new Chart(trendCtx, {
            type: "line",
            data: {
                labels: analytics.monthly_labels,
                datasets: [{
                    label: "Borrows",
                    data: analytics.monthly_values,
                    borderColor: "#3b82f6",
                    backgroundColor: createGradient(trendCtx, "rgba(59,130,246,0.35)", "rgba(59,130,246,0.02)"),
                    fill: true,
                    tension: 0.35,
                    pointRadius: 4,
                    pointBackgroundColor: "#1d4ed8"
                }]
            },
            options: {
                responsive: true,
                plugins: { legend: { display: false } },
                scales: { y: { beginAtZero: true, ticks: { precision: 0 } } }
            }
        });
    }

    const categoryCanvas = document.getElementById("categoryChart");
    if (categoryCanvas) {
        const categoryCtx = categoryCanvas.getContext("2d");
        new Chart(categoryCtx, {
            type: "bar",
            data: {
                labels: analytics.category_labels,
                datasets: [{
                    label: "Borrows",
                    data: analytics.category_values,
                    backgroundColor: ["#3b82f6", "#8b5cf6", "#22c55e", "#f59e0b", "#ef4444", "#14b8a6"],
                    borderRadius: 8
                }]
            },
            options: {
                responsive: true,
                plugins: { legend: { display: false } },
                scales: { y: { beginAtZero: true, ticks: { precision: 0 } } }
            }
        });
    }
}

function initThemeToggle() {
    const btn = document.getElementById("themeToggleBtn");
    if (!btn) return;
    const savedTheme = localStorage.getItem("lms-theme");
    if (savedTheme === "dark") {
        document.body.classList.add("dark-theme");
        btn.innerHTML = '<i class="bi bi-sun me-1"></i>Light';
    }

    btn.addEventListener("click", () => {
        document.body.classList.toggle("dark-theme");
        const isDark = document.body.classList.contains("dark-theme");
        localStorage.setItem("lms-theme", isDark ? "dark" : "light");
        btn.innerHTML = isDark
            ? '<i class="bi bi-sun me-1"></i>Light'
            : '<i class="bi bi-moon-stars me-1"></i>Theme';
    });
}

async function fetchNotifications() {
    const list = document.getElementById("notificationList");
    const countBadge = document.getElementById("notificationCountBadge");
    if (!list || !countBadge) return;
    try {
        const resp = await fetch("/api/notifications");
        const data = await resp.json();
        countBadge.textContent = data.count || 0;
        list.innerHTML = "";
        if (!data.items || !data.items.length) {
            list.innerHTML = `<p class="text-muted mb-0">No new alerts.</p>`;
            return;
        }
        data.items.forEach((item) => {
            const div = document.createElement("div");
            div.className = `notification-item ${item.level || "info"}`;
            div.textContent = item.message;
            list.appendChild(div);
        });
    } catch (err) {
        list.innerHTML = `<p class="text-danger mb-0">Unable to load notifications.</p>`;
    }
}

function initNotificationsPanel() {
    const panel = document.getElementById("notificationPanel");
    const openBtn = document.getElementById("openNotificationsBtn");
    const closeBtn = document.getElementById("closeNotificationsBtn");
    if (!panel || !openBtn || !closeBtn) return;

    openBtn.addEventListener("click", () => panel.classList.add("open"));
    closeBtn.addEventListener("click", () => panel.classList.remove("open"));
    document.addEventListener("click", (event) => {
        if (!panel.contains(event.target) && !openBtn.contains(event.target)) {
            panel.classList.remove("open");
        }
    });

    fetchNotifications();
    setInterval(fetchNotifications, 20000);
}

async function sendChatMessage() {
    const input = document.getElementById("chatInput");
    const box = document.getElementById("chatMessages");
    if (!input || !box) return;

    const message = input.value.trim();
    if (!message) return;
    box.innerHTML += `<div class="chat-msg user"><strong>You:</strong> ${message}</div>`;
    input.value = "";

    box.innerHTML += `<div class="chat-msg bot"><strong>Bot:</strong> typing...</div>`;
    box.scrollTop = box.scrollHeight;

    const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message })
    });
    const data = await res.json();
    const typingNode = box.querySelector(".chat-msg.bot:last-child");
    if (typingNode) {
        typingNode.innerHTML = `<strong>Bot:</strong> ${data.reply}`;
    }
    box.scrollTop = box.scrollHeight;
}

document.addEventListener("DOMContentLoaded", () => {
    const searchInput = document.getElementById("searchInput");
    const categoryInput = document.getElementById("categoryInput");
    const chatSendBtn = document.getElementById("chatSendBtn");
    const chatInput = document.getElementById("chatInput");

    if (searchInput) {
        fetchBooks();
        searchInput.addEventListener("input", fetchBooks);
    }
    if (categoryInput) categoryInput.addEventListener("input", fetchBooks);
    if (chatSendBtn) chatSendBtn.addEventListener("click", sendChatMessage);
    if (chatInput) {
        chatInput.addEventListener("keypress", (e) => {
            if (e.key === "Enter") sendChatMessage();
        });
    }
    initThemeToggle();
    initSidebar();
    initNotificationsPanel();
    initCharts();
});
