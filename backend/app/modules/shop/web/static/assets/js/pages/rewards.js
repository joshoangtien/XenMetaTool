import { api, html, money, mount, num, raw, run } from "../core.js";

export const title = "Thưởng";
export const eyebrow = "Điểm danh hằng ngày · Giới thiệu bạn bè";

function previewRewards(cfg) {
  const days = Math.min(Number(cfg.max_streak) || 1, 10);
  return Array.from({ length: days }, (_, i) => Number(cfg.base) + Number(cfg.step) * i);
}

export async function render(view) {
  let data = await api("/rewards");

  function draw() {
    const ck = data.checkin;
    const rf = data.referral;
    const preview = previewRewards(ck.config);
    mount(
      view,
      html`<div class="bento">
        <article class="tile glass span-6" data-tilt="off">
          <div class="tile-head"><p class="tile-title">📅 Điểm danh hằng ngày</p></div>
          <form id="ckForm" class="form-grid">
            <label class="field"><span>Bật điểm danh</span><label class="switch"><input type="checkbox" name="enabled" ${ck.config.enabled ? raw("checked") : ""}><span class="track"></span></label></label>
            <label class="field"><span>Chỉ user đã từng nạp</span><label class="switch"><input type="checkbox" name="require_deposit" ${ck.config.require_deposit ? raw("checked") : ""}><span class="track"></span></label></label>
            <label class="field"><span>Thưởng ngày 1 (đ)</span><input class="input" type="number" min="0" step="100" name="base" value="${ck.config.base}"></label>
            <label class="field"><span>Cộng thêm mỗi ngày liên tiếp (đ)</span><input class="input" type="number" min="0" step="50" name="step" value="${ck.config.step}"></label>
            <label class="field"><span>Chuỗi tối đa (ngày)</span><input class="input" type="number" min="1" max="365" name="max_streak" value="${ck.config.max_streak}"></label>
          </form>
          <p class="tile-title" style="margin-top:16px">Thưởng theo chuỗi</p>
          <div id="ckPreview" class="chips">${preview.map((v, i) => html`<span class="chip" style="cursor:default">N${i + 1}: ${money(v)}</span>`)}</div>
          <div class="form-actions"><button class="btn primary" id="saveCk">Lưu</button></div>
        </article>

        <article class="tile glass span-6" data-tilt="off">
          <p class="tile-title">Điểm danh — số liệu</p>
          <div class="stat-grid">
            <div><div class="stat-value" data-count="${ck.stats.today}">0</div><div class="stat-sub">hôm nay</div></div>
            <div><div class="stat-value" data-count="${ck.stats.week_users}">0</div><div class="stat-sub">user 7 ngày</div></div>
            <div><div class="stat-value" data-count="${ck.stats.week_paid}" data-format="compactMoney">0</div><div class="stat-sub">đã thưởng 7 ngày</div></div>
          </div>
          <p class="tile-title" style="margin-top:18px">Chuỗi dài nhất hôm nay</p>
          <div class="list">${ck.stats.top_streaks_today.length
            ? ck.stats.top_streaks_today.map((s) => html`<div class="list-row"><span class="mono">${s.user_id}</span><b>🔥 ${s.streak} ngày</b></div>`)
            : html`<div class="empty">Chưa ai điểm danh hôm nay</div>`}</div>
        </article>

        <article class="tile glass span-5" data-tilt="off">
          <div class="tile-head"><p class="tile-title">🤝 Giới thiệu bạn bè</p></div>
          <form id="rfForm" class="form-grid">
            <label class="field"><span>Bật giới thiệu</span><label class="switch"><input type="checkbox" name="enabled" ${rf.config.enabled ? raw("checked") : ""}><span class="track"></span></label></label>
            <label class="field"><span>Hoa hồng (%)</span><input class="input" type="number" min="0" max="50" name="percent" value="${rf.config.percent}"></label>
            <label class="field" style="grid-column:1/-1"><span>Tính hoa hồng theo</span><select class="select" name="basis">
              <option value="purchase" ${rf.config.basis !== "topup" ? raw("selected") : ""}>Đơn mua thành công (khuyên dùng)</option>
              <option value="topup" ${rf.config.basis === "topup" ? raw("selected") : ""}>Mỗi lần nạp tiền</option>
            </select></label>
            <label class="field"><span>Hưởng trong (ngày, 0 = mãi)</span><input class="input" type="number" min="0" max="3650" name="window_days" value="${rf.config.window_days}"></label>
            <label class="field"><span>Tối thiểu mỗi đơn/lần nạp (đ)</span><input class="input" type="number" min="0" step="1000" name="min_amount" value="${rf.config.min_amount}"></label>
            <label class="field"><span>Mã chào mừng người mới (%)</span><input class="input" type="number" min="0" max="50" name="welcome_percent" value="${rf.config.welcome_percent}"></label>
            <label class="field"><span>Hạn dùng mã (ngày)</span><input class="input" type="number" min="1" max="365" name="welcome_days" value="${rf.config.welcome_days}"></label>
          </form>
          <p class="muted small">Theo đơn mua: chỉ trả khi người được mời mua thành công, đơn bị hủy + hoàn tiền thì tự thu hồi. Hoa hồng nằm trong ví shop (không rút tiền mặt). Mã chào mừng: 1 lần, chỉ chủ mã dùng, tự áp vào đơn đầu. Đặt 0% để tắt.</p>
          <div class="form-actions"><button class="btn primary" id="saveRf">Lưu</button></div>
        </article>

        <article class="tile glass span-7" data-tilt="off">
          <div class="tile-head"><p class="tile-title">Top người giới thiệu</p>
            <span class="mono small muted">${num(rf.referred)} user được mời · đã trả ${money(rf.paid_30d)} / 30 ngày</span></div>
          <div class="table-wrap"><table class="table">
            <thead><tr><th>User</th><th class="r">Đã mời</th><th class="r">Hoa hồng</th></tr></thead>
            <tbody>${rf.top.map(
              (u) => html`<tr><td>${u.full_name || u.id}<div class="muted small mono">${u.id}${u.username ? " @" + u.username : ""}</div></td>
                <td class="r num strong">${num(u.referrals)}</td><td class="r num">${money(u.earned)}</td></tr>`,
            )}</tbody></table></div>
          ${rf.top.length ? "" : html`<div class="empty">Chưa có ai giới thiệu</div>`}
        </article>
      </div>`,
    );
    const form = view.querySelector("#ckForm");
    form.addEventListener("input", () => {
      const cfg = { base: form.base.value, step: form.step.value, max_streak: form.max_streak.value };
      mount(view.querySelector("#ckPreview"), html`${previewRewards(cfg).map((v, i) => html`<span class="chip" style="cursor:default">N${i + 1}: ${money(v)}</span>`)}`);
    });
  }

  view.addEventListener("click", async (e) => {
    if (e.target.closest("#saveCk")) {
      const f = view.querySelector("#ckForm");
      await run(
        api("/rewards/checkin", {
          method: "PUT",
          body: {
            enabled: f.enabled.checked,
            require_deposit: f.require_deposit.checked,
            base: Number(f.base.value),
            step: Number(f.step.value),
            max_streak: Number(f.max_streak.value),
          },
        }),
        "Đã lưu điểm danh",
      );
      data = await api("/rewards");
      draw();
    }
    if (e.target.closest("#saveRf")) {
      const f = view.querySelector("#rfForm");
      await run(
        api("/rewards/referral", {
          method: "PUT",
          body: {
            enabled: f.enabled.checked,
            percent: Number(f.percent.value),
            basis: f.basis.value,
            window_days: Number(f.window_days.value),
            min_amount: Number(f.min_amount.value),
            welcome_percent: Number(f.welcome_percent.value),
            welcome_days: Number(f.welcome_days.value),
          },
        }),
        "Đã lưu giới thiệu",
      );
      data = await api("/rewards");
      draw();
    }
  });

  draw();
}
