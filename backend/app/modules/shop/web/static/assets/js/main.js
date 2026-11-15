import { api, closeDrawer, enhance, esc, setUnauthorizedHandler, toast } from "./core.js";

const ROUTES = [
  { path: "dashboard", icon: "◆", label: "Tổng quan", load: () => import("./pages/dashboard.js") },
  { path: "catalog", icon: "▦", label: "Kho hàng", load: () => import("./pages/catalog.js") },
  { path: "orders", icon: "☰", label: "Đơn hàng", load: () => import("./pages/orders.js"), badge: "pending_orders" },
  { path: "warranty", icon: "⛨", label: "Bảo hành", load: () => import("./pages/warranty.js"), badge: "warranty_open" },
  { path: "users", icon: "◎", label: "Người dùng", load: () => import("./pages/users.js") },
  { path: "money", icon: "₫", label: "Tiền", load: () => import("./pages/money.js"), badge: "unmatched_payments" },
  { path: "events", icon: "✦", label: "Sự kiện", load: () => import("./pages/events.js") },
  { path: "game", icon: "◍", label: "Mini game", load: () => import("./pages/game.js") },
  { path: "rewards", icon: "✚", label: "Điểm danh & Refer", load: () => import("./pages/rewards.js") },
  { path: "reports", icon: "▤", label: "Báo cáo", load: () => import("./pages/reports.js") },
  { path: "coupons", icon: "%", label: "Mã giảm giá", load: () => import("./pages/coupons.js") },
  { path: "broadcast", icon: "✉", label: "Thông báo", load: () => import("./pages/broadcast.js") },
  { path: "blog", icon: "✎", label: "Blog", load: () => import("./pages/blog.js") },
];

const $ = (id) => document.getElementById(id);
let cleanup = null;
let renderToken = 0;

function renderNav(active, counts = {}) {
  $("nav").innerHTML = ROUTES.map((r) => {
    const n = r.badge ? counts[r.badge] || 0 : 0;
    return `<a href="#/${r.path}" class="${r.path === active ? "active" : ""}" ${r.path === active ? 'aria-current="page"' : ""}>
      <span class="ico" aria-hidden="true">${r.icon}</span><span class="lbl">${esc(r.label)}</span>
      ${n ? `<span class="badge-count" aria-label="${n} cần xử lý">${n}</span>` : ""}
    </a>`;
  }).join("");
}

let lastCounts = {};
export async function refreshCounts() {
  try {
    const d = await api("/dashboard");
    lastCounts = {
      pending_orders: d.pending_orders,
      unmatched_payments: d.unmatched_payments,
      warranty_open: d.warranty_open,
    };
    renderNav(currentPath(), lastCounts);
  } catch {
    /* ignore */
  }
}

function currentPath() {
  const p = location.hash.replace(/^#\/?/, "").split("?")[0];
  return ROUTES.some((r) => r.path === p) ? p : "dashboard";
}

async function route() {
  const token = ++renderToken;
  const path = currentPath();
  const def = ROUTES.find((r) => r.path === path);
  renderNav(path, lastCounts);
  closeDrawer();
  if (cleanup) {
    try {
      cleanup();
    } catch {
      /* ignore */
    }
    cleanup = null;
  }
  // Thay #view bằng node mới để bỏ hết event listener của trang trước
  const old = $("view");
  const view = old.cloneNode(false);
  old.replaceWith(view);
  view.innerHTML = `<div class="bento">${'<div class="tile glass skeleton span-3"></div>'.repeat(4)}<div class="tile glass skeleton span-12" style="min-height:280px"></div></div>`;
  const oldActions = $("pageActions");
  const actions = oldActions.cloneNode(false);
  oldActions.replaceWith(actions);

  const mod = await def.load();
  if (token !== renderToken) return;
  $("pageTitle").textContent = mod.title;
  $("pageEyebrow").textContent = mod.eyebrow || def.label;
  document.title = `${mod.title} · Shop Control`;
  try {
    cleanup = (await mod.render(view, { actions, refreshCounts })) || null;
    enhance(view);
    enhance(actions);
  } catch (e) {
    if (e.status === 401) return;
    view.innerHTML = `<div class="tile glass span-12"><div class="empty"><span class="big">⚠</span>${esc(e.message || "Lỗi tải trang")}</div></div>`;
  }
  window.scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
}

/** Hết phiên / đăng xuất: tải lại trang -> server trả 404 (không lộ trang đăng nhập). */
function leave() {
  location.replace("/admin/");
}

function setupContrast() {
  const btn = $("contrastBtn");
  const sync = () => btn.setAttribute("aria-pressed", String(document.documentElement.dataset.contrast === "high"));
  sync();
  btn.addEventListener("click", () => {
    const high = document.documentElement.dataset.contrast !== "high";
    if (high) document.documentElement.dataset.contrast = "high";
    else delete document.documentElement.dataset.contrast;
    try {
      localStorage.setItem("contrast", high ? "high" : "normal");
    } catch {
      /* ignore */
    }
    sync();
    toast(high ? "Đã bật tương phản cao" : "Đã tắt tương phản cao", "info");
  });
}

function setupMobileMenu() {
  const side = $("side");
  const btn = $("menuBtn");
  const backdrop = $("sideBackdrop");
  const set = (open) => {
    side.classList.toggle("open", open);
    backdrop.classList.toggle("open", open);
    btn.setAttribute("aria-expanded", String(open));
    btn.textContent = open ? "✕" : "☰";
  };
  btn.addEventListener("click", () => set(!side.classList.contains("open")));
  backdrop.addEventListener("click", () => set(false));
  side.addEventListener("click", (e) => e.target.closest("a") && set(false));
  document.addEventListener("keydown", (e) => e.key === "Escape" && side.classList.contains("open") && set(false));
  window.addEventListener("hashchange", () => set(false));
}

async function boot() {
  setUnauthorizedHandler(leave);
  try {
    await api("/me");
  } catch {
    return leave();
  }
  setupContrast();
  setupMobileMenu();
  $("logoutBtn").addEventListener("click", async () => {
    await api("/logout", { method: "POST" }).catch(() => {});
    leave();
  });
  window.addEventListener("hashchange", route);
  await route();
  refreshCounts();
  setInterval(refreshCounts, 60_000);
}

boot();
