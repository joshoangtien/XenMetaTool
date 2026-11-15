import { ago, api, badge, confirmDialog, debounce, dt, formDialog, html, money, mount, num, openDrawer, ORDER_STATUS, pager, run, TX_TYPES } from "../core.js";

export const title = "Người dùng";
export const eyebrow = "Users / số dư · khóa · lịch sử";

export async function render(view) {
  const st = { q: "", page: 1, sort: "", banned: "" };
  mount(
    view,
    html`<div class="tile glass span-12" data-tilt="off">
      <div class="toolbar">
        <div class="chips" id="sortChips">
          <button class="chip active" data-sort="">Mới nhất</button>
          <button class="chip" data-sort="balance">Số dư cao</button>
          <button class="chip" data-banned="1">⛔ Bị khóa</button>
        </div>
        <input class="input search" id="q" placeholder="ID, @username, tên…">
      </div>
      <div id="table"></div>
    </div>`,
  );

  const load = async () => {
    const data = await api("/users", { query: { q: st.q, page: st.page, sort: st.sort, banned: st.banned } });
    mount(
      view.querySelector("#table"),
      data.items.length
        ? html`<div class="table-wrap"><table class="table">
            <thead><tr><th>ID</th><th>Tên</th><th>Username</th><th class="r">Số dư</th><th>Trạng thái</th><th>Hoạt động</th></tr></thead>
            <tbody>${data.items.map(
              (u) => html`<tr class="clickable" data-id="${u.id}" tabindex="0">
                <td class="mono">${u.id}</td><td class="strong">${u.full_name}</td><td class="muted">${u.username ? "@" + u.username : "—"}</td>
                <td class="r num strong">${money(u.balance)}</td>
                <td>${u.is_banned ? html`<span class="badge critical">⛔ Khóa</span>` : html`<span class="badge good">✓ Hoạt động</span>`}</td>
                <td class="muted">${ago(u.last_seen_at)}</td></tr>`,
            )}</tbody></table></div>
            ${pager(data.page, data.pages, (p) => ((st.page = p), load()))}`
        : html`<div class="empty"><span class="big">∅</span>Không tìm thấy user</div>`,
    );
  };

  view.querySelector("#sortChips").addEventListener("click", (e) => {
    const c = e.target.closest(".chip");
    if (!c) return;
    st.sort = c.dataset.sort ?? "";
    st.banned = c.dataset.banned ?? "";
    st.page = 1;
    view.querySelectorAll("#sortChips .chip").forEach((x) => x.classList.toggle("active", x === c));
    load();
  });
  view.querySelector("#q").addEventListener("input", debounce((e) => ((st.q = e.target.value.trim()), (st.page = 1), load())));
  view.addEventListener("click", (e) => {
    const row = e.target.closest("tr[data-id]");
    if (row) detail(Number(row.dataset.id));
  });

  async function detail(id) {
    const u = await api(`/users/${id}`);
    const body = openDrawer(
      u.full_name || String(u.id),
      html`<div class="bento" style="gap:12px">
          <div class="tile brut span-6" style="min-height:auto" data-tilt="off"><p class="tile-title">Số dư</p><div class="stat-value" id="bal">${money(u.balance)}</div></div>
          <div class="tile glass span-6" style="min-height:auto" data-tilt="off"><p class="tile-title">Đã chi</p><div class="stat-value">${money(u.total_spent)}</div><div class="stat-sub">${num(u.referrals)} người được giới thiệu</div></div>
        </div>
        <dl class="kv">
          <dt>ID</dt><dd class="mono">${u.id}</dd>
          <dt>Username</dt><dd>${u.username ? "@" + u.username : "—"}</dd>
          <dt>Tham gia</dt><dd>${dt(u.created_at)}</dd>
          <dt>Người giới thiệu</dt><dd class="mono">${u.referrer_id || "—"}</dd>
        </dl>
        <section><h3 class="section-title">Đơn gần đây</h3>
          <div class="list">${u.orders.length
            ? u.orders.map((o) => html`<div class="list-row"><span><span class="mono">${o.code}</span> · ${o.product_name} ×${o.quantity}</span><span>${money(o.total)} ${badge(ORDER_STATUS, o.status)}</span></div>`)
            : html`<div class="empty">Chưa có đơn</div>`}</div></section>
        <section><h3 class="section-title">Sổ cái ví</h3>
          <div class="table-wrap"><table class="table"><thead><tr><th>Lúc</th><th>Loại</th><th class="r">Số tiền</th><th class="r">Số dư sau</th></tr></thead>
          <tbody>${u.transactions.map(
            (t) => html`<tr><td class="muted">${dt(t.created_at)}</td><td>${TX_TYPES[t.type] || t.type}${t.note ? html`<div class="muted small">${t.note}</div>` : ""}</td>
              <td class="r num strong">${t.amount > 0 ? "+" : ""}${money(t.amount)}</td><td class="r num">${money(t.balance_after)}</td></tr>`,
          )}</tbody></table></div></section>`,
      {
        footer: html`<button type="button" class="btn ${u.is_banned ? "" : "danger"} foot-start" id="ban">${u.is_banned ? "Mở khóa" : "Khóa"}</button>
          <button type="button" class="btn ghost" data-close>Đóng</button>
          <button type="button" class="btn primary" id="adjust">Điều chỉnh số dư</button>`,
      },
    );
    body.querySelector("#adjust").onclick = async () => {
      const values = await formDialog({
        title: "Điều chỉnh số dư",
        message: html`<b>${u.full_name || u.id}</b> (${u.id}) — số dư hiện tại <b>${money(u.balance)}</b>. User nhận thông báo qua bot.`,
        fields: [
          { name: "mode", label: "Thao tác", type: "select", value: "add", options: [["add", "Cộng tiền"], ["sub", "Trừ tiền"]] },
          { name: "amount", label: "Số tiền (đ)", type: "number", required: true, min: 1, step: 1000, placeholder: "50000" },
          { name: "note", label: "Ghi chú", maxlength: 200, placeholder: "Lý do" },
        ],
        confirmText: "Lưu",
        icon: "₫",
      });
      if (!values?.amount) return;
      const amount = values.mode === "sub" ? -values.amount : values.amount;
      const res = await run(
        api(`/users/${id}/balance`, { method: "POST", body: { amount, note: values.note } }),
        "Đã cập nhật số dư",
      );
      body.querySelector("#bal").textContent = money(res.balance);
      body.querySelector("#bal").classList.add("flash");
      load();
    };
    body.querySelector("#ban").onclick = async () => {
      const ok = await confirmDialog({
        title: u.is_banned ? "Mở khóa tài khoản" : "Khóa tài khoản",
        message: u.is_banned
          ? html`Cho phép <b>${u.full_name || u.id}</b> dùng bot trở lại?`
          : html`<b>${u.full_name || u.id}</b> sẽ không dùng được bot (không mua, không nạp) cho tới khi mở khóa.`,
        confirmText: u.is_banned ? "Mở khóa" : "Khóa",
        danger: !u.is_banned,
      });
      if (!ok) return;
      await run(api(`/users/${id}/ban`, { method: "POST", body: { banned: !u.is_banned } }), u.is_banned ? "Đã mở khóa" : "Đã khóa");
      load();
      detail(id);
    };
  }

  await load();
}
