// Hand-rolled SVG charts: thin bars, 4px rounded data-ends, recessive grid,
// hover tooltip on every mark, and a table view for each chart.
import { compact, esc, hideTip, html, raw, showTip } from "./core.js";

/** Mốc trục tròn số (bước 1/2/5 × 10^n), 3–5 vạch. */
function niceTicks(v) {
  if (v <= 0) return [0, 1];
  const raw = v / 4;
  const exp = Math.pow(10, Math.floor(Math.log10(raw)));
  const f = raw / exp;
  const step = Math.max(1, (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * exp);
  const n = Math.ceil(v / step);
  return Array.from({ length: n + 1 }, (_, i) => i * step);
}

/** Thanh dọc: bo 4px phía đầu dữ liệu, vuông ở baseline. */
function colPath(x, y, w, h) {
  if (h <= 0) return "";
  const r = Math.min(4, w / 2, h);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}
function rowPath(x, y, w, h) {
  if (w <= 0) return "";
  const r = Math.min(4, h / 2, w);
  return `M${x},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h - r}Q${x + w},${y + h} ${x + w - r},${y + h}H${x}Z`;
}

function tableView(rows, labelHead, valueHead, format) {
  return html`<div class="table-wrap"><table class="table">
    <thead><tr><th>${labelHead}</th><th class="r">${valueHead}</th></tr></thead>
    <tbody>${rows.map((r) => html`<tr><td>${r.label}</td><td class="r num">${format(r.value)}</td></tr>`)}</tbody>
  </table></div>`;
}

function withToggle(container, draw, table) {
  let showTable = false;
  const wrap = document.createElement("div");
  const head = container.querySelector("[data-chart-actions]");
  if (head) {
    const btn = document.createElement("button");
    btn.className = "chart-toggle";
    btn.type = "button";
    btn.textContent = "Bảng";
    btn.addEventListener("click", () => {
      showTable = !showTable;
      btn.textContent = showTable ? "Biểu đồ" : "Bảng";
      render();
    });
    head.replaceChildren(btn);
  }
  const body = container.querySelector("[data-chart]") || container;
  body.replaceChildren(wrap);
  const render = () => {
    if (showTable) wrap.innerHTML = table().value;
    else draw(wrap);
  };
  const ro = new ResizeObserver(() => !showTable && draw(wrap));
  ro.observe(body);
  render();
}

/**
 * Biểu đồ cột (1 series). data: [{label, value, tip?}]
 */
export function columnChart(container, data, { format = compact, tipFormat = format, height = 220, valueHead = "Giá trị", labelHead = "Ngày" } = {}) {
  const draw = (wrap) => {
    const width = Math.max(260, wrap.clientWidth || 600);
    const m = { t: 10, r: 6, b: 26, l: 46 };
    const iw = width - m.l - m.r;
    const ih = height - m.t - m.b;
    const ticks = niceTicks(Math.max(0, ...data.map((d) => d.value)));
    const max = ticks[ticks.length - 1];
    const band = iw / Math.max(1, data.length);
    const bw = Math.max(2, Math.min(24, band - 2));
    const every = Math.ceil(data.length / Math.max(1, Math.floor(iw / 54)));

    let svg = `<svg viewBox="0 0 ${width} ${height}" height="${height}" role="img" aria-label="${esc(valueHead)}">`;
    svg += `<g class="grid">${ticks.map((t) => `<line x1="${m.l}" x2="${width - m.r}" y1="${m.t + ih - (t / max) * ih}" y2="${m.t + ih - (t / max) * ih}"/>`).join("")}</g>`;
    svg += `<g class="axis">${ticks.map((t) => `<text x="${m.l - 8}" y="${m.t + ih - (t / max) * ih + 3}" text-anchor="end">${esc(compact(t))}</text>`).join("")}`;
    svg += data.map((d, i) => (i % every === 0 || i === data.length - 1 ? `<text x="${m.l + band * i + band / 2}" y="${height - 6}" text-anchor="middle">${esc(d.label)}</text>` : "")).join("");
    svg += `</g><g>`;
    data.forEach((d, i) => {
      const h = (d.value / max) * ih;
      const x = m.l + band * i + (band - bw) / 2;
      svg += `<path class="bar bar-grow" data-i="${i}" style="animation-delay:${i * 14}ms" d="${colPath(x, m.t + ih - h, bw, h)}"/>`;
    });
    svg += `</g><g>`;
    data.forEach((d, i) => {
      svg += `<rect class="hit" data-i="${i}" x="${m.l + band * i}" y="${m.t}" width="${band}" height="${ih}" tabindex="0" aria-label="${esc(d.label)}: ${esc(tipFormat(d.value))}"/>`;
    });
    svg += `</g></svg>`;
    wrap.innerHTML = `<div class="chart">${svg}</div>`;

    const bars = wrap.querySelectorAll(".bar");
    const focus = (i, x, y) => {
      bars.forEach((b) => b.classList.toggle("dim", Number(b.dataset.i) !== i));
      const d = data[i];
      showTip(x, y, html`<strong>${tipFormat(d.value)}</strong>${d.tip || d.label}`);
    };
    const blur = () => {
      bars.forEach((b) => b.classList.remove("dim"));
      hideTip();
    };
    wrap.querySelectorAll(".hit").forEach((hit) => {
      const i = Number(hit.dataset.i);
      hit.addEventListener("pointermove", (e) => {
        const bar = bars[i].getBoundingClientRect();
        focus(i, bar.left + bar.width / 2, Math.min(bar.top, e.clientY));
      });
      hit.addEventListener("focus", () => {
        const r = hit.getBoundingClientRect();
        focus(i, r.left + r.width / 2, r.top + r.height / 2);
      });
      hit.addEventListener("pointerleave", blur);
      hit.addEventListener("blur", blur);
    });
  };
  withToggle(container, draw, () => tableView(data.map((d) => ({ label: d.tip || d.label, value: d.value })), labelHead, valueHead, tipFormat));
}

/** Thanh ngang xếp hạng (1 series), giá trị ở đầu thanh. data: [{label, value}] */
export function barList(container, data, { format = compact, valueHead = "Giá trị", labelHead = "Tên" } = {}) {
  const draw = (wrap) => {
    if (!data.length) {
      wrap.innerHTML = `<div class="empty">Chưa có dữ liệu</div>`;
      return;
    }
    const width = Math.max(260, wrap.clientWidth || 500);
    const rowH = 44;
    const height = data.length * rowH;
    const max = Math.max(1, ...data.map((d) => d.value));
    const valueW = 70;
    const iw = width - valueW;
    let svg = `<svg viewBox="0 0 ${width} ${height}" height="${height}" role="img" aria-label="${esc(valueHead)}">`;
    data.forEach((d, i) => {
      const y = i * rowH;
      const w = Math.max(2, (d.value / max) * iw);
      svg += `<text class="label" x="0" y="${y + 14}">${esc(d.label.length > 42 ? d.label.slice(0, 41) + "…" : d.label)}</text>`;
      svg += `<path class="bar hbar-grow" data-i="${i}" style="animation-delay:${i * 60}ms" d="${rowPath(0, y + 22, w, 12)}"/>`;
      svg += `<text class="value" x="${Math.min(w + 8, iw + 8)}" y="${y + 32}">${esc(format(d.value))}</text>`;
      svg += `<rect class="hit" data-i="${i}" x="0" y="${y}" width="${width}" height="${rowH}"/>`;
    });
    svg += `</svg>`;
    wrap.innerHTML = `<div class="chart">${svg}</div>`;
    const bars = wrap.querySelectorAll(".bar");
    wrap.querySelectorAll(".hit").forEach((hit) => {
      const i = Number(hit.dataset.i);
      hit.addEventListener("pointermove", (e) => {
        bars.forEach((b) => b.classList.toggle("dim", Number(b.dataset.i) !== i));
        showTip(e.clientX, e.clientY, html`<strong>${format(data[i].value)}</strong>${data[i].tip || data[i].label}`);
      });
      hit.addEventListener("pointerleave", () => {
        bars.forEach((b) => b.classList.remove("dim"));
        hideTip();
      });
    });
  };
  withToggle(container, draw, () => tableView(data, labelHead, valueHead, format));
}

/** Sparkline 2px, điểm cuối nhấn bằng màu series. */
export function sparkline(values) {
  if (!values.length) return raw("");
  const w = 200;
  const h = 36;
  const max = Math.max(1, ...values);
  const step = w / Math.max(1, values.length - 1);
  const pts = values.map((v, i) => [i * step, h - 4 - (v / max) * (h - 8)]);
  const d = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join("");
  const last = pts[pts.length - 1];
  return raw(`<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true">
    <path d="${d}L${w},${h}L0,${h}Z" fill="var(--series-1)" opacity=".10"/>
    <path d="${d}" fill="none" stroke="var(--series-1)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>
    <circle cx="${last[0]}" cy="${last[1]}" r="4" fill="var(--series-1)" stroke="var(--chart-surface)" stroke-width="2" vector-effect="non-scaling-stroke"/>
  </svg>`);
}

export const SERIES = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)", "var(--s7)", "var(--s8)"];

/** Thanh phân đoạn (một tổng chia phần) + legend. parts: [{label, value}] — tối đa 8, phần dư gộp "Khác". */
export function segmentedBar(parts, format = (v) => v) {
  let items = parts.filter((p) => p.value > 0);
  if (items.length > 8) {
    const rest = items.slice(7).reduce((s, p) => s + p.value, 0);
    items = [...items.slice(0, 7), { label: "Khác", value: rest }];
  }
  const total = items.reduce((s, p) => s + p.value, 0) || 1;
  return html`<div class="segbar" role="img" aria-label="${items.map((p) => `${p.label} ${Math.round((p.value / total) * 100)}%`).join(", ")}">
      ${items.map((p, i) => {
        const pct = (p.value / total) * 100;
        return html`<div style="flex-grow:${p.value};background:${raw(SERIES[i])}" title="${p.label}: ${format(p.value)} (${pct.toFixed(1)}%)">${pct >= 9 ? `${Math.round(pct)}%` : ""}</div>`;
      })}
    </div>
    <div class="legend">${items.map((p, i) => html`<span><i style="background:${raw(SERIES[i])}"></i>${p.label}</span>`)}</div>`;
}
