import { barList, columnChart, sparkline } from "../charts.js";
import { ORDER_STATUS, ago, api, badge, compactMoney, day, html, money, mount, num } from "../core.js";
import { mountCrystal } from "../scene3d.js";

export const title = "Tổng quan";
export const eyebrow = "Dashboard / 30 ngày";

function delta(cur, prev) {
  if (!prev) return cur ? html`<span class="delta up">mới</span>` : "";
  const pct = ((cur - prev) / prev) * 100;
  const up = pct >= 0;
  return html`<span class="delta ${up ? "up" : "down"}">${up ? "▲" : "▼"} ${Math.abs(pct).toFixed(1)}% vs 30 ngày trước</span>`;
}

export async function render(view) {
  const d = await api("/dashboard");
  const series = d.series;
  const revSpark = series.slice(-14).map((s) => s.revenue);
  const topupSpark = series.slice(-14).map((s) => s.topup);
  const ordersSpark = series.slice(-14).map((s) => s.orders);
  const energy = Math.min(1, d.today.orders / 20);

  mount(
    view,
    html`<div class="bento">
      <article class="tile glass hero span-8 row-2" data-tilt="off">
        <div class="hero3d" id="hero3d" aria-hidden="true"></div>
        <div class="hero-content">
          <p class="tile-title">Doanh thu 30 ngày</p>
          <div class="hero-value" data-count="${d.month.revenue}" data-format="compactMoney">0</div>
          <div class="stat-sub">
            ${delta(d.month.revenue, d.month.prev_revenue)}
            <span>${num(d.month.orders)} đơn</span>
          </div>
          <div class="stat-sub" style="margin-top:22px">
            <span class="mono small">7 ngày: <b>${money(d.week.revenue)}</b></span>
            <span class="mono small">Nạp 30 ngày: <b>${money(d.month.topup)}</b></span>
          </div>
        </div>
        <span class="hero-hint">↻ kéo để xoay</span>
      </article>

      <article class="tile brut span-4">
        <p class="tile-title">Hôm nay</p>
        <div class="stat-value" data-count="${d.today.revenue}" data-format="money">0</div>
        <div class="stat-sub"><span>${num(d.today.orders)} đơn</span><span>+${num(d.today.new_users)} user</span></div>
      </article>

      <article class="tile glass span-4">
        <p class="tile-title">Nạp hôm nay</p>
        <div class="stat-value" data-count="${d.today.topup}" data-format="money">0</div>
        ${sparkline(topupSpark)}
      </article>

      <article class="tile glass span-3">
        <p class="tile-title">Người dùng</p>
        <div class="stat-value" data-count="${d.users_total}">0</div>
        <div class="stat-sub">tổng tài khoản</div>
      </article>
      <article class="tile glass span-3">
        <p class="tile-title">Số dư user đang giữ</p>
        <div class="stat-value" data-count="${d.balance_held}" data-format="compactMoney">0</div>
        <div class="stat-sub">tiền đã nạp chưa tiêu</div>
      </article>
      <article class="tile glass span-3">
        <p class="tile-title">Hàng trong kho</p>
        <div class="stat-value" data-count="${d.stock_total}">0</div>
        <div class="stat-sub">item chưa bán</div>
      </article>
      <article class="tile glass span-3 ${d.pending_orders || d.unmatched_payments ? "alert" : ""}">
        <p class="tile-title">Cần xử lý</p>
        <div class="list">
          <a class="list-row" href="#/orders"><span>Đơn chờ giao</span><b class="num">${d.pending_orders}</b></a>
          <a class="list-row" href="#/money"><span>Nạp chưa khớp</span><b class="num">${d.unmatched_payments}</b></a>
          <a class="list-row" href="#/game"><span>Lượt quay hôm nay</span><b class="num">${d.spins_today}</b></a>
        </div>
      </article>

      <article class="tile glass span-8" data-tilt="off">
        <div class="tile-head"><p class="tile-title">Doanh thu theo ngày</p><span data-chart-actions></span></div>
        <div data-chart id="revChart"></div>
      </article>

      <article class="tile glass span-4">
        <p class="tile-title">Đơn / ngày (14 ngày)</p>
        <div class="stat-value" data-count="${ordersSpark.reduce((a, b) => a + b, 0)}">0</div>
        ${sparkline(ordersSpark)}
        <p class="tile-title" style="margin-top:18px">Doanh thu 14 ngày</p>
        ${sparkline(revSpark)}
      </article>

      <article class="tile glass span-5" data-tilt="off">
        <div class="tile-head"><p class="tile-title">Top sản phẩm (30 ngày)</p><span data-chart-actions></span></div>
        <div data-chart id="topChart"></div>
      </article>

      <article class="tile glass span-4">
        <div class="tile-head"><p class="tile-title">Sắp hết hàng</p><a class="btn sm ghost" href="#/catalog">Xem tất cả</a></div>
        <div class="list">
          ${d.low_stock.length
            ? d.low_stock.slice(0, 6).map(
                (p) => html`<div class="list-row"><span>${p.name}</span>${p.stock === 0 ? html`<span class="badge critical">✕ Hết</span>` : html`<span class="badge warning">! ${p.stock}</span>`}</div>`,
              )
            : html`<div class="empty"><span class="big">✓</span>Kho ổn</div>`}
        </div>
      </article>

      <article class="tile glass span-3">
        <p class="tile-title">Sự kiện đang chạy</p>
        <div class="list">
          ${d.live_events.length
            ? d.live_events.map(
                (e) => html`<div class="list-row"><span>${e.name}</span><span class="badge good live">${e.type === "sale" ? `-${e.percent}%` : `+${e.percent}%`}</span></div>`,
              )
            : html`<div class="empty">Không có<br><a href="#/events">Tạo sự kiện →</a></div>`}
        </div>
      </article>

      <article class="tile glass span-12" data-tilt="off">
        <div class="tile-head"><p class="tile-title">Đơn gần đây</p><a class="btn sm ghost" href="#/orders">Xem tất cả</a></div>
        <div class="table-wrap"><table class="table">
          <thead><tr><th>Mã</th><th>Sản phẩm</th><th>User</th><th class="r">Tổng</th><th>Trạng thái</th><th>Lúc</th></tr></thead>
          <tbody>
            ${d.recent_orders.map(
              (o) => html`<tr><td class="mono">${o.code}</td><td>${o.product_name} ×${o.quantity}</td><td class="mono">${o.user_id}</td>
                <td class="r num strong">${money(o.total)}</td><td>${badge(ORDER_STATUS, o.status)}</td><td class="muted">${ago(o.created_at)}</td></tr>`,
            )}
          </tbody>
        </table></div>
        ${d.recent_orders.length ? "" : html`<div class="empty">Chưa có đơn nào</div>`}
      </article>
    </div>`,
  );

  columnChart(
    view.querySelector("#revChart").parentElement,
    series.map((s) => ({ label: day(s.day), value: s.revenue, tip: `${day(s.day)} · ${s.orders} đơn` })),
    { tipFormat: money, valueHead: "Doanh thu" },
  );
  barList(
    view.querySelector("#topChart").parentElement,
    d.top_products.map((p) => ({ label: p.name, value: p.revenue, tip: `${p.name} · ${p.quantity} sp` })),
    { format: compactMoney, valueHead: "Doanh thu", labelHead: "Sản phẩm" },
  );

  const destroy = await mountCrystal(view.querySelector("#hero3d"), { energy });
  return destroy;
}
