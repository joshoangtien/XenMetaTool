import { api, confirmDialog, html, mount, run, toast } from "../core.js";

export const title = "Thông báo";
export const eyebrow = "Broadcast / gửi tới mọi user";

export async function render(view) {
  mount(
    view,
    html`<div class="bento">
      <article class="tile glass span-7" data-tilt="off">
        <p class="tile-title">Nội dung</p>
        <textarea class="textarea prose" id="text" maxlength="3500" style="min-height:240px" placeholder="🔥 Shop vừa về hàng mới…"></textarea>
        <div class="toolbar" style="margin:10px 0 0"><span class="mono small muted" id="len">0 / 3500</span>
          <button class="btn primary" id="send">Gửi</button></div>
        <p class="muted small">Gửi dạng văn bản thuần, ~20 tin/giây. Gửi ảnh/video: dùng nút <b>📣 Gửi thông báo</b> trong /admin trên bot.</p>
      </article>
      <article class="tile glass accent span-5" data-tilt="off">
        <p class="tile-title">Xem trước</p>
        <div id="preview" style="white-space:pre-wrap;font-size:1.05rem;min-height:120px;margin-top:10px">…</div>
      </article>
    </div>`,
  );
  const text = view.querySelector("#text");
  text.addEventListener("input", () => {
    view.querySelector("#len").textContent = `${text.value.length} / 3500`;
    view.querySelector("#preview").textContent = text.value || "…";
  });
  view.querySelector("#send").addEventListener("click", async () => {
    if (!text.value.trim()) return text.focus();
    const ok = await confirmDialog({
      title: "Gửi thông báo",
      message: "Tin nhắn sẽ được gửi tới toàn bộ user đang hoạt động. Không thể thu hồi sau khi gửi.",
      confirmText: "Gửi",
      icon: "✉",
    });
    if (!ok) return;
    const r = await run(api("/broadcast", { method: "POST", body: { text: text.value } }));
    toast(`Đang gửi cho ${r.queued} user — xong sẽ báo trong bot`, "info");
    text.value = "";
    text.dispatchEvent(new Event("input"));
  });
}
