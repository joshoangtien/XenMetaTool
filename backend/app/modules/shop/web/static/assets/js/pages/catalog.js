import { api, closeDrawer, compact, confirmDialog, drawerFooter, enhance, fileSize, formData, html, money, mount, num, openDrawer, raw, run, toast, uploadFile } from "../core.js";

export const title = "Kho hàng";
export const eyebrow = "Danh mục · Sản phẩm · Nhập hàng";

let state = { categories: [], products: [], active: null, q: "" };

export async function render(view, { actions }) {
  mount(
    actions,
    html`<button class="btn ghost" id="layoutBtn">Menu bot</button><button class="btn" id="addCat">Thêm danh mục</button><button class="btn primary" id="addProd">Thêm sản phẩm</button>`,
  );
  actions.querySelector("#addCat").onclick = () => categoryForm();
  actions.querySelector("#layoutBtn").onclick = () => layoutForm();
  actions.querySelector("#addProd").onclick = () => productForm();
  await load();
  draw(view);

  view.addEventListener("click", async (e) => {
    const cat = e.target.closest("[data-cat]");
    if (cat) {
      const v = cat.dataset.cat;
      state.active = v === "all" ? null : v === "pinned" || v === "none" ? v : Number(v);
      return draw(view);
    }
    const editCat = e.target.closest("[data-edit-cat]");
    if (editCat) return categoryForm(state.categories.find((c) => c.id === Number(editCat.dataset.editCat)));
    const prod = e.target.closest("[data-prod]");
    if (prod) return productDetail(Number(prod.dataset.prod));
  });
  view.addEventListener("input", (e) => {
    if (e.target.id === "prodSearch") {
      state.q = e.target.value.toLowerCase();
      drawProducts(view);
    }
  });

  async function load() {
    [state.categories, state.products] = await Promise.all([api("/categories"), api("/products")]);
  }
  // Drawer (nội dung/file) báo thay đổi -> làm mới danh sách thẻ
  const onChanged = () => load().then(() => drawProducts(view));
  document.addEventListener("catalog:changed", onChanged);
  // Gỡ listener khi rời trang (các hàm bên dưới là khai báo, vẫn dùng được)
  const cleanup = () => document.removeEventListener("catalog:changed", onChanged);
  return cleanup;

  async function reload() {
    await load();
    draw(view);
  }

  function categoryForm(cat) {
    const body = openDrawer(
      cat ? "Sửa danh mục" : "Danh mục mới",
      html`<form id="catForm" class="form-grid">
          <label class="field" style="grid-column:1/-1"><span>Tên danh mục</span><input class="input" name="name" required maxlength="128" value="${cat?.name || ""}"></label>
          <label class="field"><span>Thứ tự</span><input class="input" type="number" name="sort_order" value="${cat?.sort_order ?? 0}"></label>
          ${iconFields(cat)}
          <label class="field"><span>Hiển thị</span><label class="switch"><input type="checkbox" name="is_active" ${cat?.is_active === false ? "" : raw("checked")}><span class="track"></span></label></label>
        </form>`,
      { footer: drawerFooter({ remove: cat ? {} : null, primary: cat ? "Lưu" : "Thêm" }) },
    );
    body.querySelector("#save").onclick = async () => {
      const form = body.querySelector("#catForm");
      if (!form.reportValidity()) return;
      const data = formData(form);
      await run(
        cat ? api(`/categories/${cat.id}`, { method: "PATCH", body: data }) : api("/categories", { method: "POST", body: data }),
        "Đã lưu danh mục",
      );
      closeDrawer();
      reload();
    };
    body.querySelector("#del")?.addEventListener("click", async () => {
      const ok = await confirmDialog({
        title: "Xóa danh mục",
        message: html`Xóa <b>${cat.name}</b>? ${cat.products ? html`<b>${cat.products}</b> sản phẩm bên trong sẽ chuyển sang <b>Không danh mục</b> (không bị xóa).` : ""}`,
        confirmText: "Xóa",
        danger: true,
      });
      if (!ok) return;
      await run(api(`/categories/${cat.id}`, { method: "DELETE" }), "Đã xóa danh mục");
      if (state.active === cat.id) state.active = null;
      closeDrawer();
      reload();
    });
  }

  function productForm(p) {
    const body = openDrawer(
      p ? "Sửa sản phẩm" : "Sản phẩm mới",
      html`<form id="prodForm" class="form-grid">
          <label class="field" style="grid-column:1/-1"><span>Tên sản phẩm</span><input class="input" name="name" required maxlength="256" value="${p?.name || ""}"></label>
          <label class="field"><span>Danh mục</span><select class="select" name="category_id">
            <option value="">— Không danh mục —</option>
            ${state.categories.map((c) => html`<option value="${c.id}" ${(p ? p.category_id : state.active) === c.id ? raw("selected") : ""}>${c.name}</option>`)}
          </select></label>
          <label class="field"><span>Giá (đ)</span><input class="input" type="number" min="0" step="100" name="price" required value="${p?.price ?? ""}"></label>
          <label class="field"><span>Kiểu giao</span><select class="select" name="delivery_type">
            <option value="stock" ${p?.delivery_type !== "manual" ? raw("selected") : ""}>Tự động (kho)</option>
            <option value="manual" ${p?.delivery_type === "manual" ? raw("selected") : ""}>Giao tay</option>
            <option value="digital" ${p?.delivery_type === "digital" ? raw("selected") : ""}>Nội dung cố định (tool/TUT)</option>
          </select></label>
          <label class="field"><span>Mua tối thiểu</span><input class="input" type="number" min="1" name="min_qty" value="${p?.min_qty ?? 1}"></label>
          <label class="field"><span>Mua tối đa</span><input class="input" type="number" min="1" name="max_qty" value="${p?.max_qty ?? 100}"></label>
          <label class="field"><span>Thứ tự</span><input class="input" type="number" name="sort_order" value="${p?.sort_order ?? 0}"></label>
          <label class="field" style="grid-column:1/-1"><span>Mô tả</span><textarea class="textarea prose" style="min-height:110px" name="description" maxlength="4000">${p?.description || ""}</textarea></label>
          <label class="field"><span>Đang bán</span><label class="switch"><input type="checkbox" name="is_active" ${p?.is_active === false ? "" : raw("checked")}><span class="track"></span></label></label>
          <label class="field" style="grid-column:span 2;min-width:240px"><span>🛡 Bảo hành</span>
            <div style="display:flex;gap:8px">
              <input class="input" type="number" min="1" name="warranty_value" id="wValue" value="${p?.warranty_value || 1}" style="max-width:96px" aria-label="Thời hạn" ${["none", "lifetime"].includes(p?.warranty_unit || "none") ? raw("hidden") : ""}>
              <select class="select" name="warranty_unit" id="wUnit" aria-label="Đơn vị" style="flex:1">
                ${[["none", "Không bảo hành"], ["hour", "giờ"], ["day", "ngày"], ["month", "tháng"], ["year", "năm"], ["lifetime", "Trọn đời"]].map(
                  ([v, l]) => html`<option value="${v}" ${(p?.warranty_unit || "none") === v ? raw("selected") : ""}>${l}</option>`,
                )}
              </select>
            </div></label>
          <label class="field"><span>Mỗi người mua 1 lần</span><label class="switch"><input type="checkbox" name="once_per_user" ${p?.once_per_user ? raw("checked") : ""}><span class="track"></span></label></label>
          ${iconFields(p)}
          <label class="field"><span>📌 Ghim lên đầu</span><label class="switch"><input type="checkbox" name="is_pinned" ${p?.is_pinned || (!p && state.active === "pinned") ? raw("checked") : ""}><span class="track"></span></label></label>
        </form>`,
      { footer: drawerFooter({ primary: p ? "Lưu" : "Thêm" }) },
    );
    const wUnit = body.querySelector("#wUnit");
    wUnit?.addEventListener("change", () => (body.querySelector("#wValue").hidden = ["none", "lifetime"].includes(wUnit.value)));
    body.querySelector("#save").onclick = async () => {
      const form = body.querySelector("#prodForm");
      if (!form.reportValidity()) return;
      const data = formData(form);
      data.category_id = data.category_id ? Number(data.category_id) : null;
      if (data.warranty_unit === "none" || data.warranty_unit === "lifetime") data.warranty_value = 0;
      const saved = await run(
        p ? api(`/products/${p.id}`, { method: "PATCH", body: data }) : api("/products", { method: "POST", body: data }),
        "Đã lưu sản phẩm",
      );
      await reload();
      productDetail(saved.id);
    };
  }

  async function productDetail(id) {
    const p = state.products.find((x) => x.id === id) || (await api(`/products`)).find((x) => x.id === id);
    const isStock = p.delivery_type === "stock";
    const isDigital = p.delivery_type === "digital";
    const typeLabel = isDigital ? "Nội dung số" : "Giao tay";
    const body = openDrawer(
      p.name,
      html`<div class="bento" style="gap:12px">
          <div class="tile brut span-6" style="min-height:auto" data-tilt="off"><p class="tile-title">Giá</p><div class="stat-value">${money(p.price)}</div></div>
          <div class="tile glass span-6" style="min-height:auto" data-tilt="off"><p class="tile-title">${isStock ? "Tồn kho" : typeLabel}</p>
            <div class="stat-value" id="stockCount">${isStock ? num(p.stock) : isDigital ? "∞" : "Tay"}</div>
            <div class="stat-sub">${num(p.sold)} đã bán${isDigital ? " · giao tự động" : isStock ? "" : " · admin giao"}</div></div>
        </div>
        <div class="setting-rows">
          <label class="setting-row"><span><b>Đang bán</b><small>Tắt để ẩn sản phẩm khỏi bot</small></span>
            <span class="switch"><input type="checkbox" id="toggle" ${p.is_active ? raw("checked") : ""}><span class="track"></span></span></label>
          <label class="setting-row"><span><b>Ghim lên đầu</b><small>Hiện ngay ở màn hình Mua hàng</small></span>
            <span class="switch"><input type="checkbox" id="pin" ${p.is_pinned ? raw("checked") : ""}><span class="track"></span></span></label>
        </div>
        ${isStock || isDigital
          ? html`<section>
              <h3 class="section-title">${isDigital ? "Nội dung giao cho khách" : "Nội dung gửi kèm (tùy chọn)"}</h3>
              <p class="muted small" style="margin:0 0 10px">${isDigital
                ? "Ai mua cũng nhận nội dung + file này ngay. Sửa lúc nào khách tải lại cũng nhận bản mới nhất."
                : "Gửi kèm sau hàng (key/tài khoản) cho mọi đơn: link tải tool, hướng dẫn, mật khẩu giải nén…"}</p>
              <textarea class="textarea" id="note" maxlength="3500" style="font-family:var(--font);min-height:120px" placeholder="Link tải: https://…&#10;Mật khẩu giải nén: …&#10;Hướng dẫn: …">${p.delivery_note || ""}</textarea>
              <div class="form-actions" style="margin-top:10px"><button class="btn" id="saveNote">Lưu</button></div>
              <h3 class="section-title" style="margin-top:18px">File giao kèm (tối đa 50MB)</h3>
              <div id="fileArea"></div>
              ${isDigital ? html`<div class="form-actions"><button class="btn ghost" id="notifyBuyers">Báo khách đã mua</button></div>` : ""}
            </section>`
          : ""}
        ${isStock
          ? html`<section>
              <div class="toolbar" style="margin-bottom:10px">
                <h3 class="section-title" style="margin:0">Nhập hàng</h3>
                <div class="chips" id="stockMode">
                  <button class="chip active" data-mode="lines">📄 Mỗi dòng 1 item</button>
                  <button class="chip" data-mode="files">🗂 Mỗi file 1 item (zip)</button>
                </div>
              </div>
              <div data-pane="lines">
                <label class="dropzone" id="drop">
                  <input type="file" accept=".txt,.csv,.zip,text/plain" id="file" hidden>
                  <b>Kéo thả file .txt vào đây</b> hoặc bấm để chọn file
                </label>
                <textarea class="textarea" id="stockText" placeholder="uid|pass|2fa&#10;uid|pass|2fa" style="margin-top:12px"></textarea>
              </div>
              <div data-pane="files" hidden>
                <label class="dropzone" id="dropFiles">
                  <input type="file" accept=".zip,.txt,.json,application/zip,text/plain" id="fileMulti" multiple hidden>
                  <b>Kéo thả file .zip (hoặc nhiều file .txt) vào đây</b>
                  <span class="muted small">Mỗi file trong zip = 1 item (cookie, profile…). Zip có thư mục con thì mỗi thư mục = 1 item. Bỏ qua file rác (__MACOSX, .DS_Store).</span>
                </label>
                <div class="list" id="pickedFiles" style="margin-top:10px"></div>
                <div class="progress" id="stockProgress" hidden><i></i></div>
              </div>
              <div class="toolbar" style="margin:10px 0 0">
                <span class="mono small muted" id="lineCount">0 dòng</span>
                <label class="switch small"><input type="checkbox" id="dedupe" checked><span class="track"></span>Bỏ item trùng</label>
              </div>
              <div class="form-actions"><button class="btn primary" id="addStock">Nhập kho</button><button class="btn danger ghost" id="clearStock">Xóa hàng tồn</button></div>
            </section>
            <section>
              <div class="toolbar" style="margin-bottom:8px">
                <h3 class="section-title" style="margin:0">Xem hàng</h3>
                <div class="chips" id="stockTabs"><button class="chip active" data-st="available">Chưa bán</button><button class="chip" data-st="sold">Đã bán</button></div>
              </div>
              <div class="stock-preview list" id="stockList"></div>
            </section>`
          : isDigital
            ? ""
            : html`<p class="muted">Sản phẩm giao tay: khi khách mua, đơn sẽ vào mục <a href="#/orders">Đơn hàng</a> với trạng thái <b>Chờ giao</b>.</p>`}`,
      { footer: drawerFooter({ remove: {}, primary: "Chỉnh sửa", primaryId: "edit" }) },
    );

    body.querySelector("#edit").onclick = () => productForm(p);
    body.querySelector("#pin").onchange = async (e) => {
      const on = e.target.checked;
      Object.assign(p, await run(api(`/products/${p.id}`, { method: "PATCH", body: { is_pinned: on } }), on ? "Đã ghim lên đầu" : "Đã bỏ ghim"));
      await load();
      drawProducts(view);
    };
    body.querySelector("#toggle").onchange = async (e) => {
      const on = e.target.checked;
      Object.assign(p, await run(api(`/products/${p.id}`, { method: "PATCH", body: { is_active: on } }), on ? "Đã mở bán" : "Đã ẩn sản phẩm"));
      await load();
      drawProducts(view);
    };
    body.querySelector("#del").onclick = async () => {
      const ok = await confirmDialog({
        title: "Xóa sản phẩm",
        message: html`Xóa <b>${p.name}</b> cùng <b>${num(p.stock)}</b> item chưa bán trong kho? Đơn cũ vẫn giữ lịch sử.`,
        confirmText: "Xóa",
        danger: true,
      });
      if (!ok) return;
      await run(api(`/products/${p.id}`, { method: "DELETE" }), "Đã xóa sản phẩm");
      closeDrawer();
      reload();
    };
    if (isStock || isDigital) wireDelivery(body, p);
    if (!isStock) return;

    const text = body.querySelector("#stockText");
    let mode = "lines";
    let picked = [];
    const count = () => {
      const el = body.querySelector("#lineCount");
      if (mode === "files") {
        const bytes = picked.reduce((s, f) => s + f.size, 0);
        el.textContent = picked.length ? `${num(picked.length)} file · ${fileSize(bytes)}` : "Chưa chọn file";
        return;
      }
      const n = text.value.split(/\r?\n/).filter((l) => l.trim()).length;
      el.textContent = `${num(n)} dòng`;
    };
    text.addEventListener("input", count);
    const setMode = (m) => {
      mode = m;
      body.querySelectorAll("#stockMode .chip").forEach((c) => c.classList.toggle("active", c.dataset.mode === m));
      body.querySelectorAll("[data-pane]").forEach((el) => (el.hidden = el.dataset.pane !== m));
      count();
    };
    body.querySelector("#stockMode").addEventListener("click", (e) => {
      const c = e.target.closest("[data-mode]");
      if (c) setMode(c.dataset.mode);
    });
    const isZip = (f) => /\.zip$/i.test(f.name);
    const drawPicked = () => {
      mount(
        body.querySelector("#pickedFiles"),
        html`${picked.map(
          (f, i) => html`<div class="list-row"><span>${isZip(f) ? "🗜" : "📎"} ${f.name} <span class="muted small">${fileSize(f.size)}</span></span>
            <button class="btn sm ghost" data-unpick="${i}">Bỏ</button></div>`,
        )}`,
      );
      count();
    };
    const pick = (list) => {
      const files = [...(list || [])];
      if (!files.length) return;
      picked.push(...files);
      setMode("files");
      drawPicked();
    };
    body.querySelector("#pickedFiles").addEventListener("click", (e) => {
      const b = e.target.closest("[data-unpick]");
      if (!b) return;
      picked.splice(Number(b.dataset.unpick), 1);
      drawPicked();
    });
    const readFile = async (file) => {
      if (!file) return;
      if (isZip(file)) return pick([file]); // zip luôn là hàng dạng file
      if (file.size > 8 * 1024 * 1024) return toast("File quá lớn (tối đa 8MB)", "err");
      text.value = (text.value ? text.value.trimEnd() + "\n" : "") + (await file.text());
      count();
      toast(`Đã đọc ${file.name}`, "info");
    };
    const wireDrop = (zone, onFiles) => {
      ["dragenter", "dragover"].forEach((ev) => zone.addEventListener(ev, (e) => (e.preventDefault(), zone.classList.add("over"))));
      ["dragleave", "drop"].forEach((ev) => zone.addEventListener(ev, () => zone.classList.remove("over")));
      zone.addEventListener("drop", (e) => {
        e.preventDefault();
        onFiles(e.dataTransfer.files);
      });
    };
    body.querySelector("#file").addEventListener("change", (e) => (readFile(e.target.files[0]), (e.target.value = "")));
    body.querySelector("#fileMulti").addEventListener("change", (e) => (pick(e.target.files), (e.target.value = "")));
    wireDrop(body.querySelector("#drop"), (files) => ([...files].some(isZip) ? pick(files) : readFile(files[0])));
    wireDrop(body.querySelector("#dropFiles"), pick);

    const afterAdd = (res) => {
      body.querySelector("#stockCount").textContent = num(res.stock);
      body.querySelector("#stockCount").classList.add("flash");
      loadStock("available");
      load().then(() => drawProducts(view));
    };
    body.querySelector("#addStock").onclick = async () => {
      const dedupe = body.querySelector("#dedupe").checked;
      if (mode === "files") {
        if (!picked.length) return toast("Chưa chọn file nào", "err");
        const bar = body.querySelector("#stockProgress");
        const btn = body.querySelector("#addStock");
        bar.hidden = false;
        btn.disabled = true;
        try {
          const res = await run(
            uploadFile(`/products/${p.id}/stock/files`, picked, (r) => (bar.firstElementChild.style.width = `${Math.round(r * 100)}%`), { dedupe: dedupe ? "1" : "0" }),
          );
          toast(`Đã thêm ${num(res.added)} file vào kho${res.skipped ? ` · bỏ ${num(res.skipped)} trùng` : ""} · tồn ${num(res.stock)}`);
          picked = [];
          drawPicked();
          afterAdd(res);
        } finally {
          bar.hidden = true;
          bar.firstElementChild.style.width = "0";
          btn.disabled = false;
        }
        return;
      }
      if (!text.value.trim()) return toast("Chưa có dòng nào", "err");
      const res = await run(api(`/products/${p.id}/stock`, { method: "POST", body: { text: text.value, dedupe } }));
      toast(`Đã thêm ${num(res.added)} item · tồn ${num(res.stock)}`);
      text.value = "";
      count();
      afterAdd(res);
    };
    body.querySelector("#clearStock").onclick = async () => {
      const ok = await confirmDialog({
        title: "Xóa hàng tồn",
        message: html`Xóa toàn bộ hàng <b>chưa bán</b> của <b>${p.name}</b>? Hàng đã bán và đang giữ cho đơn chờ thanh toán không bị ảnh hưởng.`,
        confirmText: "Xóa",
        danger: true,
      });
      if (!ok) return;
      const res = await run(api(`/products/${p.id}/stock`, { method: "DELETE" }));
      toast(`Đã xóa ${num(res.removed)} item`);
      body.querySelector("#stockCount").textContent = "0";
      loadStock("available");
      load().then(() => drawProducts(view));
    };

    const list = body.querySelector("#stockList");
    async function loadStock(status) {
      body.querySelectorAll("#stockTabs .chip").forEach((c) => c.classList.toggle("active", c.dataset.st === status));
      const items = await api(`/products/${p.id}/stock`, { query: { status } });
      mount(
        list,
        items.length
          ? html`${items.map(
              (i) => html`<div class="list-row"><span title="${i.content}">${i.content}</span>
                <span class="row-actions">${i.is_file ? html`<a class="btn sm ghost" href="/api/admin/stock/${i.id}/download" download>Tải về</a>` : ""}
                ${status === "available" ? html`<button class="btn sm danger ghost" data-del-item="${i.id}">Xóa</button>` : html`<span class="meta">#${i.order_id ?? "—"}</span>`}</span></div>`,
            )}${items.length === 100 ? html`<div class="empty">Hiển thị 100 item mới nhất</div>` : ""}`
          : html`<div class="empty">Trống</div>`,
      );
    }
    body.querySelector("#stockTabs").addEventListener("click", (e) => {
      const c = e.target.closest("[data-st]");
      if (c) loadStock(c.dataset.st);
    });
    list.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-del-item]");
      if (!b) return;
      await run(api(`/stock/${b.dataset.delItem}`, { method: "DELETE" }));
      b.closest(".list-row").remove();
      const n = Math.max(0, Number(body.querySelector("#stockCount").textContent.replace(/\D/g, "")) - 1);
      body.querySelector("#stockCount").textContent = num(n);
    });
    loadStock("available");
  }
}

/** Nội dung giao / gửi kèm + file (upload có thanh tiến trình). */
function wireDelivery(body, p) {
  body.querySelector("#saveNote").onclick = async () => {
    const saved = await run(api(`/products/${p.id}`, { method: "PATCH", body: { delivery_note: body.querySelector("#note").value } }), "Đã lưu nội dung");
    Object.assign(p, saved);
    document.dispatchEvent(new Event("catalog:changed"));
  };
  const area = body.querySelector("#fileArea");
  const renderFile = () => {
    const ext = (p.file_name || "").split(".").pop().slice(0, 4) || "file";
    mount(
      area,
      p.file_name
        ? html`<div class="file-box"><div class="file-ico">${ext}</div>
            <div class="file-meta"><b title="${p.file_name}">${p.file_name}</b><span class="muted small">${fileSize(p.file_size)}</span></div>
            <a class="btn sm" href="/api/admin/products/${p.id}/file" download="${p.file_name}">Tải về</a>
            <label class="btn sm" style="cursor:pointer">Thay file<input type="file" id="fileInput" hidden></label>
            <button class="btn sm danger ghost" id="removeFile">Xóa</button></div>`
        : html`<label class="dropzone" id="fileDrop"><input type="file" id="fileInput" hidden>
            <b>Kéo thả file tool/TUT vào đây</b> hoặc bấm để chọn (zip, rar, pdf, exe…)</label>`,
    );
    area.querySelector("#fileInput").addEventListener("change", (e) => upload(e.target.files[0]));
    const drop = area.querySelector("#fileDrop");
    if (drop) {
      ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => (e.preventDefault(), drop.classList.add("over"))));
      ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, () => drop.classList.remove("over")));
      drop.addEventListener("drop", (e) => (e.preventDefault(), upload(e.dataTransfer.files[0])));
    }
    area.querySelector("#removeFile")?.addEventListener("click", async () => {
      const ok = await confirmDialog({ title: "Xóa file", message: html`Xóa file <b>${p.file_name}</b>? Khách mua sau sẽ không nhận file này nữa.`, confirmText: "Xóa", danger: true });
      if (!ok) return;
      Object.assign(p, await run(api(`/products/${p.id}/file`, { method: "DELETE" }), "Đã xóa file"));
      document.dispatchEvent(new Event("catalog:changed"));
      renderFile();
    });
  };
  const upload = async (file) => {
    if (!file) return;
    if (file.size > 50 * 1024 * 1024) return toast("File vượt quá 50MB (giới hạn gửi file của bot Telegram)", "err");
    mount(area, html`<div class="file-box"><div class="file-ico">↑</div><div class="file-meta"><b>${file.name}</b>
      <div class="progress"><i id="bar"></i></div></div></div>`);
    const bar = area.querySelector("#bar");
    try {
      const saved = await uploadFile(`/products/${p.id}/file`, file, (r) => (bar.style.width = `${Math.round(r * 100)}%`));
      Object.assign(p, saved);
      toast(`Đã upload ${file.name}`);
      document.dispatchEvent(new Event("catalog:changed"));
    } catch (e) {
      toast(e.message || "Upload lỗi", "err");
    }
    renderFile();
  };
  renderFile();
  body.querySelector("#notifyBuyers")?.addEventListener("click", async () => {
    const ok = await confirmDialog({
      title: "Báo người đã mua",
      message: html`Gửi tin cho tất cả người đã mua <b>${p.name}</b> rằng có bản cập nhật. Họ tải bản mới trong 📦 Đơn hàng → 📥 Tải lại hàng.`,
      confirmText: "Gửi",
      icon: "✉",
    });
    if (!ok) return;
    const r = await run(api(`/products/${p.id}/notify-buyers`, { method: "POST", body: { text: "" } }));
    toast(`Đang báo cho ${r.queued} người đã mua`);
  });
}

const STYLES = [["", "Mặc định"], ["primary", "Xanh dương"], ["success", "Xanh lá"], ["danger", "Đỏ"]];
const isCustomEmoji = (v) => /^\d{5,32}$/.test(v || "");

/** Ô icon + màu nút dùng chung cho danh mục và sản phẩm. */
function iconFields(item) {
  return html`<label class="field"><span>Icon nút (emoji hoặc ID logo)</span><input class="input" name="icon" maxlength="32" placeholder="🎬 hoặc 5368324170671202286" value="${item?.icon || ""}"></label>
    <label class="field"><span>Màu nút</span><select class="select" name="button_style">
      ${STYLES.map(([v, l]) => html`<option value="${v}" ${(item?.button_style || "") === v ? raw("selected") : ""}>${l}</option>`)}
    </select></label>`;
}

function iconLabel(icon) {
  if (!icon) return "";
  return isCustomEmoji(icon) ? "◆ " : `${icon} `;
}

async function layoutForm() {
  const cfg = await api("/shop-layout");
  const body = openDrawer(
    "Menu bot",
    html`<p class="muted small" style="margin:0">Bố cục màn hình 🛍 Mua hàng trên Telegram. Icon logo (custom emoji) chỉ hiện khi chủ bot có Telegram Premium — lấy ID bằng lệnh <code>/emoji</code> trong bot.</p>
      <form id="layoutForm" class="form-grid">
        <label class="field"><span>Số cột danh mục</span><select class="select" name="category_columns">
          ${[1, 2, 3, 4].map((n) => html`<option value="${n}" ${cfg.category_columns === n ? raw("selected") : ""}>${n} cột</option>`)}
        </select></label>
        <label class="field"><span>Thứ tự</span><select class="select" name="order">
          <option value="categories_first" ${cfg.order !== "products_first" ? raw("selected") : ""}>Danh mục trước</option>
          <option value="products_first" ${cfg.order === "products_first" ? raw("selected") : ""}>Sản phẩm trước</option>
        </select></label>
        <label class="field"><span>Hiện tồn kho 📦</span><label class="switch"><input type="checkbox" name="show_stock" ${cfg.show_stock ? raw("checked") : ""}><span class="track"></span></label></label>
      </form>
      <section><h3 class="section-title">Xem trước</h3><div class="tg-preview" id="tgPreview"></div></section>`,
    { footer: drawerFooter({ primary: "Lưu", primaryId: "saveLayout" }) },
  );
  const form = body.querySelector("#layoutForm");
  const preview = () => {
    const columns = Number(form.category_columns.value);
    const cats = state.categories.filter((c) => c.is_active);
    const prods = state.products.filter((p) => p.is_active && (p.is_pinned || p.category_id == null));
    const btn = (label, style) => html`<span class="tg-btn ${style ? "tg-" + style : ""}">${label}</span>`;
    const catGrid = html`<div class="tg-grid" style="grid-template-columns:repeat(${columns},1fr)">${cats.map((c) => btn(iconLabel(c.icon || "📂") + c.name, c.button_style))}</div>`;
    const prodList = html`<div class="tg-grid" style="grid-template-columns:1fr">${prods.map((p) =>
      btn(`${iconLabel(p.icon)}${p.name} | ${money(p.price)}${form.show_stock.checked ? ` | 📦 ${p.delivery_type === "stock" ? p.stock : "∞"}` : ""}`, p.button_style),
    )}</div>`;
    mount(body.querySelector("#tgPreview"), form.order.value === "products_first" ? html`${prodList}${catGrid}` : html`${catGrid}${prodList}`);
  };
  form.addEventListener("change", preview);
  preview();
  body.querySelector("#saveLayout").onclick = async () => {
    await run(
      api("/shop-layout", {
        method: "PUT",
        body: { category_columns: Number(form.category_columns.value), order: form.order.value, show_stock: form.show_stock.checked },
      }),
      "Đã lưu bố cục menu",
    );
    closeDrawer();
  };
}

function draw(view) {
  const total = state.products.length;
  const pinnedCount = state.products.filter((p) => p.is_pinned).length;
  const looseCount = state.products.filter((p) => p.category_id == null).length;
  mount(
    view,
    html`<div class="catalog">
      <aside class="cat-list glass">
        <p class="tile-title" style="margin:4px 6px 10px">Danh mục</p>
        <button class="cat-item ${state.active === null ? "active" : ""}" data-cat="all"><span>Tất cả</span><span class="count">${total}</span></button>
        <button class="cat-item ${state.active === "pinned" ? "active" : ""}" data-cat="pinned"><span>📌 Đã ghim</span><span class="count">${pinnedCount}</span></button>
        <button class="cat-item ${state.active === "none" ? "active" : ""}" data-cat="none"><span>▢ Không danh mục</span><span class="count">${looseCount}</span></button>
        <hr style="border:0;border-top:1px dashed var(--border);margin:8px 4px">
        ${state.categories.map(
          (c) => html`<div style="display:flex;gap:4px;align-items:center">
            <button class="cat-item ${state.active === c.id ? "active" : ""} ${c.is_active ? "" : "off"}" data-cat="${c.id}">
              <span>${c.is_active ? "" : "◌ "}${iconLabel(c.icon)}${c.name}</span><span class="count">${c.products}</span>
            </button>
            <button class="icon-btn" style="width:32px;height:32px;flex:none" data-edit-cat="${c.id}" aria-label="Sửa ${c.name}">✎</button>
          </div>`,
        )}
        ${state.categories.length ? "" : html`<div class="empty">Chưa có danh mục</div>`}
      </aside>
      <div>
        <div class="toolbar"><input class="input search" id="prodSearch" placeholder="Tìm sản phẩm…" value="${state.q}"></div>
        <div class="products" id="products"></div>
      </div>
    </div>`,
  );
  drawProducts(view);
}

function drawProducts(view) {
  const el = view.querySelector("#products");
  if (!el) return;
  const items = state.products.filter(
    (p) =>
      (state.active === null ||
        (state.active === "pinned" && p.is_pinned) ||
        (state.active === "none" && p.category_id == null) ||
        p.category_id === state.active) &&
      (!state.q || p.name.toLowerCase().includes(state.q)),
  );
  const maxStock = Math.max(1, ...items.map((p) => p.stock + p.sold));
  mount(
    el,
    items.length
      ? html`${items.map(
          (p) => html`<article class="tile glass product-card" data-prod="${p.id}" tabindex="0" role="button" aria-label="${p.name}">
            <div class="row" style="margin:0 0 10px"><span class="tile-title">${p.category || "Không danh mục"}</span>
              <span style="display:flex;gap:6px">${p.is_pinned ? html`<span class="badge good" title="Ghim lên đầu">📌 Ghim</span>` : ""}${p.is_active ? "" : html`<span class="badge neutral">◌ Ẩn</span>`}</span></div>
            <h3>${iconLabel(p.icon)}${p.name}</h3>
            ${p.warranty_unit !== "none" ? html`<span class="mono small muted">🛡 BH ${p.warranty_label}</span>` : ""}
            <div class="price">${money(p.price)}</div>
            ${p.delivery_type === "stock"
              ? html`<div class="meter" title="${p.stock} còn / ${p.sold} đã bán"><i style="width:${(p.stock / maxStock) * 100}%"></i></div>
                <div class="row"><span class="mono small">${compact(p.stock)} còn · ${compact(p.sold)} bán</span>
                ${p.stock === 0 ? html`<span class="badge critical">✕ Hết</span>` : p.stock <= 5 ? html`<span class="badge warning">! Sắp hết</span>` : html`<span class="badge good">✓ Còn</span>`}</div>`
              : p.delivery_type === "digital"
                ? html`<div class="row"><span class="mono small">∞ · ${compact(p.sold)} bán</span><span class="badge good">📄 ${p.file_name ? "File + nội dung" : "Nội dung số"}</span></div>`
                : html`<div class="row"><span class="mono small muted">Giao tay · ${compact(p.sold)} bán</span><span class="badge neutral">✋ Manual</span></div>`}
          </article>`,
        )}`
      : html`<div class="tile glass" style="grid-column:1/-1"><div class="empty"><span class="big">∅</span>Chưa có sản phẩm. Bấm <b>+ Sản phẩm</b> để tạo.</div></div>`,
  );
  el.querySelectorAll(".product-card").forEach((c) =>
    c.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") (e.preventDefault(), c.click());
    }),
  );
  enhance(el);
}
