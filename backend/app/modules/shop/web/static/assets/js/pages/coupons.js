import { api, confirmDialog, dt, formData, fromLocalInput, html, mount, raw, run } from "../core.js";

export const title = "Mã giảm giá";
export const eyebrow = "Coupons";

export async function render(view) {
  async function load() {
    const coupons = await api("/coupons");
    mount(
      view,
      html`<div class="bento">
        <article class="tile glass span-4" data-tilt="off">
          <p class="tile-title">Tạo mã mới</p>
          <form id="new" class="form-grid" style="grid-template-columns:1fr 1fr">
            <label class="field" style="grid-column:1/-1"><span>Mã</span><input class="input" name="code" required maxlength="32" placeholder="SALE10" style="text-transform:uppercase"></label>
            <label class="field"><span>Giảm %</span><input class="input" type="number" name="percent" min="1" max="100" required value="10"></label>
            <label class="field"><span>Số lượt (0 = ∞)</span><input class="input" type="number" name="max_uses" min="0" value="0"></label>
            <label class="field" style="grid-column:1/-1"><span>Hết hạn (bỏ trống = không)</span><input class="input" type="datetime-local" name="expires_at"></label>
          </form>
          <div class="form-actions"><button class="btn primary" id="create">Thêm</button></div>
        </article>
        <article class="tile glass span-8" data-tilt="off">
          <p class="tile-title">Danh sách mã</p>
          <div class="table-wrap"><table class="table">
            <thead><tr><th>Mã</th><th class="r">Giảm</th><th class="r">Đã dùng</th><th>Hết hạn</th><th>Bật</th><th></th></tr></thead>
            <tbody>${coupons.map(
              (c) => html`<tr data-id="${c.id}"><td class="mono strong">${c.code}${c.owner_user_id ? html`<div class="muted small">🎁 riêng user ${c.owner_user_id}</div>` : ""}</td><td class="r num">${c.percent}%</td>
                <td class="r num">${c.used_count}/${c.max_uses ?? "∞"}</td><td class="muted">${c.expires_at ? dt(c.expires_at) : "—"}</td>
                <td><label class="switch"><input type="checkbox" data-toggle ${c.is_active ? raw("checked") : ""}><span class="track"></span></label></td>
                <td class="r"><button class="btn sm danger ghost" data-del>Xóa</button></td></tr>`,
            )}</tbody></table></div>
          ${coupons.length ? "" : html`<div class="empty">Chưa có mã nào</div>`}
        </article>
      </div>`,
    );
  }

  view.addEventListener("click", async (e) => {
    if (e.target.closest("#create")) {
      const f = view.querySelector("#new");
      if (!f.reportValidity()) return;
      const data = formData(f);
      data.expires_at = data.expires_at ? fromLocalInput(data.expires_at) : null;
      await run(api("/coupons", { method: "POST", body: data }), "Đã tạo mã");
      return load();
    }
    const del = e.target.closest("[data-del]");
    if (del) {
      const code = del.closest("tr").querySelector(".mono")?.textContent || "";
      const ok = await confirmDialog({ title: "Xóa mã giảm giá", message: html`Xóa mã <b>${code}</b>? Đơn cũ vẫn giữ lịch sử.`, confirmText: "Xóa", danger: true });
      if (!ok) return;
      await run(api(`/coupons/${del.closest("tr").dataset.id}`, { method: "DELETE" }), "Đã xóa");
      return load();
    }
  });
  view.addEventListener("change", async (e) => {
    const t = e.target.closest("[data-toggle]");
    if (!t) return;
    await run(api(`/coupons/${t.closest("tr").dataset.id}`, { method: "PATCH", body: { is_active: t.checked } }), t.checked ? "Đã bật" : "Đã tắt");
  });

  await load();
}
