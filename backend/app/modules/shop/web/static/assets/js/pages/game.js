import { SERIES, segmentedBar } from "../charts.js";
import { ago, api, confirmDialog, formDialog, html, money, mount, num, raw, run, toast } from "../core.js";

export const title = "Mini game";
export const eyebrow = "Vòng quay may mắn";

export async function render(view) {
  let data = await api("/game");
  let rotation = 0;

  function wheelGradient(prizes) {
    const active = prizes.filter((p) => p.is_active && p.weight > 0);
    const total = active.reduce((s, p) => s + p.weight, 0) || 1;
    let acc = 0;
    const stops = active.map((p, i) => {
      const from = (acc / total) * 360;
      acc += p.weight;
      const to = (acc / total) * 360;
      return `${SERIES[i % 8]} ${from}deg ${to}deg`;
    });
    return { css: stops.length ? `conic-gradient(${stops.join(",")})` : "var(--surface-2)", active, total };
  }

  function draw() {
    const { config, prizes, recent, week } = data;
    const wheel = wheelGradient(prizes);
    const net = week.collected - week.paid_out;
    mount(
      view,
      html`<div class="bento">
        <article class="tile glass span-5 row-2" data-tilt="off">
          <div class="tile-head"><p class="tile-title">Xem trước vòng quay</p>
            <span class="badge ${config.enabled ? "good live" : "neutral"}">${config.enabled ? "Đang mở" : "◌ Đang đóng"}</span></div>
          <div class="wheel-wrap">
            <div class="wheel-pin" aria-hidden="true"></div>
            <div class="wheel" id="wheel" style="background:${raw(wheel.css)};--rot:${rotation}deg"></div>
            <button class="wheel-hub" id="spin" aria-label="Quay thử (không mất tiền)">QUAY</button>
          </div>
          <p class="muted small" style="text-align:center;margin:14px 0 0">Bấm QUAY để thử — chỉ mô phỏng, không trừ/cộng tiền.</p>
          <p class="mono" style="text-align:center;margin:6px 0 0;min-height:1.4em" id="result" aria-live="polite"></p>
        </article>

        <article class="tile glass span-7" data-tilt="off">
          <p class="tile-title">Cấu hình</p>
          <form id="cfg" class="form-grid">
            <label class="field"><span>Mở vòng quay</span><label class="switch"><input type="checkbox" name="enabled" ${config.enabled ? raw("checked") : ""}><span class="track"></span></label></label>
            <label class="field"><span>Lượt / ngày / user</span><input class="input" type="number" min="1" max="100" name="spins_per_day" value="${config.spins_per_day}"></label>
            <label class="field"><span>Giá mỗi lượt (đ, 0 = free)</span><input class="input" type="number" min="0" step="500" name="cost" value="${config.cost}"></label>
          </form>
          <div class="form-actions"><button class="btn primary" id="saveCfg">Lưu</button></div>
        </article>

        <article class="tile glass span-7" data-tilt="off">
          <div class="tile-head"><p class="tile-title">7 ngày qua</p></div>
          <div class="stat-grid">
            <div><div class="stat-value">${num(week.spins)}</div><div class="stat-sub">lượt quay</div></div>
            <div><div class="stat-value">${money(week.collected)}</div><div class="stat-sub">thu từ lượt quay</div></div>
            <div><div class="stat-value">${money(week.paid_out)}</div><div class="stat-sub">đã trả thưởng</div></div>
          </div>
          <p class="stat-sub" style="margin-top:14px">Lãi/lỗ game: <b>${net >= 0 ? "+" : ""}${money(net)}</b>
          ${config.cost > 0 && wheel.active.length ? html`· Kỳ vọng trả thưởng mỗi lượt: <b>${money(wheel.active.reduce((s, p) => s + (p.amount * p.weight) / wheel.total, 0))}</b> / giá ${money(config.cost)}` : ""}</p>
        </article>

        <article class="tile glass span-12" data-tilt="off">
          <div class="tile-head"><p class="tile-title">Giải thưởng & tỉ lệ</p><button class="btn sm primary" id="addPrize">Thêm</button></div>
          ${wheel.active.length ? segmentedBar(wheel.active.map((p) => ({ label: p.label, value: p.weight })), (v) => `trọng số ${v}`) : ""}
          <div class="table-wrap" style="margin-top:16px"><table class="table">
            <thead><tr><th>Tên giải</th><th class="r">Tiền thưởng</th><th class="r">Trọng số</th><th class="r">Tỉ lệ</th><th>Bật</th><th></th></tr></thead>
            <tbody id="prizes">${prizes.map(
              (p) => html`<tr data-id="${p.id}">
                <td><input class="input sm" data-f="label" value="${p.label}" maxlength="64"></td>
                <td class="r"><input class="input sm" style="max-width:140px;text-align:right" type="number" min="0" step="500" data-f="amount" value="${p.amount}"></td>
                <td class="r"><input class="input sm" style="max-width:100px;text-align:right" type="number" min="0" data-f="weight" value="${p.weight}"></td>
                <td class="r num">${p.is_active && p.weight > 0 ? ((p.weight / wheel.total) * 100).toFixed(1) + "%" : "—"}</td>
                <td><label class="switch"><input type="checkbox" data-f="is_active" ${p.is_active ? raw("checked") : ""}><span class="track"></span></label></td>
                <td class="r"><button class="btn sm danger ghost" data-del>Xóa</button></td>
              </tr>`,
            )}</tbody>
          </table></div>
          ${prizes.length ? "" : html`<div class="empty">Chưa có giải. Thêm ít nhất 1 giải (vd "Chúc may mắn" 0đ) để mở vòng quay.</div>`}
        </article>

        <article class="tile glass span-12" data-tilt="off">
          <p class="tile-title">Lượt quay gần đây</p>
          <div class="table-wrap"><table class="table"><thead><tr><th>User</th><th>Giải</th><th class="r">Phí</th><th class="r">Thưởng</th><th>Lúc</th></tr></thead>
            <tbody>${recent.map(
              (s) => html`<tr><td class="mono">${s.user_id}</td><td>${s.prize_label}</td><td class="r num">${money(s.cost)}</td>
                <td class="r num strong">${s.amount ? "+" + money(s.amount) : "—"}</td><td class="muted">${ago(s.created_at)}</td></tr>`,
            )}</tbody></table></div>
          ${recent.length ? "" : html`<div class="empty">Chưa có lượt quay</div>`}
        </article>
      </div>`,
    );
  }

  async function reload() {
    data = await api("/game");
    draw();
  }

  view.addEventListener("click", async (e) => {
    if (e.target.closest("#spin")) {
      const { active, total } = wheelGradient(data.prizes);
      if (!active.length) return toast("Chưa có giải nào đang bật", "err");
      let r = Math.random() * total;
      let idx = 0;
      let acc = 0;
      for (let i = 0; i < active.length; i++) {
        if (r < active[i].weight) {
          idx = i;
          break;
        }
        r -= active[i].weight;
      }
      for (let i = 0; i < idx; i++) acc += active[i].weight;
      const mid = ((acc + active[idx].weight / 2) / total) * 360;
      rotation += 360 * 5 + ((360 - mid - (rotation % 360)) % 360 + 360) % 360;
      const wheelEl = view.querySelector("#wheel");
      wheelEl.style.setProperty("--rot", `${rotation}deg`);
      view.querySelector("#result").textContent = "…";
      setTimeout(() => {
        const p = active[idx];
        view.querySelector("#result").textContent = `→ ${p.label}${p.amount ? " · " + money(p.amount) : ""}`;
      }, 4200);
      return;
    }
    if (e.target.closest("#saveCfg")) {
      const f = view.querySelector("#cfg");
      await run(
        api("/game/config", {
          method: "PUT",
          body: { enabled: f.enabled.checked, spins_per_day: Number(f.spins_per_day.value), cost: Number(f.cost.value) },
        }),
        "Đã lưu cấu hình",
      );
      return reload();
    }
    if (e.target.closest("#addPrize")) {
      const values = await formDialog({
        title: "Thêm giải thưởng",
        fields: [
          { name: "label", label: "Tên giải", required: true, maxlength: 64, placeholder: "vd: Jackpot" },
          { name: "amount", label: "Tiền thưởng (đ, 0 = chúc may mắn)", type: "number", required: true, min: 0, step: 500, value: 1000 },
          { name: "weight", label: "Trọng số (càng lớn càng dễ trúng)", type: "number", required: true, min: 0, value: 10 },
        ],
        confirmText: "Thêm",
        icon: "◍",
      });
      if (!values) return;
      await run(api("/game/prizes", { method: "POST", body: values }), "Đã thêm giải");
      return reload();
    }
    const del = e.target.closest("[data-del]");
    if (del) {
      const label = del.closest("tr").querySelector('[data-f="label"]')?.value || "";
      const ok = await confirmDialog({ title: "Xóa giải thưởng", message: html`Xóa giải <b>${label}</b> khỏi vòng quay? Tỉ lệ các giải còn lại sẽ tự tính lại.`, confirmText: "Xóa", danger: true });
      if (!ok) return;
      await run(api(`/game/prizes/${del.closest("tr").dataset.id}`, { method: "DELETE" }), "Đã xóa giải");
      return reload();
    }
  });

  view.addEventListener("change", async (e) => {
    const input = e.target.closest("[data-f]");
    if (!input) return;
    const id = input.closest("tr").dataset.id;
    const field = input.dataset.f;
    const value = input.type === "checkbox" ? input.checked : input.type === "number" ? Number(input.value) : input.value;
    await run(api(`/game/prizes/${id}`, { method: "PATCH", body: { [field]: value } }), "Đã lưu");
    reload();
  });

  draw();
}
