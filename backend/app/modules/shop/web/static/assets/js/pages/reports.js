import { barList, columnChart } from "../charts.js";
import { TX_TYPES, api, compactMoney, day, html, isoDate, money, mount, num } from "../core.js";

export const title = "Báo cáo";
export const eyebrow = "Reports / theo khoảng thời gian";

export async function render(view, { actions }) {
  const today = new Date();
  const st = { from: isoDate(new Date(today.getTime() - 29 * 86400e3)), to: isoDate(today), preset: 30 };

  mount(
    actions,
    html`<a class="btn" id="csvOrders" download>Tải CSV đơn hàng</a><a class="btn" id="csvTx" download>Tải CSV sổ cái</a>`,
  );

  async function load() {
    actions.querySelector("#csvOrders").href = `/api/admin/reports/orders.csv?from=${st.from}&to=${st.to}`;
    actions.querySelector("#csvTx").href = `/api/admin/reports/transactions.csv?from=${st.from}&to=${st.to}`;
    const r = await api("/reports/summary", { query: { from: st.from, to: st.to } });
    mount(
      view,
      html`<div class="toolbar">
          <div class="chips" id="presets">
            ${[[7, "7 ngày"], [30, "30 ngày"], [90, "90 ngày"], [365, "1 năm"]].map(
              ([d, l]) => html`<button class="chip ${st.preset === d ? "active" : ""}" data-days="${d}">${l}</button>`,
            )}
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <input class="input" type="date" id="from" value="${st.from}" style="width:auto">
            <span class="muted">→</span>
            <input class="input" type="date" id="to" value="${st.to}" style="width:auto">
          </div>
        </div>
        <div class="bento">
          <article class="tile brut span-4 wide-md"><p class="tile-title">Doanh thu</p>
            <div class="hero-value" style="font-size:clamp(2.6rem,5vw,4.6rem)" data-count="${r.revenue}" data-format="compactMoney">0</div>
            <div class="stat-sub">${num(r.orders)} đơn · TB ${money(r.aov)}/đơn</div></article>
          <article class="tile glass span-8" data-tilt="off">
            <div class="stat-grid">
              <div><p class="tile-title">Tiền nạp</p><div class="stat-value" data-count="${r.topup}" data-format="compactMoney">0</div></div>
              <div><p class="tile-title">Giảm giá</p><div class="stat-value" data-count="${r.discount}" data-format="compactMoney">0</div></div>
              <div><p class="tile-title">User mới</p><div class="stat-value" data-count="${r.new_users}">0</div></div>
              <div><p class="tile-title">Đơn hủy</p><div class="stat-value" data-count="${r.cancelled}">0</div></div>
            </div>
          </article>

          <article class="tile glass span-12" data-tilt="off">
            <div class="tile-head"><p class="tile-title">Doanh thu theo ngày</p><span data-chart-actions></span></div>
            <div data-chart id="rev"></div>
          </article>
          <article class="tile glass span-6" data-tilt="off">
            <div class="tile-head"><p class="tile-title">Tiền nạp theo ngày</p><span data-chart-actions></span></div>
            <div data-chart id="top"></div>
          </article>
          <article class="tile glass span-6" data-tilt="off">
            <div class="tile-head"><p class="tile-title">User mới theo ngày</p><span data-chart-actions></span></div>
            <div data-chart id="nu"></div>
          </article>
          <article class="tile glass span-7" data-tilt="off">
            <div class="tile-head"><p class="tile-title">Top sản phẩm</p><span data-chart-actions></span></div>
            <div data-chart id="prod"></div>
          </article>
          <article class="tile glass span-5" data-tilt="off">
            <p class="tile-title">Biến động ví theo loại</p>
            <div class="table-wrap"><table class="table"><thead><tr><th>Loại</th><th class="r">Tổng</th></tr></thead>
              <tbody>${Object.entries(r.by_tx_type).map(
                ([k, v]) => html`<tr><td>${TX_TYPES[k] || k}</td><td class="r num strong">${v > 0 ? "+" : ""}${money(v)}</td></tr>`,
              )}</tbody></table></div>
            ${Object.keys(r.by_tx_type).length ? "" : html`<div class="empty">Trống</div>`}
          </article>
        </div>`,
    );
    const pts = r.days.map((d) => ({ ...d, label: day(d.day) }));
    columnChart(view.querySelector("#rev").parentElement, pts.map((d) => ({ label: d.label, value: d.revenue, tip: `${d.label} · ${d.orders} đơn` })), {
      tipFormat: money,
      valueHead: "Doanh thu",
      height: 260,
    });
    columnChart(view.querySelector("#top").parentElement, pts.map((d) => ({ label: d.label, value: d.topup })), { tipFormat: money, valueHead: "Tiền nạp" });
    columnChart(view.querySelector("#nu").parentElement, pts.map((d) => ({ label: d.label, value: d.new_users })), { tipFormat: num, format: num, valueHead: "User mới" });
    barList(
      view.querySelector("#prod").parentElement,
      r.top_products.map((p) => ({ label: p.name, value: p.revenue, tip: `${p.name} · ${num(p.quantity)} sp · ${num(p.orders)} đơn` })),
      { format: compactMoney, valueHead: "Doanh thu", labelHead: "Sản phẩm" },
    );
  }

  view.addEventListener("click", (e) => {
    const c = e.target.closest("[data-days]");
    if (!c) return;
    const d = Number(c.dataset.days);
    st.preset = d;
    st.to = isoDate(new Date());
    st.from = isoDate(new Date(Date.now() - (d - 1) * 86400e3));
    load();
  });
  view.addEventListener("change", (e) => {
    if (e.target.id === "from" || e.target.id === "to") {
      st[e.target.id] = e.target.value;
      st.preset = 0;
      if (st.from && st.to) load();
    }
  });

  await load();
}
