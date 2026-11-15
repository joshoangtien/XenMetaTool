import { api, closeDrawer, confirmDialog, drawerFooter, dt, formData, fromLocalInput, html, mount, openDrawer, raw, run, toast, toLocalInput } from "../core.js";

export const title = "Sự kiện";
export const eyebrow = "Events / flash sale · khuyến mãi nạp";

const STATE = {
  live: { label: "Đang chạy", cls: "good live", icon: "" },
  scheduled: { label: "Sắp diễn ra", cls: "warning", icon: "◷" },
  ended: { label: "Đã kết thúc", cls: "neutral", icon: "■" },
  off: { label: "Tắt", cls: "neutral", icon: "◌" },
};

export async function render(view, { actions }) {
  mount(actions, html`<button class="btn primary" id="new">Thêm sự kiện</button>`);
  let categories = await api("/categories");
  actions.querySelector("#new").onclick = () => form();

  async function load() {
    const events = await api("/events");
    const catName = (id) => categories.find((c) => c.id === id)?.name || "?";
    mount(
      view,
      events.length
        ? html`<div class="bento">${events.map((e) => {
            const s = STATE[e.state];
            const isSale = e.type === "sale";
            return html`<article class="tile glass ${e.state === "live" ? "accent" : ""} span-4" data-id="${e.id}" data-tilt="off">
              <div class="tile-head">
                <p class="tile-title">${isSale ? "🔥 Flash sale" : "🎉 Khuyến mãi nạp"}</p>
                <span class="badge ${s.cls}">${s.icon ? html`<span aria-hidden="true">${s.icon}</span>` : ""}${s.label}</span>
              </div>
              <div class="hero-value" style="font-size:clamp(3rem,6vw,5rem)">${isSale ? "−" : "+"}${e.percent}%</div>
              <h3 style="margin:10px 0 4px;font-size:1.2rem">${e.name}</h3>
              <p class="muted small" style="margin:0">${isSale ? (e.category_id ? `Danh mục: ${catName(e.category_id)}` : "Toàn shop") : "Áp dụng mọi lần nạp"}</p>
              <p class="mono small" style="margin:10px 0 0">${dt(e.starts_at)} → ${dt(e.ends_at)}</p>
              <div class="card-foot">
                <label class="switch small"><input type="checkbox" data-toggle ${e.is_active ? raw("checked") : ""}><span class="track"></span>Bật</label>
                <button class="btn sm" data-act="edit">Chỉnh sửa</button>
              </div>
            </article>`;
          })}</div>`
        : html`<div class="tile glass span-12"><div class="empty"><span class="big">✦</span>Chưa có sự kiện. Tạo flash sale hoặc khuyến mãi nạp để kích cầu.</div></div>`,
    );
    view.__events = events;
  }

  view.addEventListener("click", async (ev) => {
    const btn = ev.target.closest("[data-act]");
    if (!btn) return;
    const id = Number(btn.closest("[data-id]").dataset.id);
    const e = view.__events.find((x) => x.id === id);
    const act = btn.dataset.act;
    if (act === "edit") return form(e);
  });
  view.addEventListener("change", async (ev) => {
    const sw = ev.target.closest("[data-toggle]");
    if (!sw) return;
    const id = Number(sw.closest("[data-id]").dataset.id);
    await run(api(`/events/${id}`, { method: "PATCH", body: { is_active: sw.checked } }), sw.checked ? "Đã bật sự kiện" : "Đã tắt sự kiện");
    load();
  });

  function form(e) {
    const now = new Date();
    const later = new Date(now.getTime() + 24 * 3600 * 1000);
    const body = openDrawer(
      e ? "Sửa sự kiện" : "Sự kiện mới",
      html`<form id="evForm" class="form-grid">
          <label class="field" style="grid-column:1/-1"><span>Tên sự kiện</span><input class="input" name="name" required maxlength="128" value="${e?.name || ""}" placeholder="Sale cuối tuần"></label>
          <label class="field"><span>Loại</span><select class="select" name="type" id="type">
            <option value="sale" ${e?.type !== "topup_bonus" ? raw("selected") : ""}>Flash sale (giảm giá)</option>
            <option value="topup_bonus" ${e?.type === "topup_bonus" ? raw("selected") : ""}>Khuyến mãi nạp (+%)</option>
          </select></label>
          <label class="field"><span>Phần trăm</span><input class="input" type="number" name="percent" min="1" max="200" required value="${e?.percent ?? 10}"></label>
          <label class="field" id="catField" style="grid-column:1/-1"><span>Áp dụng cho</span><select class="select" name="category_id">
            <option value="">Toàn shop</option>
            ${categories.map((c) => html`<option value="${c.id}" ${e?.category_id === c.id ? raw("selected") : ""}>${c.name}</option>`)}
          </select></label>
          <label class="field"><span>Bắt đầu</span><input class="input" type="datetime-local" name="starts_at" required value="${toLocalInput(e?.starts_at || now.toISOString())}"></label>
          <label class="field"><span>Kết thúc</span><input class="input" type="datetime-local" name="ends_at" required value="${toLocalInput(e?.ends_at || later.toISOString())}"></label>
        </form>
        <div class="chips" id="quick" style="margin-top:4px">
          <span class="muted small" style="align-self:center">Nhanh:</span>
          ${[["2h", 2], ["24h", 24], ["3 ngày", 72], ["7 ngày", 168]].map(([l, h]) => html`<button class="chip" data-h="${h}" type="button">${l}</button>`)}
        </div>
        <p class="muted small">Flash sale tối đa 90%, cộng dồn với mã giảm giá (mã tính trên giá đã sale). Nhiều sale chồng nhau thì lấy % cao nhất.</p>
        ${e
          ? html`<div class="setting-rows"><div class="setting-row"><span><b>Thông báo cho khách</b><small>Gửi tin về sự kiện này tới toàn bộ user đang hoạt động</small></span>
              <button class="btn sm" id="announce" type="button">Gửi</button></div></div>`
          : ""}`,
      { footer: drawerFooter({ remove: e ? {} : null, primary: e ? "Lưu" : "Thêm" }) },
    );
    body.querySelector("#announce")?.addEventListener("click", async () => {
      const ok = await confirmDialog({
        title: "Thông báo sự kiện",
        message: html`Gửi thông báo <b>${e.name}</b> tới toàn bộ user đang hoạt động?`,
        confirmText: "Gửi",
        icon: "✦",
      });
      if (!ok) return;
      const r = await run(api(`/events/${e.id}/announce`, { method: "POST" }));
      toast(`Đang gửi thông báo sự kiện cho ${r.queued} user`, "info");
    });
    body.querySelector("#del")?.addEventListener("click", async () => {
      const ok = await confirmDialog({ title: "Xóa sự kiện", message: html`Xóa sự kiện <b>${e.name}</b>? Giá sẽ trở lại bình thường ngay.`, confirmText: "Xóa", danger: true });
      if (!ok) return;
      await run(api(`/events/${e.id}`, { method: "DELETE" }), "Đã xóa sự kiện");
      closeDrawer();
      load();
    });
    const typeSel = body.querySelector("#type");
    const syncType = () => (body.querySelector("#catField").hidden = typeSel.value !== "sale");
    typeSel.addEventListener("change", syncType);
    syncType();
    body.querySelector("#quick").addEventListener("click", (ev) => {
      const c = ev.target.closest("[data-h]");
      if (!c) return;
      const start = new Date();
      body.querySelector("[name=starts_at]").value = toLocalInput(start.toISOString());
      body.querySelector("[name=ends_at]").value = toLocalInput(new Date(start.getTime() + Number(c.dataset.h) * 3600e3).toISOString());
    });
    body.querySelector("#save").onclick = async () => {
      const f = body.querySelector("#evForm");
      if (!f.reportValidity()) return;
      const data = formData(f);
      data.starts_at = fromLocalInput(data.starts_at);
      data.ends_at = fromLocalInput(data.ends_at);
      data.category_id = data.type === "sale" && data.category_id ? Number(data.category_id) : null;
      await run(e ? api(`/events/${e.id}`, { method: "PATCH", body: data }) : api("/events", { method: "POST", body: data }), "Đã lưu sự kiện");
      closeDrawer();
      categories = await api("/categories");
      load();
    };
  }

  await load();
}
