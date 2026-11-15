import { api, badge, closeDrawer, confirmDialog, debounce, drawerFooter, dt, formDialog, html, money, mount, num, openDrawer, ORDER_STATUS, pager, run } from "../core.js";

export const title = "Bảo hành";
export const eyebrow = "Warranty / yêu cầu từ khách";

const CLAIM_STATUS = {
  open: { label: "Chờ xử lý", cls: "warning", icon: "⏳" },
  replaced: { label: "Đã đổi hàng", cls: "good", icon: "🔁" },
  refunded: { label: "Đã hoàn tiền", cls: "good", icon: "₫" },
  rejected: { label: "Từ chối", cls: "critical", icon: "✕" },
};

export async function render(view, { refreshCounts }) {
  const st = { status: "open", q: "", page: 1 };

  mount(
    view,
    html`<div class="tile glass span-12" data-tilt="off">
      <div class="toolbar">
        <div class="chips" id="chips">
          ${[["open", "⏳ Chờ xử lý"], ["", "Tất cả"], ["replaced", "🔁 Đã đổi"], ["refunded", "₫ Đã hoàn"], ["rejected", "✕ Từ chối"]].map(
            ([v, l]) => html`<button class="chip ${st.status === v ? "active" : ""}" data-status="${v}">${l}</button>`,
          )}
        </div>
        <input class="input search" id="q" placeholder="Mã đơn, sản phẩm, user id, #yêu cầu…">
      </div>
      <div id="table"></div>
    </div>`,
  );

  async function load() {
    const d = await api("/warranty", { query: { status: st.status, q: st.q, page: st.page } });
    mount(
      view.querySelector("#table"),
      d.items.length
        ? html`<div class="table-wrap"><table class="table">
            <thead><tr><th>#</th><th>Đơn</th><th>Sản phẩm</th><th>Khách</th><th>Lỗi</th><th>Trạng thái</th><th>Gửi lúc</th></tr></thead>
            <tbody>${d.items.map(
              (c) => html`<tr class="clickable" data-id="${c.id}" tabindex="0">
                <td class="mono strong">${c.id}</td><td class="mono">${c.order.code}</td>
                <td>${c.order.product_name} ×${c.order.quantity}</td>
                <td>${c.user.full_name || c.user_id}<div class="muted small mono">${c.user_id}</div></td>
                <td class="small" style="max-width:280px">${c.reason.length > 90 ? c.reason.slice(0, 89) + "…" : c.reason}${c.has_photo ? " 📷" : ""}</td>
                <td>${badge(CLAIM_STATUS, c.status)}</td><td class="muted">${dt(c.created_at)}</td></tr>`,
            )}</tbody></table></div>
            ${pager(d.page, d.pages, (p) => ((st.page = p), load()))}`
        : html`<div class="empty"><span class="big">⛨</span>${st.status === "open" ? "Không có yêu cầu nào chờ xử lý" : "Trống"}</div>`,
    );
  }

  view.querySelector("#chips").addEventListener("click", (e) => {
    const c = e.target.closest("[data-status]");
    if (!c) return;
    st.status = c.dataset.status;
    st.page = 1;
    view.querySelectorAll("#chips .chip").forEach((x) => x.classList.toggle("active", x === c));
    load();
  });
  view.querySelector("#q").addEventListener("input", debounce((e) => ((st.q = e.target.value.trim()), (st.page = 1), load())));
  view.addEventListener("click", (e) => {
    const row = e.target.closest("tr[data-id]");
    if (row) detail(Number(row.dataset.id));
  });
  view.addEventListener("keydown", (e) => {
    const row = e.target.closest("tr[data-id]");
    if (row && e.key === "Enter") detail(Number(row.dataset.id));
  });

  async function done(msg) {
    closeDrawer();
    await load();
    refreshCounts();
    return msg;
  }

  async function detail(id) {
    const c = await api(`/warranty/${id}`);
    const o = c.order;
    const isOpen = c.status === "open";
    const refundable = o.total - c.refunded_total;
    const body = openDrawer(
      `Bảo hành #${c.id}`,
      html`<div>${badge(CLAIM_STATUS, c.status)}</div>
        <section><h3 class="section-title">Khách báo lỗi</h3>
          <div class="delivery" style="font-family:var(--font);font-size:.95rem">${c.reason}</div>
          ${c.has_photo ? html`<a href="/api/admin/warranty/${c.id}/photo" target="_blank" rel="noopener"><img src="/api/admin/warranty/${c.id}/photo" alt="Ảnh khách gửi" style="margin-top:10px;max-width:100%;border-radius:12px;border:2px solid var(--border)"></a>` : ""}
        </section>
        <dl class="kv">
          <dt>Đơn</dt><dd class="mono">${o.code} ${badge(ORDER_STATUS, o.status)}</dd>
          <dt>Sản phẩm</dt><dd>${o.product_name} × ${o.quantity}</dd>
          <dt>Tổng tiền</dt><dd>${money(o.total)}${c.refunded_total ? html` <span class="muted">(đã hoàn ${money(c.refunded_total)})</span>` : ""}</dd>
          <dt>Khách</dt><dd>${c.user.full_name} <span class="mono muted">${c.user_id}${c.user.username ? " @" + c.user.username : ""}</span></dd>
          <dt>Bảo hành</dt><dd>${o.warranty_label}${o.warranty_until ? ` — đến ${dt(o.warranty_until)}` : ""}</dd>
          <dt>Mua lúc</dt><dd>${dt(o.created_at)}</dd>
          <dt>Gửi yêu cầu</dt><dd>${dt(c.created_at)}</dd>
        </dl>
        ${o.items.length ? html`<section><h3 class="section-title">Hàng đã giao (${o.items.length})</h3><div class="delivery">${o.items.join("\n")}</div></section>` : ""}
        ${c.history.length
          ? html`<section><h3 class="section-title">Yêu cầu trước của đơn này</h3><div class="list">${c.history.map(
              (h) => html`<div class="list-row"><span>#${h.id} · ${dt(h.created_at)}</span>${badge(CLAIM_STATUS, h.status)}</div>`,
            )}</div></section>`
          : ""}
        ${isOpen
          ? html`<section>
              <h3 class="section-title">Cách xử lý</h3>
              <div class="chips" id="mode" role="radiogroup" aria-label="Cách xử lý">
                <button type="button" class="chip active" data-mode="replace" role="radio" aria-checked="true">Đổi hàng</button>
                <button type="button" class="chip" data-mode="refund" role="radio" aria-checked="false">Hoàn tiền</button>
              </div>
              <div data-pane="replace" style="margin-top:14px">
                <div class="form-grid">
                  <label class="field"><span>Lấy từ kho (còn ${num(c.stock_available)})</span><input class="input" type="number" min="0" max="${c.stock_available}" id="qty" value="${Math.min(1, c.stock_available)}"></label>
                  <label class="field"><span>Ghi chú cho khách</span><input class="input" id="rnote" maxlength="500" placeholder="vd: đổi 1 acc bị checkpoint"></label>
                </div>
                <label class="field" style="margin-top:12px"><span>Hoặc nhập nội dung thay thế (mỗi dòng 1 item)</span><textarea class="textarea" id="rcontent" style="min-height:90px"></textarea></label>
              </div>
              <div data-pane="refund" style="margin-top:14px" hidden>
                <div class="form-grid">
                  <label class="field"><span>Số tiền hoàn vào ví (tối đa ${money(refundable)})</span><input class="input" type="number" min="1" max="${refundable}" step="1000" id="amount" value="${refundable}"></label>
                  <label class="field"><span>Ghi chú</span><input class="input" id="fnote" maxlength="500"></label>
                </div>
              </div>
            </section>`
          : html`<section><h3 class="section-title">Kết quả xử lý · ${dt(c.resolved_at)}</h3>
              ${c.refund_amount ? html`<p>Đã hoàn <b>${money(c.refund_amount)}</b></p>` : ""}
              ${c.resolution ? html`<div class="delivery">${c.resolution}</div>` : ""}</section>`}`,
      { footer: drawerFooter(isOpen ? { remove: { id: "reject", label: "Từ chối" }, primary: "Đổi hàng", primaryId: "resolve" } : {}) },
    );
    if (!isOpen) return;

    let mode = "replace";
    const resolveBtn = body.querySelector("#resolve");
    body.querySelector("#mode").addEventListener("click", (e) => {
      const chip = e.target.closest("[data-mode]");
      if (!chip) return;
      mode = chip.dataset.mode;
      body.querySelectorAll("#mode [data-mode]").forEach((x) => {
        x.classList.toggle("active", x === chip);
        x.setAttribute("aria-checked", String(x === chip));
      });
      body.querySelectorAll("[data-pane]").forEach((pane) => (pane.hidden = pane.dataset.pane !== mode));
      resolveBtn.textContent = mode === "replace" ? "Đổi hàng" : "Hoàn tiền";
    });
    resolveBtn.onclick = () => (mode === "replace" ? replace() : refund());

    const replace = async () => {
      const quantity = Number(body.querySelector("#qty").value) || 0;
      const content = body.querySelector("#rcontent").value;
      const ok = await confirmDialog({
        title: "Đổi hàng",
        message: html`Gửi cho khách ${quantity ? html`<b>${quantity}</b> item mới từ kho` : ""}${quantity && content.trim() ? " + " : ""}${content.trim() ? "nội dung nhập tay" : ""}?`,
        confirmText: "Đổi hàng",
        icon: "⇄",
      });
      if (!ok) return;
      await run(api(`/warranty/${id}/replace`, { method: "POST", body: { quantity, content, note: body.querySelector("#rnote").value } }), "Đã đổi hàng & báo khách");
      done();
    };
    const refund = async () => {
      const amount = Number(body.querySelector("#amount").value);
      if (!amount) return body.querySelector("#amount").focus();
      const ok = await confirmDialog({
        title: "Hoàn tiền bảo hành",
        message: html`Hoàn <b>${money(amount)}</b> vào ví của <b>${c.user.full_name || c.user_id}</b>?`,
        confirmText: "Hoàn tiền",
        danger: true,
        icon: "₫",
      });
      if (!ok) return;
      await run(api(`/warranty/${id}/refund`, { method: "POST", body: { amount, note: body.querySelector("#fnote").value } }), "Đã hoàn tiền & báo khách");
      done();
    };
    body.querySelector("#reject").onclick = async () => {
      const values = await formDialog({
        title: "Từ chối bảo hành",
        message: html`Từ chối yêu cầu <b>#${c.id}</b> của ${c.user.full_name || c.user_id}.`,
        fields: [{ name: "note", label: "Lý do (gửi cho khách)", type: "textarea", required: true, maxlength: 500, placeholder: "vd: Acc lỗi do đổi mật khẩu sau khi nhận" }],
        confirmText: "Từ chối",
        danger: true,
      });
      if (!values) return;
      await run(api(`/warranty/${id}/reject`, { method: "POST", body: { note: values.note.trim() } }), "Đã từ chối & báo khách");
      done();
    };
  }

  await load();
}
