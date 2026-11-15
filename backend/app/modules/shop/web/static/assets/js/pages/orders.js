import { api, badge, closeDrawer, confirmDialog, debounce, drawerFooter, dt, formDialog, html, money, mount, openDrawer, ORDER_STATUS, pager, run } from "../core.js";

export const title = "Đơn hàng";
export const eyebrow = "Orders / xử lý & tra cứu";

export async function render(view, { refreshCounts }) {
  const st = { status: new URLSearchParams(location.hash.split("?")[1] || "").get("status") || "", q: "", page: 1 };

  mount(
    view,
    html`<div class="tile glass span-12" data-tilt="off">
      <div class="toolbar">
        <div class="chips" id="statusChips">
          ${[["", "Tất cả"], ["awaiting_payment", "₫ Chờ CK"], ["pending", "◷ Chờ giao"], ["completed", "✓ Hoàn thành"], ["cancelled", "✕ Đã hủy"], ["expired", "⌛ Hết hạn"]].map(
            ([v, l]) => html`<button class="chip ${st.status === v ? "active" : ""}" data-status="${v}">${l}</button>`,
          )}
        </div>
        <input class="input search" id="q" placeholder="Mã đơn, sản phẩm, user id…">
      </div>
      <div id="table"></div>
    </div>`,
  );

  const load = async () => {
    const data = await api("/orders", { query: { status: st.status, q: st.q, page: st.page } });
    const el = view.querySelector("#table");
    mount(
      el,
      data.items.length
        ? html`<div class="table-wrap"><table class="table">
            <thead><tr><th>Mã</th><th>Sản phẩm</th><th>User</th><th class="r">SL</th><th class="r">Tổng</th><th>Trạng thái</th><th>Thời gian</th></tr></thead>
            <tbody>${data.items.map(
              (o) => html`<tr class="clickable" data-id="${o.id}" tabindex="0">
                <td class="mono strong">${o.code}</td><td>${o.product_name}</td><td class="mono">${o.user_id}</td>
                <td class="r num">${o.quantity}</td><td class="r num strong">${money(o.total)}</td>
                <td>${badge(ORDER_STATUS, o.status)}</td><td class="muted">${dt(o.created_at)}</td></tr>`,
            )}</tbody></table></div>
            ${pager(data.page, data.pages, (p) => ((st.page = p), load()))}`
        : html`<div class="empty"><span class="big">∅</span>Không có đơn nào</div>`,
    );
  };

  view.querySelector("#statusChips").addEventListener("click", (e) => {
    const c = e.target.closest("[data-status]");
    if (!c) return;
    st.status = c.dataset.status;
    st.page = 1;
    view.querySelectorAll("#statusChips .chip").forEach((x) => x.classList.toggle("active", x === c));
    load();
  });
  view.querySelector("#q").addEventListener(
    "input",
    debounce((e) => {
      st.q = e.target.value.trim();
      st.page = 1;
      load();
    }),
  );
  view.addEventListener("click", (e) => {
    const row = e.target.closest("tr[data-id]");
    if (row) detail(Number(row.dataset.id));
  });
  view.addEventListener("keydown", (e) => {
    const row = e.target.closest("tr[data-id]");
    if (row && e.key === "Enter") detail(Number(row.dataset.id));
  });

  async function detail(id) {
    const o = await api(`/orders/${id}`);
    const body = openDrawer(
      `Đơn ${o.code}`,
      html`<div>${badge(ORDER_STATUS, o.status)}</div>
        <dl class="kv">
          <dt>Sản phẩm</dt><dd>${o.product_name}</dd>
          <dt>Số lượng</dt><dd>${o.quantity}</dd>
          <dt>Đơn giá</dt><dd>${money(o.unit_price)}</dd>
          <dt>Giảm giá</dt><dd>${money(o.discount)} ${o.coupon_code ? html`<code>${o.coupon_code}</code>` : ""}</dd>
          <dt>Tổng</dt><dd><b>${money(o.total)}</b></dd>
          <dt>User</dt><dd><a href="#/users" class="mono">${o.user_id}</a></dd>
          <dt>Tạo lúc</dt><dd>${dt(o.created_at)}</dd>
          <dt>Hoàn thành</dt><dd>${dt(o.completed_at)}</dd>
          <dt>Bảo hành</dt><dd>${o.warranty_label}${o.warranty_until ? html` — đến ${dt(o.warranty_until)} ${o.warranty_active ? html`<span class="badge good">✓ Còn hạn</span>` : html`<span class="badge neutral">Hết hạn</span>`}` : ""}</dd>
          ${o.status === "awaiting_payment" ? html`<dt>Giữ hàng đến</dt><dd>${dt(o.expires_at)}</dd>` : ""}
          ${o.status === "cancelled" && o.note ? html`<dt>Lý do hủy</dt><dd>${o.note}</dd>` : ""}
        </dl>
        ${o.items.length ? html`<section><h3 class="section-title">Hàng đã giao (${o.items.length})</h3><div class="delivery">${o.items.join("\n")}</div></section>` : ""}
        ${o.status === "pending"
          ? html`<section><h3 class="section-title">Giao hàng</h3>
              <textarea class="textarea" id="content" placeholder="Nội dung giao cho khách (tài khoản, link, ghi chú…)"></textarea>
              <p class="muted small" style="margin:8px 0 0">Bấm <b>Giao hàng</b> để gửi nội dung này cho khách qua bot.</p></section>`
          : ""}`,
      {
        footer: drawerFooter({
          remove: o.status !== "cancelled" && o.status !== "expired" ? { id: "cancel", label: "Hủy đơn" } : null,
          primary: o.status === "pending" ? "Giao hàng" : null,
          primaryId: "deliver",
        }),
      },
    );
    body.querySelector("#deliver")?.addEventListener("click", async () => {
      const content = body.querySelector("#content").value.trim();
      if (!content) return body.querySelector("#content").focus();
      await run(api(`/orders/${id}/deliver`, { method: "POST", body: { content } }), "Đã giao đơn & báo khách");
      closeDrawer();
      load();
      refreshCounts();
    });
    body.querySelector("#cancel")?.addEventListener("click", async () => {
      const unpaid = o.status === "awaiting_payment";
      const values = await formDialog({
        title: `Hủy đơn ${o.code}`,
        message: unpaid
          ? html`Đơn chưa thanh toán. Hàng đang giữ sẽ được <b>trả về kho</b>, khách nhận thông báo hủy.`
          : html`Hoàn <b>${money(o.total)}</b> vào ví khách.${o.status === "completed" ? html`<br>Hàng đã giao <b>không</b> được trả về kho.` : ""}`,
        fields: [{ name: "reason", label: "Lý do (gửi cho khách)", type: "textarea", placeholder: "vd: Hết hàng, sẽ hoàn tiền", maxlength: 256 }],
        confirmText: "Hủy đơn",
        cancelText: "Đóng",
        danger: true,
      });
      if (!values) return;
      await run(api(`/orders/${id}/cancel`, { method: "POST", body: { reason: values.reason } }), unpaid ? "Đã hủy, hàng về kho" : "Đã hủy & hoàn tiền");
      closeDrawer();
      load();
      refreshCounts();
    });
  }

  await load();
}
