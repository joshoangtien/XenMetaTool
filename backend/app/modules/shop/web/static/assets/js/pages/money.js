import { columnChart, segmentedBar } from "../charts.js";
import { api, badge, compactMoney, day, dt, enhance, formDialog, html, money, mount, num, pager, PAYMENT_STATUS, raw, run, toast, TX_TYPES } from "../core.js";

export const title = "Tiền";
export const eyebrow = "Money / nạp · sổ cái · đối soát";

export async function render(view, { refreshCounts }) {
  const o = await api("/money/overview");
  const inflow = Object.entries(o.by_type_30d)
    .filter(([, v]) => v > 0)
    .map(([k, v]) => ({ label: TX_TYPES[k] || k, value: v }))
    .sort((a, b) => b.value - a.value);
  const outflow = Object.entries(o.by_type_30d)
    .filter(([, v]) => v < 0)
    .map(([k, v]) => ({ label: TX_TYPES[k] || k, value: -v }))
    .sort((a, b) => b.value - a.value);

  mount(
    view,
    html`<div class="bento">
      <article class="tile brut span-4"><p class="tile-title">Số dư user đang giữ</p>
        <div class="hero-value" style="font-size:clamp(2.6rem,5vw,4.4rem)" data-count="${o.balance_held}" data-format="compactMoney">0</div>
        <div class="stat-sub">nghĩa vụ phải phục vụ</div></article>
      <article class="tile glass span-4"><p class="tile-title">Nạp 30 ngày</p>
        <div class="stat-value" data-count="${o.topup_30d}" data-format="money">0</div>
        <div class="stat-sub">Doanh thu 30 ngày: ${money(o.revenue_30d)}</div></article>
      <article class="tile glass span-4 ${o.unmatched_count ? "alert" : ""}"><p class="tile-title">Nạp chưa khớp</p>
        <div class="stat-value" data-count="${o.unmatched_amount}" data-format="money">0</div>
        <div class="stat-sub">${num(o.unmatched_count)} giao dịch cần gán tay</div></article>

      <article class="tile glass span-7" data-tilt="off">
        <div class="tile-head"><p class="tile-title">Tiền nạp theo ngày</p><span data-chart-actions></span></div>
        <div data-chart></div>
      </article>
      <article class="tile glass span-5" data-tilt="off">
        <p class="tile-title">Dòng tiền vào ví (30 ngày)</p>
        ${inflow.length ? segmentedBar(inflow, money) : html`<div class="empty">Chưa có</div>`}
        <p class="tile-title" style="margin-top:22px">Dòng tiền ra khỏi ví</p>
        ${outflow.length ? segmentedBar(outflow, money) : html`<div class="empty">Chưa có</div>`}
      </article>

      <article class="tile glass span-12" data-tilt="off" id="bnb"></article>

      <article class="tile glass span-12" data-tilt="off">
        <div class="toolbar">
          <div class="chips" id="tabs">
            <button class="chip active" data-tab="unmatched">? Chưa khớp</button>
            <button class="chip" data-tab="payments">Tất cả giao dịch nạp</button>
            <button class="chip" data-tab="ledger">Sổ cái ví</button>
          </div>
          <select class="select" id="txType" style="max-width:220px" hidden>
            <option value="">Mọi loại</option>
            ${Object.entries(TX_TYPES).map(([k, v]) => html`<option value="${k}">${v}</option>`)}
          </select>
        </div>
        <div id="tab"></div>
      </article>
    </div>`,
  );

  columnChart(
    view.querySelector("[data-chart]").parentElement,
    o.series.map((s) => ({ label: day(s.day), value: s.topup, tip: day(s.day) })),
    { tipFormat: money, format: compactMoney, valueHead: "Tiền nạp" },
  );

  const st = { tab: "unmatched", page: 1, type: "" };
  const tabEl = view.querySelector("#tab");

  async function load() {
    view.querySelector("#txType").hidden = st.tab !== "ledger";
    if (st.tab === "ledger") {
      const d = await api("/transactions", { query: { page: st.page, type: st.type } });
      return mount(
        tabEl,
        html`<div class="table-wrap"><table class="table"><thead><tr><th>#</th><th>Lúc</th><th>User</th><th>Loại</th><th class="r">Số tiền</th><th class="r">Số dư sau</th><th>Ghi chú</th></tr></thead>
          <tbody>${d.items.map(
            (t) => html`<tr><td class="mono muted">${t.id}</td><td class="muted">${dt(t.created_at)}</td><td class="mono">${t.user_id}</td>
              <td>${TX_TYPES[t.type] || t.type}</td><td class="r num strong">${t.amount > 0 ? "+" : ""}${money(t.amount)}</td>
              <td class="r num">${money(t.balance_after)}</td><td class="muted small">${t.note || t.ref || ""}</td></tr>`,
          )}</tbody></table></div>
          ${d.items.length ? pager(d.page, d.pages, (p) => ((st.page = p), load())) : html`<div class="empty">Trống</div>`}`,
      );
    }
    const d = await api("/payments", { query: { page: st.page, status: st.tab === "unmatched" ? "pending" : "" } });
    mount(
      tabEl,
      d.items.length
        ? html`<div class="table-wrap"><table class="table"><thead><tr><th>#</th><th>Lúc</th><th class="r">Số tiền</th><th>Nội dung CK</th><th>Cổng</th><th>User</th><th>Trạng thái</th></tr></thead>
          <tbody>${d.items.map(
            (p) => html`<tr><td class="mono muted">${p.id}</td><td class="muted">${dt(p.created_at)}</td><td class="r num strong">${money(p.amount)}</td>
              <td class="small">${p.content}</td><td class="mono small">${p.provider}</td>
              <td>${p.status === "pending"
                ? html`<button class="btn sm primary" data-assign="${p.id}" data-amount="${p.amount}">Gán</button>`
                : html`<span class="mono">${p.user_id ?? "—"}</span>`}</td>
              <td>${badge(PAYMENT_STATUS, p.status)}</td></tr>`,
          )}</tbody></table></div>
          ${pager(d.page, d.pages, (p) => ((st.page = p), load()))}`
        : html`<div class="empty"><span class="big">✓</span>${st.tab === "unmatched" ? "Không có giao dịch nào cần xử lý" : "Chưa có giao dịch nạp"}</div>`,
    );
  }

  view.querySelector("#tabs").addEventListener("click", (e) => {
    const c = e.target.closest("[data-tab]");
    if (!c) return;
    st.tab = c.dataset.tab;
    st.page = 1;
    view.querySelectorAll("#tabs .chip").forEach((x) => x.classList.toggle("active", x === c));
    load();
  });
  view.querySelector("#txType").addEventListener("change", (e) => ((st.type = e.target.value), (st.page = 1), load()));
  tabEl.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-assign]");
    if (!btn) return;
    const values = await formDialog({
      title: "Gán giao dịch nạp",
      message: html`Cộng <b>${money(Number(btn.dataset.amount))}</b> (giao dịch #${btn.dataset.assign}) vào ví của user.`,
      fields: [{ name: "user_id", label: "Telegram User ID", type: "number", required: true, min: 1, placeholder: "vd: 123456789", hint: "Xem ID ở trang Người dùng hoặc hỏi khách" }],
      confirmText: "Gán",
      icon: "₫",
    });
    if (!values?.user_id) return;
    await run(api(`/payments/${btn.dataset.assign}/assign`, { method: "POST", body: { user_id: values.user_id } }), "Đã cộng tiền cho user");
    load();
    refreshCounts();
  });

  await load();
  await binanceTile(view.querySelector("#bnb"), refreshCounts);
}

const INVOICE_STATUS = {
  pending: { label: "Chờ trả", cls: "warning", icon: "◷" },
  paid: { label: "Đã nhận", cls: "good", icon: "✓" },
  cancelled: { label: "Đã hủy", cls: "neutral", icon: "✕" },
};

/** Binance Pay USDT: bật/tắt, Pay ID, tỷ giá, trạng thái đọc lịch sử, hóa đơn gần đây. */
async function binanceTile(el, refreshCounts) {
  let st = await api("/binance");
  const draw = () => {
    const s = st.status || {};
    const health = !st.keys_configured
      ? html`<span class="badge critical">Thiếu API key</span>`
      : !st.enabled
        ? html`<span class="badge neutral">Đang tắt</span>`
        : s.last_error
          ? html`<span class="badge critical">Lỗi đọc</span>`
          : html`<span class="badge good live">Đang chạy</span>`;
    mount(
      el,
      html`<div class="tile-head"><p class="tile-title">Binance Pay USDT</p>${health}</div>
        ${st.keys_configured
          ? ""
          : html`<p class="muted small" style="margin:0 0 14px">Thêm <code>BINANCE_API_KEY</code> và <code>BINANCE_API_SECRET</code> (key <b>chỉ bật quyền đọc</b>) vào file <code>.env</code> rồi khởi động lại bot.</p>`}
        <form id="bnbForm" class="form-grid">
          <label class="field"><span>Binance Pay ID nhận tiền</span><input class="input mono" name="pay_id" inputmode="numeric" maxlength="20" placeholder="vd 123456789" value="${st.pay_id}"></label>
          <label class="field"><span>Tỷ giá (đ cho 1 USDT)</span><input class="input" type="number" name="rate" min="1000" max="1000000" step="10" required value="${st.rate}"></label>
          <label class="field"><span>Nhận thanh toán USDT</span><label class="switch"><input type="checkbox" name="enabled" ${st.enabled ? raw("checked") : ""}><span class="track"></span></label></label>
        </form>
        <p class="muted small" style="margin:10px 0 0">Khách chuyển đúng số USDT của hóa đơn tới Pay ID này. Bot đọc lịch sử Binance Pay mỗi ${st.poll_seconds} giây để khớp; giao dịch không khớp nằm ở tab <b>Chưa khớp</b> bên dưới để gán tay.
          ${s.last_ok_at ? html`Lần đọc thành công gần nhất: <b>${dt(s.last_ok_at)}</b>.` : ""}</p>
        ${s.last_error ? html`<p class="small" style="color:#ff8a8a;margin:8px 0 0">Lỗi: ${s.last_error}</p>` : ""}
        <div class="form-actions">
          <button class="btn primary" id="bnbSave">Lưu</button>
          <button class="btn ghost" id="bnbPoll" ${st.ready ? "" : raw("disabled")}>Kiểm tra ngay</button>
        </div>
        <h3 class="section-title" style="margin-top:20px">Hóa đơn gần đây</h3>
        ${st.invoices.length
          ? html`<div class="table-wrap"><table class="table"><thead><tr><th>Mã</th><th>User</th><th>Loại</th><th class="r">USDT</th><th class="r">Quy đổi</th><th>Trạng thái</th><th>Tạo lúc</th></tr></thead>
            <tbody>${st.invoices.map(
              (i) => html`<tr><td class="mono">${i.code}</td><td class="mono">${i.user_id}</td><td>${i.purpose === "order" ? "Đơn hàng" : "Nạp ví"}</td>
                <td class="r num strong">${i.paid_usdt && i.paid_usdt !== i.usdt ? html`${i.paid_usdt} <span class="muted">/ ${i.usdt}</span>` : i.usdt}</td>
                <td class="r num">${money(i.amount_vnd)}</td><td>${badge(INVOICE_STATUS, i.status)}</td><td class="muted">${dt(i.created_at)}</td></tr>`,
            )}</tbody></table></div>`
          : html`<div class="empty">Chưa có hóa đơn USDT</div>`}`,
    );
    enhance(el);
  };
  draw();
  el.addEventListener("click", async (e) => {
    if (e.target.closest("#bnbSave")) {
      const f = el.querySelector("#bnbForm");
      if (!f.reportValidity()) return;
      try {
        st = await run(api("/binance", { method: "PUT", body: { enabled: f.enabled.checked, pay_id: f.pay_id.value.trim(), rate: Number(f.rate.value) } }), "Đã lưu cấu hình Binance Pay");
        draw();
      } catch {
        /* run() đã hiện toast lỗi */
      }
    } else if (e.target.closest("#bnbPoll")) {
      const btn = e.target.closest("#bnbPoll");
      btn.disabled = true;
      try {
        st = await run(api("/binance/poll", { method: "POST" }));
        toast(st.status?.last_error ? `Lỗi: ${st.status.last_error}` : st.new ? `Ghi nhận ${st.new} giao dịch mới` : "Không có giao dịch mới", st.status?.last_error ? "err" : "ok");
        draw();
        refreshCounts();
      } finally {
        btn.disabled = false;
      }
    }
  });
}
