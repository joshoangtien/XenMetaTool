// Core helpers: API, safe HTML templating, formatting, UI micro-interactions.

// ---------- safe HTML ----------
const RAW = Symbol("raw");
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ESC[c]);
}

/** Đánh dấu chuỗi HTML đã an toàn (chỉ dùng cho HTML do chính code tạo ra). */
export function raw(str) {
  return { [RAW]: true, value: String(str) };
}

function renderValue(v) {
  if (v == null || v === false) return "";
  if (Array.isArray(v)) return v.map(renderValue).join("");
  if (typeof v === "object" && v[RAW]) return v.value;
  return esc(v);
}

/** Tagged template: mọi giá trị chèn vào đều được escape, trừ raw()/html`` lồng nhau. */
export function html(strings, ...values) {
  let out = "";
  strings.forEach((s, i) => {
    out += s;
    if (i < values.length) out += renderValue(values[i]);
  });
  return raw(out);
}

export function mount(el, tpl) {
  el.innerHTML = tpl[RAW] ? tpl.value : esc(tpl);
  enhance(el);
  return el;
}

// ---------- API ----------
export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

let onUnauthorized = () => {};

async function sessionAlive() {
  try {
    return (await fetch("/api/admin/me", { credentials: "same-origin" })).ok;
  } catch {
    return true; // mất mạng: không coi là hết phiên
  }
}
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

export async function api(path, { method = "GET", body, query } = {}) {
  let url = "/api/admin" + path;
  if (query) {
    const qs = new URLSearchParams(Object.entries(query).filter(([, v]) => v !== "" && v != null));
    if ([...qs].length) url += "?" + qs;
  }
  const res = await fetch(url, {
    method,
    credentials: "same-origin",
    headers: { "X-Admin-Request": "1", ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  // Hết phiên: server trả 404 cho mọi đường dẫn admin. Phân biệt với "không tìm thấy dữ liệu" bằng cách hỏi /me.
  if (res.status === 404 && path !== "/me" && !(await sessionAlive())) {
    onUnauthorized();
    throw new ApiError("Phiên đăng nhập đã hết hạn", 401);
  }
  const data = res.headers.get("content-type")?.includes("json") ? await res.json() : await res.text();
  if (!res.ok) throw new ApiError((data && data.error) || `Lỗi ${res.status}`, res.status);
  return data;
}

// ---------- format ----------
const nf = new Intl.NumberFormat("vi-VN");
export const money = (n) => nf.format(Math.round(n || 0)) + "đ";
export const num = (n) => nf.format(n || 0);
export function compact(n) {
  const a = Math.abs(n);
  if (a >= 1e9) return (n / 1e9).toFixed(a >= 1e10 ? 0 : 1).replace(".0", "") + "B";
  if (a >= 1e6) return (n / 1e6).toFixed(a >= 1e7 ? 0 : 1).replace(".0", "") + "M";
  if (a >= 1e4) return Math.round(n / 1e3) + "K";
  return nf.format(n);
}
export const compactMoney = (n) => compact(n) + "đ";
const dtf = new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const df = new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit" });
export const dt = (iso) => (iso ? dtf.format(new Date(iso)) : "—");
export const day = (iso) => df.format(new Date(iso + (iso.length === 10 ? "T00:00:00" : "")));
export function ago(iso) {
  if (!iso) return "—";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "vừa xong";
  if (s < 3600) return Math.floor(s / 60) + " phút trước";
  if (s < 86400) return Math.floor(s / 3600) + " giờ trước";
  return Math.floor(s / 86400) + " ngày trước";
}
export function toLocalInput(iso) {
  const d = iso ? new Date(iso) : new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
export const fromLocalInput = (value) => new Date(value).toISOString();
export const isoDate = (d) => {
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

export const ORDER_STATUS = {
  awaiting_payment: { label: "Chờ chuyển khoản", cls: "serious", icon: "₫" },
  pending: { label: "Chờ giao", cls: "warning", icon: "◷" },
  completed: { label: "Hoàn thành", cls: "good", icon: "✓" },
  cancelled: { label: "Đã hủy", cls: "critical", icon: "✕" },
  expired: { label: "Hết hạn", cls: "neutral", icon: "⌛" },
};
export const PAYMENT_STATUS = {
  pending: { label: "Chưa khớp", cls: "warning", icon: "?" },
  success: { label: "Đã cộng", cls: "good", icon: "✓" },
  failed: { label: "Lỗi", cls: "critical", icon: "✕" },
};
export const TX_TYPES = {
  topup: "Nạp tiền",
  purchase: "Mua hàng",
  refund: "Hoàn tiền",
  referral: "Hoa hồng",
  admin_adjust: "Điều chỉnh",
  game_cost: "Lượt quay",
  game_prize: "Trúng thưởng",
  event_bonus: "Khuyến mãi nạp",
  warranty_refund: "Hoàn bảo hành",
  checkin: "Điểm danh",
};
export function badge(map, key) {
  const s = map[key] || { label: key, cls: "neutral", icon: "•" };
  return html`<span class="badge ${s.cls}"><span aria-hidden="true">${s.icon}</span>${s.label}</span>`;
}

// ---------- toast ----------
const TOAST_MAX = 4;
const TOAST_ICON = { ok: "✓", err: "✕", info: "ℹ", warn: "!" };

/** Thông báo nổi. type: ok | err | info | warn. Lỗi hiện lâu hơn; có nút đóng; tối đa 4 cái. */
export function toast(message, type = "ok", { duration } = {}) {
  const box = document.getElementById("toasts");
  while (box.children.length >= TOAST_MAX) box.firstElementChild.remove();
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.setAttribute("role", type === "err" ? "alert" : "status");
  const icon = document.createElement("span");
  icon.textContent = TOAST_ICON[type] || "ℹ";
  icon.setAttribute("aria-hidden", "true");
  const text = document.createElement("span");
  text.className = "t-msg";
  text.textContent = message;
  const close = document.createElement("button");
  close.className = "t-close";
  close.type = "button";
  close.setAttribute("aria-label", "Đóng thông báo");
  close.textContent = "✕";
  el.append(icon, text, close);
  box.append(el);
  let timer;
  const dismiss = () => {
    clearTimeout(timer);
    if (el.classList.contains("out")) return;
    el.classList.add("out");
    el.addEventListener("animationend", () => el.remove(), { once: true });
  };
  const arm = () => (timer = setTimeout(dismiss, duration ?? (type === "err" ? 6000 : 3600)));
  close.addEventListener("click", dismiss);
  el.addEventListener("pointerenter", () => clearTimeout(timer));
  el.addEventListener("pointerleave", arm);
  arm();
  return { close: dismiss };
}

export async function run(promise, okMessage) {
  try {
    const res = await promise;
    if (okMessage) toast(okMessage);
    return res;
  } catch (e) {
    if (e.status !== 401) toast(e.message || "Có lỗi xảy ra", "err");
    throw e;
  }
}

// ---------- drawer ----------
const drawer = () => document.getElementById("drawer");
let lastFocus = null;
/**
 * Mở panel bên phải: header (tiêu đề + ✕) và footer cố định, chỉ phần thân cuộn.
 * footer: các nút chính (Xóa bên trái — Đóng + nút chính bên phải). Trả về cả panel
 * nên querySelector tìm được cả nút trong thân lẫn trong footer.
 */
export function openDrawer(title, tpl, { footer } = {}) {
  lastFocus = document.activeElement;
  document.getElementById("drawerTitle").textContent = title;
  const body = document.getElementById("drawerBody");
  const foot = document.getElementById("drawerFoot");
  mount(body, tpl);
  body.scrollTop = 0;
  if (footer) mount(foot, footer);
  else foot.replaceChildren();
  foot.hidden = !footer;
  enhance(foot);
  drawer().classList.add("open");
  drawer().setAttribute("aria-hidden", "false");
  setTimeout(() => body.querySelector("input, textarea, select, button")?.focus(), 350);
  return document.getElementById("drawerPanel");
}
/**
 * Footer chuẩn cho mọi panel: [Xóa] … [Đóng] [nút chính]. Chỉ dùng các nhãn ngắn: Lưu, Thêm, Chỉnh sửa, Xóa, Đóng…
 * remove: { id, label } (mặc định id "del", nhãn "Xóa"); primary: nhãn nút chính (id mặc định "save").
 */
export function drawerFooter({ remove, primary, primaryId = "save", extra } = {}) {
  return html`${remove ? html`<button type="button" class="btn danger foot-start" id="${remove.id || "del"}">${remove.label || "Xóa"}</button>` : ""}
    ${extra || ""}
    <button type="button" class="btn ghost" data-close>Đóng</button>
    ${primary ? html`<button type="button" class="btn primary" id="${primaryId}">${primary}</button>` : ""}`;
}

export function closeDrawer() {
  drawer().classList.remove("open");
  drawer().setAttribute("aria-hidden", "true");
  lastFocus?.focus?.();
}
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-close]")) closeDrawer();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && drawer().classList.contains("open")) closeDrawer();
});

// ---------- micro-interactions ----------
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

export function countUp(el, to, format = num, duration = 900) {
  const from = Number(el.dataset.current || 0);
  el.dataset.current = to;
  if (reduceMotion || from === to) {
    el.textContent = format(to);
    return;
  }
  const start = performance.now();
  const step = (t) => {
    const p = Math.min(1, (t - start) / duration);
    const eased = 1 - Math.pow(1 - p, 4);
    el.textContent = format(from + (to - from) * eased);
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function addTilt(tile) {
  if (reduceMotion || tile.dataset.tilt === "off" || tile.__tilt) return;
  tile.__tilt = true;
  const shine = document.createElement("div");
  shine.className = "tile-shine";
  tile.prepend(shine);
  tile.addEventListener("pointermove", (e) => {
    const r = tile.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width;
    const y = (e.clientY - r.top) / r.height;
    tile.style.setProperty("--mx", `${x * 100}%`);
    tile.style.setProperty("--my", `${y * 100}%`);
    if (e.pointerType === "mouse") {
      tile.style.transform = `perspective(900px) rotateX(${(0.5 - y) * 5}deg) rotateY(${(x - 0.5) * 6}deg) translateZ(0)`;
    }
  });
  tile.addEventListener("pointerleave", () => {
    tile.style.transform = "";
  });
}

function addRipple(btn) {
  if (btn.__ripple) return;
  btn.__ripple = true;
  btn.addEventListener("pointerdown", (e) => {
    const r = btn.getBoundingClientRect();
    const size = Math.max(r.width, r.height);
    const span = document.createElement("span");
    span.className = "ripple";
    span.style.width = span.style.height = `${size}px`;
    span.style.left = `${e.clientX - r.left - size / 2}px`;
    span.style.top = `${e.clientY - r.top - size / 2}px`;
    btn.append(span);
    span.addEventListener("animationend", () => span.remove());
  });
}

/** Gắn hiệu ứng cho phần tử mới render. */
/** Gắn nhãn cột cho từng ô (bảng chuyển sang dạng thẻ trên mobile). */
function labelTables(root) {
  root.querySelectorAll("table.table").forEach((table) => {
    const heads = [...table.querySelectorAll("thead th")].map((th) => th.textContent.trim());
    table.querySelectorAll("tbody tr").forEach((tr) => {
      [...tr.children].forEach((td, i) => {
        if (!td.hasAttribute("data-label")) td.setAttribute("data-label", heads[i] || "");
      });
    });
  });
}

export function enhance(root) {
  labelTables(root);
  enhanceSelects(root);
  root.querySelectorAll(".tile").forEach(addTilt);
  root.querySelectorAll(".btn").forEach(addRipple);
  root.querySelectorAll("[data-count]").forEach((el) => {
    const fmt = el.dataset.format === "money" ? money : el.dataset.format === "compactMoney" ? compactMoney : num;
    countUp(el, Number(el.dataset.count), fmt);
  });
  root.querySelectorAll(".tile").forEach((t, i) => {
    t.style.animationDelay = `${Math.min(i, 12) * 45}ms`;
  });
}

// ---------- tooltip ----------
const tip = () => document.getElementById("tooltip");
export function showTip(x, y, tpl) {
  const el = tip();
  el.innerHTML = tpl.value;
  el.hidden = false;
  const w = el.offsetWidth;
  const clampedX = Math.min(window.innerWidth - w / 2 - 8, Math.max(w / 2 + 8, x));
  el.style.left = `${clampedX}px`;
  el.style.top = `${Math.max(el.offsetHeight + 16, y)}px`;
}
export function hideTip() {
  tip().hidden = true;
}

// ---------- form ----------
export function formData(form) {
  const out = {};
  for (const el of form.elements) {
    if (!el.name) continue;
    if (el.type === "checkbox") out[el.name] = el.checked;
    else if (el.type === "number") out[el.name] = el.value === "" ? null : Number(el.value);
    else out[el.name] = el.value;
  }
  return out;
}

export function debounce(fn, ms = 300) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

export function pager(page, pages, onGo) {
  const id = "pg" + Math.random().toString(36).slice(2, 7);
  setTimeout(() => {
    document.getElementById(id)?.addEventListener("click", (e) => {
      const b = e.target.closest("[data-page]");
      if (b) onGo(Number(b.dataset.page));
    });
  });
  return html`<div class="pager" id="${id}">
    <button class="btn sm ghost" data-page="${page - 1}" ${page <= 1 ? raw("disabled") : ""}>←</button>
    <span>${page} / ${pages}</span>
    <button class="btn sm ghost" data-page="${page + 1}" ${page >= pages ? raw("disabled") : ""}>→</button>
  </div>`;
}

// ---------- modal xác nhận (thay cho confirm() mặc định của trình duyệt) ----------
let modalSeq = 0;

/**
 * Hộp thoại xác nhận đồng bộ giao diện. Trả về Promise<boolean>.
 * message: chuỗi thường hoặc html`` (đã escape an toàn).
 * danger: nút xác nhận màu đỏ + focus mặc định vào nút Hủy để tránh bấm nhầm Enter.
 */
export function confirmDialog({
  title = "Xác nhận",
  message = "",
  confirmText = "Đồng ý",
  cancelText = "Đóng",
  danger = false,
  icon,
} = {}) {
  return new Promise((resolve) => {
    const id = `modal${++modalSeq}`;
    const prevFocus = document.activeElement;
    const root = document.createElement("div");
    root.className = "modal";
    root.innerHTML = html`<div class="modal-backdrop" data-act="cancel"></div>
      <div class="modal-card ${danger ? "danger" : ""}" role="alertdialog" aria-modal="true"
           aria-labelledby="${id}-t" aria-describedby="${id}-m">
        <header class="modal-head">
          <span class="modal-icon" aria-hidden="true">${icon || (danger ? "!" : "?")}</span>
          <h2 class="modal-title" id="${id}-t">${title}</h2>
        </header>
        <div class="modal-body"><div class="modal-msg" id="${id}-m">${message}</div></div>
        <footer class="modal-actions">
          <button type="button" class="btn ghost" data-act="cancel">${cancelText}</button>
          <button type="button" class="btn ${danger ? "danger" : "primary"}" data-act="ok">${confirmText}</button>
        </footer>
      </div>`.value;
    document.body.append(root);
    enhance(root);
    requestAnimationFrame(() => root.classList.add("open"));

    const buttons = [...root.querySelectorAll(".modal-actions .btn")];
    let done = false;
    const close = (ok) => {
      if (done) return;
      done = true;
      document.removeEventListener("keydown", onKey, true);
      root.classList.remove("open");
      root.classList.add("closing");
      setTimeout(() => root.remove(), 220);
      prevFocus?.focus?.();
      resolve(ok);
    };
    const onKey = (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopImmediatePropagation(); // không đóng luôn drawer phía sau
        close(false);
      } else if (e.key === "Tab") {
        // giữ focus trong modal
        e.preventDefault();
        const i = buttons.indexOf(document.activeElement);
        buttons[(i + (e.shiftKey ? -1 : 1) + buttons.length) % buttons.length].focus();
      }
    };
    document.addEventListener("keydown", onKey, true);
    root.addEventListener("click", (e) => {
      const act = e.target.closest("[data-act]");
      if (act) close(act.dataset.act === "ok");
    });
    (danger ? buttons[0] : buttons[1]).focus();
  });
}

// ---------- upload file có tiến trình ----------
export function uploadFile(path, file, onProgress = () => {}, extra = {}) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/admin" + path);
    xhr.setRequestHeader("X-Admin-Request", "1");
    xhr.responseType = "json";
    xhr.upload.addEventListener("progress", (e) => e.lengthComputable && onProgress(e.loaded / e.total));
    xhr.addEventListener("load", () => {
      if (xhr.status === 404) {
        return sessionAlive().then((alive) => {
          if (!alive) onUnauthorized();
          reject(new ApiError(alive ? "Không tìm thấy" : "Phiên đăng nhập đã hết hạn", alive ? 404 : 401));
        });
      }
      if (xhr.status >= 200 && xhr.status < 300) return resolve(xhr.response);
      reject(new ApiError(xhr.response?.error || `Lỗi ${xhr.status}`, xhr.status));
    });
    xhr.addEventListener("error", () => reject(new ApiError("Mất kết nối khi upload", 0)));
    const fd = new FormData();
    for (const [k, v] of Object.entries(extra)) fd.append(k, v);
    for (const f of Array.isArray(file) ? file : [file]) fd.append("file", f, f.name);
    xhr.send(fd);
  });
}

export function fileSize(bytes) {
  if (!bytes) return "0 B";
  const u = ["B", "KB", "MB", "GB"];
  const i = Math.min(u.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / 1024 ** i).toFixed(i ? 1 : 0)} ${u[i]}`;
}


/**
 * Modal có ô nhập (thay prompt() / form nằm lẫn trong trang). Trả về object giá trị hoặc null nếu hủy.
 * fields: [{ name, label, type="text"|"number"|"textarea"|"select", value, placeholder, required, min, max, step, options:[[v,l]] }]
 */
export function formDialog({ title, message = "", fields = [], confirmText = "Lưu", cancelText = "Đóng", danger = false, icon } = {}) {
  return new Promise((resolve) => {
    const id = `modal${++modalSeq}`;
    const prevFocus = document.activeElement;
    const root = document.createElement("div");
    root.className = "modal";
    const fieldHtml = fields.map((f) => {
      const attrs = raw(
        [
          f.required ? "required" : "",
          f.min != null ? `min="${esc(f.min)}"` : "",
          f.max != null ? `max="${esc(f.max)}"` : "",
          f.step != null ? `step="${esc(f.step)}"` : "",
          f.maxlength ? `maxlength="${esc(f.maxlength)}"` : "",
          f.minlength ? `minlength="${esc(f.minlength)}"` : "",
        ].join(" "),
      );
      let control;
      if (f.type === "textarea") {
        control = html`<textarea class="textarea prose" name="${f.name}" placeholder="${f.placeholder || ""}" ${attrs}>${f.value ?? ""}</textarea>`;
      } else if (f.type === "select") {
        control = html`<select class="select" name="${f.name}" ${attrs}>${(f.options || []).map(
          ([v, l]) => html`<option value="${v}" ${String(f.value ?? "") === String(v) ? raw("selected") : ""}>${l}</option>`,
        )}</select>`;
      } else {
        control = html`<input class="input" type="${f.type || "text"}" name="${f.name}" value="${f.value ?? ""}" placeholder="${f.placeholder || ""}" ${attrs}>`;
      }
      return html`<label class="field"><span>${f.label}</span>${control}${f.hint ? html`<small class="field-hint">${f.hint}</small>` : ""}</label>`;
    });
    root.innerHTML = html`<div class="modal-backdrop" data-act="cancel"></div>
      <form class="modal-card ${danger ? "danger" : ""}" role="dialog" aria-modal="true" aria-labelledby="${id}-t" novalidate>
        <header class="modal-head">
          <span class="modal-icon" aria-hidden="true">${icon || (danger ? "!" : "✎")}</span>
          <h2 class="modal-title" id="${id}-t">${title}</h2>
        </header>
        <div class="modal-body">
          ${message ? html`<div class="modal-msg">${message}</div>` : ""}
          <div class="modal-form">${fieldHtml}</div>
        </div>
        <footer class="modal-actions">
          <button type="button" class="btn ghost" data-act="cancel">${cancelText}</button>
          <button type="submit" class="btn ${danger ? "danger" : "primary"}">${confirmText}</button>
        </footer>
      </form>`.value;
    document.body.append(root);
    enhance(root);
    requestAnimationFrame(() => root.classList.add("open"));
    const form = root.querySelector("form");
    const focusables = () => [...root.querySelectorAll("input, textarea, button")].filter((el) => el.tabIndex !== -1);
    let done = false;
    const close = (value) => {
      if (done) return;
      done = true;
      document.removeEventListener("keydown", onKey, true);
      root.classList.remove("open");
      root.classList.add("closing");
      setTimeout(() => root.remove(), 220);
      prevFocus?.focus?.();
      resolve(value);
    };
    const onKey = (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopImmediatePropagation();
        close(null);
      } else if (e.key === "Tab") {
        const list = focusables();
        const i = list.indexOf(document.activeElement);
        if (e.shiftKey && i <= 0) (e.preventDefault(), list[list.length - 1].focus());
        else if (!e.shiftKey && i === list.length - 1) (e.preventDefault(), list[0].focus());
      }
    };
    document.addEventListener("keydown", onKey, true);
    root.addEventListener("click", (e) => {
      if (e.target.closest('[data-act="cancel"]')) close(null);
    });
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      if (!form.reportValidity()) return;
      const out = {};
      for (const f of fields) {
        const el = form.elements[f.name];
        out[f.name] = f.type === "number" ? (el.value === "" ? null : Number(el.value)) : el.value;
      }
      close(out);
    });
    (form.querySelector("input, .dd-trigger, textarea") || form.querySelector('button[type="submit"]')).focus();
  });
}


// ---------- dropdown tự vẽ: thay danh sách xổ mặc định (không style được) của <select> ----------
// <select> gốc vẫn giữ nguyên (ẩn) để form/formData/sự kiện "change" chạy như cũ.
let openDropdown = null;

function enhanceSelects(root) {
  root.querySelectorAll("select.select:not([data-dd])").forEach(buildDropdown);
}

function fieldLabel(sel) {
  const span = sel.closest("label")?.querySelector(":scope > span");
  return sel.getAttribute("aria-label") || span?.textContent?.trim() || "Chọn";
}

function buildDropdown(sel) {
  sel.dataset.dd = "1";
  const wrap = document.createElement("div");
  wrap.className = "dd";
  if (sel.getAttribute("style")) wrap.setAttribute("style", sel.getAttribute("style"));
  sel.removeAttribute("style");
  sel.parentNode.insertBefore(wrap, sel);

  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = `${[...sel.classList].filter((c) => c !== "select").join(" ")} select dd-trigger`.trim();
  btn.setAttribute("aria-haspopup", "listbox");
  btn.setAttribute("aria-expanded", "false");
  btn.setAttribute("aria-label", fieldLabel(sel));
  const label = document.createElement("span");
  label.className = "dd-label";
  btn.append(label);
  // Nút đứng trước <select> để <label> bao ngoài trỏ focus vào nút
  wrap.append(btn, sel);
  sel.classList.add("dd-native");
  sel.tabIndex = -1;
  sel.setAttribute("aria-hidden", "true");

  const sync = () => {
    const opt = sel.selectedOptions[0];
    label.textContent = opt ? opt.textContent : "";
    btn.classList.toggle("is-placeholder", !opt || opt.value === "");
    btn.disabled = sel.disabled;
  };
  sync();
  sel.addEventListener("change", sync);
  // Trang ẩn/hiện hoặc khóa <select> gốc (thuộc tính hidden/disabled) -> dropdown làm theo
  const mirror = () => {
    wrap.hidden = sel.hidden;
    btn.disabled = sel.disabled;
  };
  mirror();
  new MutationObserver(mirror).observe(sel, { attributes: true, attributeFilter: ["hidden", "disabled"] });
  btn.addEventListener("click", () => {
    if (Date.now() - Number(btn.dataset.kbClosed || 0) < 400) return;
    if (openDropdown?.sel === sel) closeDropdown();
    else openDropdownFor(sel, btn, wrap, sync);
  });
  btn.addEventListener("keydown", (e) => {
    if (openDropdown?.sel === sel) return; // đang mở: phím do trình xử lý của danh sách lo
    if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) {
      e.preventDefault();
      openDropdownFor(sel, btn, wrap, sync);
    }
  });
}

function closeDropdown(focusTrigger = false) {
  if (!openDropdown) return;
  const { pop, btn, wrap, cleanup } = openDropdown;
  openDropdown = null;
  cleanup();
  pop.remove();
  wrap.classList.remove("open");
  btn.setAttribute("aria-expanded", "false");
  if (focusTrigger) btn.focus();
}

function openDropdownFor(sel, btn, wrap, sync) {
  closeDropdown();
  if (sel.disabled) return;
  const pop = document.createElement("div");
  pop.className = "dd-pop";
  pop.setAttribute("role", "listbox");
  pop.id = `dd${++modalSeq}`;
  btn.setAttribute("aria-controls", pop.id);
  const opts = [];
  for (const child of sel.children) {
    const items = child.tagName === "OPTGROUP" ? [...child.children] : [child];
    if (child.tagName === "OPTGROUP") {
      const g = document.createElement("div");
      g.className = "dd-group";
      g.textContent = child.label;
      pop.append(g);
    }
    for (const o of items) {
      const el = document.createElement("div");
      el.className = "dd-opt";
      el.setAttribute("role", "option");
      el.id = `${pop.id}-${opts.length}`;
      el.setAttribute("aria-selected", String(o.selected));
      if (o.disabled) el.setAttribute("aria-disabled", "true");
      const text = document.createElement("span");
      text.textContent = o.textContent;
      text.style.overflow = "hidden";
      text.style.textOverflow = "ellipsis";
      const check = document.createElement("span");
      check.className = "dd-check";
      check.textContent = "✓";
      el.append(text, check);
      el.dataset.index = String(opts.length);
      pop.append(el);
      opts.push({ o, el });
    }
  }
  document.body.append(pop);
  wrap.classList.add("open");
  btn.setAttribute("aria-expanded", "true");

  // Định vị: ngay dưới nút, lật lên trên nếu thiếu chỗ, không tràn ngang màn hình
  const place = () => {
    const r = btn.getBoundingClientRect();
    const vw = document.documentElement.clientWidth;
    const vh = window.innerHeight;
    // Rộng tối thiểu bằng ô, nới theo nội dung (tối đa 360px) để không cắt chữ, không tràn màn hình
    pop.style.minWidth = `${Math.min(Math.max(r.width, 160), vw - 16)}px`;
    pop.style.maxWidth = `${Math.min(360, vw - 16)}px`;
    const width = pop.offsetWidth;
    pop.style.left = `${Math.min(Math.max(8, r.left), vw - width - 8)}px`;
    const h = pop.offsetHeight;
    const below = vh - r.bottom - 8;
    const up = below < Math.min(h, 200) && r.top > below;
    pop.classList.toggle("up", up);
    pop.style.top = up ? `${Math.max(8, r.top - h - 6)}px` : `${r.bottom + 6}px`;
  };
  place();

  let active = Math.max(0, opts.findIndex((x) => x.o.selected));
  const setActive = (i) => {
    const enabled = opts.map((x, k) => (x.o.disabled ? -1 : k)).filter((k) => k >= 0);
    if (!enabled.length) return;
    if (!enabled.includes(i)) i = enabled[0];
    opts[active]?.el.classList.remove("active");
    active = i;
    opts[active].el.classList.add("active");
    opts[active].el.scrollIntoView({ block: "nearest" });
    btn.setAttribute("aria-activedescendant", opts[active].el.id);
  };
  setActive(active);

  const choose = (i) => {
    const { o } = opts[i];
    if (o.disabled) return;
    if (sel.value !== o.value) {
      sel.value = o.value;
      sel.dispatchEvent(new Event("input", { bubbles: true }));
      sel.dispatchEvent(new Event("change", { bubbles: true }));
    }
    sync();
    closeDropdown(true);
  };

  let typed = "";
  let typedTimer;
  const onKey = (e) => {
    const move = (step) => {
      let i = active;
      for (let n = 0; n < opts.length; n++) {
        i = (i + step + opts.length) % opts.length;
        if (!opts[i].o.disabled) return setActive(i);
      }
    };
    const handled = () => {
      e.preventDefault();
      e.stopImmediatePropagation(); // phím không lan xuống nút/modal/drawer phía sau
    };
    if (e.key === "Escape") (handled(), closeDropdown(true));
    else if (e.key === "ArrowDown") (handled(), move(1));
    else if (e.key === "ArrowUp") (handled(), move(-1));
    else if (e.key === "Home") (handled(), setActive(0));
    else if (e.key === "End") (handled(), setActive(opts.length - 1));
    else if (e.key === "Enter" || e.key === " ") {
      handled();
      btn.dataset.kbClosed = String(Date.now()); // chặn "click" ảo do keyup Space/Enter trên nút
      choose(active);
    } else if (e.key === "Tab") closeDropdown();
    else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) {
      typed += e.key.toLowerCase();
      clearTimeout(typedTimer);
      typedTimer = setTimeout(() => (typed = ""), 600);
      const i = opts.findIndex((x) => !x.o.disabled && x.o.textContent.trim().toLowerCase().startsWith(typed));
      if (i >= 0) setActive(i);
    }
  };
  const onPointer = (e) => {
    if (!pop.contains(e.target) && !btn.contains(e.target)) closeDropdown();
  };
  const onScroll = (e) => {
    if (!pop.contains(e.target)) closeDropdown();
  };
  pop.addEventListener("pointermove", (e) => {
    const el = e.target.closest(".dd-opt");
    if (el && Number(el.dataset.index) !== active) setActive(Number(el.dataset.index));
  });
  pop.addEventListener("click", (e) => {
    const el = e.target.closest(".dd-opt");
    if (el) choose(Number(el.dataset.index));
  });
  window.addEventListener("keydown", onKey, true);
  document.addEventListener("pointerdown", onPointer, true);
  window.addEventListener("scroll", onScroll, true);
  window.addEventListener("resize", closeDropdown);
  openDropdown = {
    sel,
    pop,
    btn,
    wrap,
    cleanup: () => {
      window.removeEventListener("keydown", onKey, true);
      document.removeEventListener("pointerdown", onPointer, true);
      window.removeEventListener("scroll", onScroll, true);
      window.removeEventListener("resize", closeDropdown);
      btn.removeAttribute("aria-activedescendant");
    },
  };
}

// Đổi trang (route) -> đóng dropdown đang mở
window.addEventListener("hashchange", () => closeDropdown());
