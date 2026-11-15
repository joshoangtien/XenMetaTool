// Blog: danh sách bài + trình soạn thảo kiểu Notion (Tiptap) + chia sẻ public/private/mật khẩu + xem trước.
import { ago, api, confirmDialog, drawerFooter, enhance, formDialog, html, mount, num, openDrawer, closeDrawer, raw, run, toast, uploadFile } from "../core.js";

export const title = "Blog";
export const eyebrow = "Bài viết · chia sẻ công khai";

const params = () => new URLSearchParams(location.hash.split("?")[1] || "");
const publicUrl = (p) => `${location.origin}/blog/${p.slug}`;

function statusBadges(p) {
  return html`${p.is_public
    ? html`<span class="badge good">● Công khai</span>`
    : html`<span class="badge neutral">◌ Riêng tư</span>`}
    ${p.has_password ? html`<span class="badge warning">🔒 Mật khẩu</span>` : ""}
    ${p.is_public && !p.is_listed ? html`<span class="badge neutral">Chỉ ai có link</span>` : ""}`;
}

export async function render(view, ctx) {
  const id = Number(params().get("id"));
  return id ? editorPage(view, ctx, id) : listPage(view, ctx);
}

// ---------------- danh sách ----------------

async function listPage(view, { actions }) {
  mount(actions, html`<button class="btn primary" id="newPost">Thêm bài viết</button>`);
  actions.querySelector("#newPost").onclick = async () => {
    const p = await run(api("/posts", { method: "POST", body: { title: "" } }));
    location.hash = `#/blog?id=${p.id}`;
  };
  let posts = await api("/posts");
  let filter = "all";

  const draw = () => {
    const shown = posts.filter((p) => (filter === "all" ? true : filter === "public" ? p.is_public : !p.is_public));
    const pub = posts.filter((p) => p.is_public).length;
    mount(
      view,
      html`<div class="bento">
        <article class="tile brut span-4 wide-md"><p class="tile-title">Bài viết</p>
          <div class="hero-value" style="font-size:clamp(2.6rem,5vw,4.4rem)">${num(posts.length)}</div>
          <div class="stat-sub">${num(pub)} công khai · ${num(posts.length - pub)} riêng tư</div></article>
        <article class="tile glass span-8" data-tilt="off">
          <div class="stat-grid">
            <div><p class="tile-title">Lượt xem</p><div class="stat-value">${num(posts.reduce((s, p) => s + p.views, 0))}</div></div>
            <div><p class="tile-title">Có mật khẩu</p><div class="stat-value">${num(posts.filter((p) => p.has_password).length)}</div></div>
            <div><p class="tile-title">Trang blog</p><div class="stat-value" style="font-size:1.1rem;margin-top:10px"><a href="/blog" target="_blank" rel="noopener">/blog ↗</a></div></div>
          </div>
        </article>
        <article class="tile glass span-12" data-tilt="off">
          <div class="toolbar">
            <div class="chips" id="filter">
              ${[["all", "Tất cả"], ["public", "● Công khai"], ["private", "◌ Riêng tư"]].map(
                ([v, l]) => html`<button class="chip ${filter === v ? "active" : ""}" data-f="${v}">${l}</button>`,
              )}
            </div>
          </div>
          ${shown.length
            ? html`<div class="post-grid">${shown.map(
                (p) => html`<a class="post-card" href="#/blog?id=${p.id}">
                  <div class="post-thumb">${p.thumb ? html`<img src="${p.thumb}" alt="" loading="lazy">` : html`<span>${(p.title || "?").trim().charAt(0).toUpperCase() || "?"}</span>`}</div>
                  <div class="post-body">
                    <div class="post-badges">${statusBadges(p)}</div>
                    <h3>${p.title || "Không có tiêu đề"}</h3>
                    <p>${p.excerpt || "Chưa có nội dung"}</p>
                    <div class="post-meta"><span>✎ ${ago(p.updated_at)}</span><span>${num(p.word_count)} chữ</span>${p.is_public ? html`<span>👁 ${num(p.views)}</span>` : ""}</div>
                  </div>
                </a>`,
              )}</div>`
            : html`<div class="empty"><span class="big">✎</span>${posts.length ? "Không có bài nào ở mục này" : "Chưa có bài viết. Bấm “Thêm bài viết” để bắt đầu."}</div>`}
        </article>
      </div>`,
    );
    enhance(view);
  };
  view.addEventListener("click", (e) => {
    const c = e.target.closest("[data-f]");
    if (!c) return;
    filter = c.dataset.f;
    draw();
  });
  draw();
}

// ---------------- trình soạn thảo ----------------

const SLASH_ITEMS = [
  { key: "text", icon: "¶", label: "Văn bản", hint: "Đoạn văn thường", words: "text paragraph van ban doan", run: (c) => c.setParagraph() },
  { key: "h1", icon: "H1", label: "Tiêu đề lớn", hint: "Mục chính", words: "h1 heading tieu de lon", run: (c) => c.setHeading({ level: 1 }) },
  { key: "h2", icon: "H2", label: "Tiêu đề vừa", hint: "Mục con", words: "h2 heading tieu de vua", run: (c) => c.setHeading({ level: 2 }) },
  { key: "h3", icon: "H3", label: "Tiêu đề nhỏ", hint: "Mục nhỏ", words: "h3 heading tieu de nho", run: (c) => c.setHeading({ level: 3 }) },
  { key: "ul", icon: "•", label: "Danh sách", hint: "Gạch đầu dòng", words: "bullet list danh sach gach", run: (c) => c.toggleBulletList() },
  { key: "ol", icon: "1.", label: "Danh sách số", hint: "Đánh số thứ tự", words: "number ordered list so thu tu", run: (c) => c.toggleOrderedList() },
  { key: "todo", icon: "☑", label: "Việc cần làm", hint: "Checklist", words: "todo task check viec can lam", run: (c) => c.toggleTaskList() },
  { key: "quote", icon: "❝", label: "Trích dẫn", hint: "Khối trích dẫn", words: "quote blockquote trich dan", run: (c) => c.toggleBlockquote() },
  { key: "code", icon: "</>", label: "Khối code", hint: "Code nhiều dòng", words: "code block ma lenh", run: (c) => c.toggleCodeBlock() },
  { key: "hr", icon: "—", label: "Đường kẻ", hint: "Ngăn cách nội dung", words: "divider hr line duong ke", run: (c) => c.setHorizontalRule() },
  { key: "image", icon: "▣", label: "Ảnh", hint: "Upload ảnh từ máy", words: "image anh hinh photo", image: true },
];

const fold = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d").toLowerCase();

async function editorPage(view, { actions }, id) {
  const T = await import("tiptap");
  let post = await api(`/posts/${id}`);
  let dirty = false;
  let saving = null;

  mount(actions, ""); // thanh công cụ nằm trong trang, dính trên cùng khi cuộn

  mount(
    view,
    html`<div class="doc-toolbar" role="toolbar" aria-label="Thao tác bài viết"><div class="doc-toolbar-inner">
      <a class="btn sm ghost" href="#/blog">Đóng</a>
      <span class="save-state" id="saveState" aria-live="polite">Đã lưu</span>
      <span class="doc-toolbar-gap"></span>
      <button class="btn sm" id="previewBtn">Xem trước</button>
      <button class="btn sm primary" id="shareBtn">Chia sẻ</button>
    </div></div>
    <div class="doc-shell">
      <div class="doc-cover" id="cover"></div>
      <div class="doc-head">
        <div class="post-badges" id="badges">${statusBadges(post)}</div>
        <textarea class="doc-title" id="title" rows="1" maxlength="200" placeholder="Không có tiêu đề" aria-label="Tiêu đề">${post.title}</textarea>
        <div class="doc-meta"><span id="wc">0 chữ</span><span>·</span><span>Gõ <kbd>/</kbd> để chèn khối, bôi đen chữ để định dạng</span></div>
      </div>
      <div class="nt-editor" id="editor"></div>
      <input type="file" id="imgPick" accept="image/png,image/jpeg,image/gif,image/webp" hidden>
    </div>
    <div class="bubble" id="bubble" role="toolbar" aria-label="Định dạng">
      <button data-cmd="bold" title="Đậm (Ctrl+B)"><b>B</b></button>
      <button data-cmd="italic" title="Nghiêng (Ctrl+I)"><i>I</i></button>
      <button data-cmd="underline" title="Gạch chân (Ctrl+U)"><u>U</u></button>
      <button data-cmd="strike" title="Gạch ngang"><s>S</s></button>
      <button data-cmd="code" title="Code">&lt;/&gt;</button>
      <button data-cmd="highlight" title="Tô sáng">▮</button>
      <span class="sep"></span>
      <button data-cmd="h1" title="Tiêu đề lớn">H1</button>
      <button data-cmd="h2" title="Tiêu đề vừa">H2</button>
      <span class="sep"></span>
      <button data-cmd="link" title="Gắn link (Ctrl+K)">↗ Link</button>
    </div>`,
  );

  const $ = (sel) => view.querySelector(sel);
  const titleEl = $("#title");
  const stateEl = view.querySelector("#saveState");
  const bubble = view.querySelector("#bubble");
  document.body.append(bubble); // ra ngoài #view (có transform) để định vị đúng

  // ---- lưu tự động ----
  const setState = (text, cls = "") => {
    stateEl.textContent = text;
    stateEl.className = `save-state ${cls}`;
  };
  async function save() {
    if (!dirty) return saving;
    dirty = false;
    setState("Đang lưu…", "busy");
    const body = { title: titleEl.value.trim(), content: editor.getJSON() };
    saving = api(`/posts/${id}`, { method: "PATCH", body })
      .then((p) => {
        post = { ...post, ...p, content: body.content };
        setState("Đã lưu", "ok");
      })
      .catch((e) => {
        dirty = true;
        setState("Lỗi lưu — thử lại", "err");
        toast(e.message || "Không lưu được", "err");
      });
    return saving;
  }
  let timer = null;
  const markDirty = () => {
    dirty = true;
    setState("Chưa lưu…", "busy");
    clearTimeout(timer);
    timer = setTimeout(save, 900);
  };
  const flush = async () => {
    clearTimeout(timer);
    await save();
    await saving;
  };

  // ---- ảnh: upload rồi chèn ----
  async function uploadImage(file) {
    if (!file) return null;
    if (!/^image\/(png|jpeg|gif|webp)$/.test(file.type)) {
      toast("Chỉ nhận ảnh PNG, JPG, GIF, WEBP", "err");
      return null;
    }
    if (file.size > 10 * 1024 * 1024) {
      toast("Ảnh tối đa 10MB", "err");
      return null;
    }
    const t = toast(`Đang tải ảnh ${file.name}…`, "info", { duration: 60000 });
    try {
      const { url } = await uploadFile("/posts/images", file);
      return url;
    } catch (e) {
      toast(e.message || "Upload ảnh lỗi", "err");
      return null;
    } finally {
      t?.close?.();
    }
  }
  async function insertImages(files, pos) {
    for (const file of files) {
      const url = await uploadImage(file);
      if (!url) continue;
      const chain = editor.chain().focus();
      (pos != null ? chain.insertContentAt(pos, { type: "image", attrs: { src: url, alt: "" } }) : chain.setImage({ src: url, alt: "" })).run();
    }
  }

  // ---- slash menu ----
  let slash = null; // { el, items, index, command }
  const closeSlash = () => {
    slash?.el.remove();
    slash = null;
  };
  const drawSlash = (props) => {
    if (!slash) {
      const el = document.createElement("div");
      el.className = "slash";
      el.setAttribute("role", "listbox");
      el.setAttribute("aria-label", "Chèn khối");
      document.body.append(el);
      slash = { el, index: 0 };
      el.addEventListener("mousedown", (e) => e.preventDefault());
      el.addEventListener("click", (e) => {
        const b = e.target.closest("[data-i]");
        if (b) pickSlash(Number(b.dataset.i));
      });
    }
    slash.items = props.items;
    slash.command = props.command;
    slash.index = Math.min(slash.index, Math.max(0, props.items.length - 1));
    mount(
      slash.el,
      props.items.length
        ? html`<div class="slash-head">Chèn khối</div>${props.items.map(
            (it, i) => html`<button type="button" role="option" class="slash-item ${i === slash.index ? "active" : ""}" aria-selected="${i === slash.index}" data-i="${i}">
              <span class="ic">${it.icon}</span><span><b>${it.label}</b><small>${it.hint}</small></span></button>`,
          )}`
        : html`<div class="slash-empty">Không có khối phù hợp</div>`,
    );
    const rect = props.clientRect?.();
    if (rect) {
      const h = slash.el.offsetHeight;
      const below = rect.bottom + 8;
      const top = below + h > innerHeight - 8 ? Math.max(8, rect.top - h - 8) : below;
      slash.el.style.top = `${top}px`;
      slash.el.style.left = `${Math.min(rect.left, innerWidth - slash.el.offsetWidth - 8)}px`;
    }
    slash.el.querySelector(".slash-item.active")?.scrollIntoView({ block: "nearest" });
  };
  const pickSlash = (i) => {
    const item = slash?.items[i];
    if (item) slash.command(item);
  };

  const SlashCommand = T.Extension.create({
    name: "slashCommand",
    addProseMirrorPlugins() {
      return [
        T.Suggestion({
          editor: this.editor,
          char: "/",
          allowSpaces: true, // "/tieu de vua" (tên khối tiếng Việt có dấu cách)
          pluginKey: new T.PluginKey("slash"),
          startOfLine: false,
          allow: ({ state, range }) => !state.doc.resolve(range.from).parent.type.spec.code,
          items: ({ query }) => {
            const q = fold(query.trim());
            if (!q) return SLASH_ITEMS;
            // ưu tiên khớp đầu tên ("anh" -> Ảnh trước "Danh sách")
            const score = (it) => {
              const label = fold(it.label);
              if (label.startsWith(q)) return 0;
              if (label.split(" ").some((w) => w.startsWith(q))) return 1;
              if (it.words.split(" ").some((w) => w.startsWith(q))) return 2;
              return label.includes(q) || it.words.includes(q) ? 3 : 9;
            };
            return SLASH_ITEMS.map((it) => [score(it), it])
              .filter(([s]) => s < 9)
              .sort((a, b) => a[0] - b[0])
              .map(([, it]) => it);
          },
          command: ({ editor: ed, range, props: item }) => {
            const chain = ed.chain().focus().deleteRange(range);
            if (item.image) {
              chain.run();
              $("#imgPick").click();
              return;
            }
            item.run(chain).run();
          },
          render: () => ({
            onStart: drawSlash,
            onUpdate: (props) => {
              // gõ tiếp chữ thường sau "/" mà không khớp khối nào -> ẩn menu
              if (!props.items.length && /\s/.test(props.query)) return closeSlash();
              drawSlash(props);
            },
            onKeyDown: ({ event }) => {
              if (!slash) return false;
              const n = slash.items.length;
              if (event.key === "ArrowDown" && n) {
                slash.index = (slash.index + 1) % n;
                drawSlash({ items: slash.items, command: slash.command });
                return true;
              }
              if (event.key === "ArrowUp" && n) {
                slash.index = (slash.index - 1 + n) % n;
                drawSlash({ items: slash.items, command: slash.command });
                return true;
              }
              if (event.key === "Enter" || event.key === "Tab") {
                if (!n) return false;
                pickSlash(slash.index);
                return true;
              }
              if (event.key === "Escape") {
                closeSlash();
                return true;
              }
              return false;
            },
            onExit: closeSlash,
          }),
        }),
      ];
    },
  });

  // ---- editor ----
  const editor = new T.Editor({
    element: $("#editor"),
    content: post.content,
    extensions: [
      T.StarterKit.configure({
        heading: { levels: [1, 2, 3] },
        link: { openOnClick: false, autolink: true, defaultProtocol: "https", HTMLAttributes: { rel: "noopener noreferrer nofollow", target: "_blank" } },
      }),
      T.Image.configure({ inline: false, allowBase64: false }),
      T.TaskList,
      T.TaskItem.configure({ nested: true }),
      T.Highlight,
      T.Placeholder.configure({
        placeholder: ({ node, pos }) =>
          node.type.name === "heading" ? `Tiêu đề ${node.attrs.level}` : pos === 0 ? "Bắt đầu viết… gõ “/” để chèn tiêu đề, danh sách, ảnh…" : "Gõ “/” để chèn khối",
      }),
      T.BubbleMenu.configure({
        element: bubble,
        appendTo: () => document.body,
        options: { strategy: "fixed", placement: "top", offset: 10, flip: true, shift: { padding: 8 } },
        shouldShow: ({ editor: ed, view: v, state }) =>
          v.hasFocus() && !state.selection.empty && !ed.isActive("image") && !ed.isActive("codeBlock"),
      }),
      SlashCommand,
    ],
    editorProps: {
      attributes: { class: "nt-prose", spellcheck: "true", "aria-label": "Nội dung bài viết" },
      handlePaste: (_view, event) => {
        const files = [...(event.clipboardData?.files || [])].filter((f) => f.type.startsWith("image/"));
        if (!files.length) return false;
        insertImages(files);
        return true;
      },
      handleDrop: (pmView, event, _slice, moved) => {
        if (moved) return false;
        const files = [...(event.dataTransfer?.files || [])].filter((f) => f.type.startsWith("image/"));
        if (!files.length) return false;
        event.preventDefault();
        const pos = pmView.posAtCoords({ left: event.clientX, top: event.clientY })?.pos;
        insertImages(files, pos);
        return true;
      },
    },
    onUpdate: () => {
      markDirty();
      updateCount();
    },
    onSelectionUpdate: () => syncBubble(),
    onTransaction: () => syncBubble(),
  });

  // focus đồng bộ (commands.focus của Tiptap chạy trễ 1 frame -> phím gõ nhanh bị lọt vào ô tiêu đề)
  const focusBody = () => {
    editor.view.focus();
    editor.commands.setTextSelection(1);
  };

  const updateCount = () => {
    const words = editor.getText().split(/\s+/).filter(Boolean).length;
    $("#wc").textContent = `${num(words)} chữ · ~${Math.max(1, Math.round(words / 220))} phút đọc`;
  };
  updateCount();

  // ---- bubble menu ----
  const isActive = {
    bold: () => editor.isActive("bold"),
    italic: () => editor.isActive("italic"),
    underline: () => editor.isActive("underline"),
    strike: () => editor.isActive("strike"),
    code: () => editor.isActive("code"),
    highlight: () => editor.isActive("highlight"),
    h1: () => editor.isActive("heading", { level: 1 }),
    h2: () => editor.isActive("heading", { level: 2 }),
    link: () => editor.isActive("link"),
  };
  function syncBubble() {
    bubble.querySelectorAll("[data-cmd]").forEach((b) => b.classList.toggle("on", isActive[b.dataset.cmd]?.() || false));
  }
  async function editLink() {
    const prev = editor.getAttributes("link").href || "";
    const values = await formDialog({
      title: prev ? "Sửa link" : "Gắn link",
      fields: [{ name: "href", label: "Địa chỉ (URL)", value: prev, placeholder: "https://…", hint: "Để trống để gỡ link" }],
      confirmText: "Lưu",
      icon: "↗",
    });
    if (!values) return editor.commands.focus();
    const href = (values.href || "").trim();
    const chain = editor.chain().focus().extendMarkRange("link");
    if (!href) return chain.unsetLink().run();
    if (/^\s*javascript:/i.test(href)) return toast("Link không hợp lệ", "err");
    chain.setLink({ href: /^(https?:|mailto:|tel:|\/|#)/i.test(href) ? href : `https://${href}` }).run();
  }
  bubble.addEventListener("mousedown", (e) => e.preventDefault()); // giữ vùng chọn
  bubble.addEventListener("click", (e) => {
    const b = e.target.closest("[data-cmd]");
    if (!b) return;
    const c = editor.chain().focus();
    ({
      bold: () => c.toggleBold().run(),
      italic: () => c.toggleItalic().run(),
      underline: () => c.toggleUnderline().run(),
      strike: () => c.toggleStrike().run(),
      code: () => c.toggleCode().run(),
      highlight: () => c.toggleHighlight().run(),
      h1: () => c.toggleHeading({ level: 1 }).run(),
      h2: () => c.toggleHeading({ level: 2 }).run(),
      link: () => editLink(),
    })[b.dataset.cmd]?.();
    syncBubble();
  });

  // ---- tiêu đề ----
  const growTitle = () => {
    titleEl.style.height = "auto";
    titleEl.style.height = `${titleEl.scrollHeight}px`;
  };
  growTitle();
  titleEl.addEventListener("input", () => {
    growTitle();
    markDirty();
  });
  titleEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || (e.key === "ArrowDown" && titleEl.selectionStart === titleEl.value.length)) {
      e.preventDefault();
      focusBody();
    }
  });
  if (!post.title) setTimeout(() => titleEl.focus(), 50);

  // ---- ảnh bìa ----
  const coverEl = $("#cover");
  const drawCover = () => {
    mount(
      coverEl,
      post.cover_url
        ? html`<div class="cover-img"><img src="${post.cover_url}" alt="Ảnh bìa">
            <div class="cover-actions"><label class="btn sm">Đổi ảnh<input type="file" accept="image/*" data-cover hidden></label>
            <button class="btn sm danger ghost" data-cover-remove>Xóa</button></div></div>`
        : html`<label class="cover-add">＋ Thêm ảnh bìa<input type="file" accept="image/*" data-cover hidden></label>`,
    );
  };
  drawCover();
  coverEl.addEventListener("change", async (e) => {
    if (!e.target.matches("[data-cover]")) return;
    const url = await uploadImage(e.target.files[0]);
    if (!url) return;
    post = { ...post, ...(await run(api(`/posts/${id}`, { method: "PATCH", body: { cover_url: url } }), "Đã đặt ảnh bìa")) };
    drawCover();
  });
  coverEl.addEventListener("click", async (e) => {
    if (!e.target.closest("[data-cover-remove]")) return;
    post = { ...post, ...(await run(api(`/posts/${id}`, { method: "PATCH", body: { cover_url: null } }), "Đã gỡ ảnh bìa")) };
    drawCover();
  });
  $("#imgPick").addEventListener("change", (e) => {
    insertImages([...e.target.files]);
    e.target.value = "";
  });

  // ---- phím tắt ----
  const onKey = (e) => {
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key.toLowerCase() === "s") {
      e.preventDefault();
      dirty = true;
      flush().then(() => toast("Đã lưu", "ok"));
    } else if (mod && e.key.toLowerCase() === "k" && editor.isFocused) {
      e.preventDefault();
      editLink();
    }
  };
  document.addEventListener("keydown", onKey);
  const onBeforeUnload = (e) => {
    if (dirty) {
      save();
      e.preventDefault(); // trình duyệt hỏi lại trước khi đóng tab khi còn thay đổi chưa lưu
    }
  };
  window.addEventListener("beforeunload", onBeforeUnload);

  // ---- xem trước ----
  view.querySelector("#previewBtn").onclick = async () => {
    await flush();
    openPreview(id, post);
  };

  // ---- chia sẻ ----
  const refreshBadges = () => mount($("#badges"), statusBadges(post));
  view.querySelector("#shareBtn").onclick = async () => {
    await flush();
    sharePanel(post, async (patch, okMsg) => {
      post = { ...post, ...(await run(api(`/posts/${id}`, { method: "PATCH", body: patch }), okMsg)) };
      refreshBadges();
      return post;
    });
  };

  return () => {
    document.removeEventListener("keydown", onKey);
    window.removeEventListener("beforeunload", onBeforeUnload);
    closeSlash();
    if (dirty) {
      clearTimeout(timer);
      save();
    }
    editor.destroy();
    bubble.remove();
  };
}

// ---------------- panel chia sẻ ----------------

function sharePanel(post, doPatch) {
  // luôn giữ bản mới nhất sau mỗi lần lưu (hint mật khẩu, link, slug hiển thị đúng)
  const patch = async (data, msg) => (post = await doPatch(data, msg));
  const body = openDrawer(
    "Chia sẻ",
    html`<section class="share">
      <div class="vis-options" role="radiogroup" aria-label="Ai được xem">
        <label class="vis-card"><input type="radio" name="vis" value="private" ${post.is_public ? "" : raw("checked")}>
          <span class="vis-ico">◌</span><span><b>Riêng tư</b><small>Chỉ admin xem được (qua Xem trước). Người ngoài mở link sẽ thấy 404.</small></span></label>
        <label class="vis-card"><input type="radio" name="vis" value="public" ${post.is_public ? raw("checked") : ""}>
          <span class="vis-ico">●</span><span><b>Công khai</b><small>Ai có link đều xem được. Có thể đặt thêm mật khẩu.</small></span></label>
      </div>

      <div class="share-link" id="linkBox">
        <span class="mono small" id="linkText"></span>
        <div class="share-link-actions"><button class="btn sm" id="copyLink">Sao chép</button><a class="btn sm ghost" id="openLink" target="_blank" rel="noopener">Mở</a></div>
      </div>

      <div class="share-row">
        <div><b>🔒 Mật khẩu</b><p class="muted small" id="pwHint"></p></div>
        <div class="share-row-actions" id="pwActions"></div>
      </div>
      <div class="share-row">
        <div><b>Hiện trong trang /blog</b><p class="muted small">Tắt = bài không nằm trong danh sách, chỉ ai có link mới vào được.</p></div>
        <label class="switch"><input type="checkbox" id="listed" ${post.is_listed ? raw("checked") : ""}><span class="track"></span></label>
      </div>

      <form id="metaForm" class="form-grid" style="grid-template-columns:1fr">
        <label class="field"><span>Đường dẫn</span>
          <div class="slug-input"><span class="mono small muted">/blog/</span><input class="input" name="slug" value="${post.slug}" maxlength="120" autocomplete="off" spellcheck="false"></div></label>
        <label class="field"><span>Mô tả ngắn (hiện khi chia sẻ link, để trống = lấy đoạn đầu bài)</span>
          <textarea class="textarea" name="summary" maxlength="300" rows="3" placeholder="${post.excerpt || ""}">${post.summary}</textarea></label>
      </form>
    </section>`,
    { footer: drawerFooter({ remove: { id: "deletePost" }, primary: "Lưu", primaryId: "saveMeta" }) },
  );
  enhance(body);

  const draw = () => {
    const url = publicUrl(post);
    body.querySelector("#linkText").textContent = url.replace(/^https?:\/\//, "");
    body.querySelector("#openLink").href = url;
    body.querySelector("#linkBox").classList.toggle("off", !post.is_public);
    body.querySelector("#pwHint").textContent = post.has_password
      ? "Đã đặt. Người xem phải nhập mật khẩu mới đọc được."
      : "Chưa đặt. Ai có link là đọc được ngay.";
    mount(
      body.querySelector("#pwActions"),
      post.has_password
        ? html`<button class="btn sm" data-pw="set">Đổi</button><button class="btn sm danger ghost" data-pw="remove">Xóa</button>`
        : html`<button class="btn sm" data-pw="set">Đặt</button>`,
    );
  };
  draw();

  body.querySelector(".vis-options").addEventListener("change", async (e) => {
    const toPublic = e.target.value === "public";
    await patch({ is_public: toPublic }, toPublic ? "Đã công khai — gửi link cho mọi người được rồi" : "Đã chuyển về riêng tư");
    draw();
  });
  body.querySelector("#listed").addEventListener("change", async (e) => {
    await patch({ is_listed: e.target.checked }, e.target.checked ? "Đã hiện trong /blog" : "Đã ẩn khỏi /blog");
  });
  body.querySelector("#pwActions").addEventListener("click", async (e) => {
    const b = e.target.closest("[data-pw]");
    if (!b) return;
    if (b.dataset.pw === "remove") {
      const ok = await confirmDialog({ title: "Xóa mật khẩu", message: "Ai có link sẽ đọc được bài ngay, không cần mật khẩu.", confirmText: "Xóa", danger: true });
      if (!ok) return;
      await patch({ password: null }, "Đã gỡ mật khẩu");
      return draw();
    }
    const values = await formDialog({
      title: post.has_password ? "Đổi mật khẩu" : "Đặt mật khẩu",
      message: post.has_password ? "Người đã mở khóa trước đó sẽ phải nhập mật khẩu mới." : "Người xem phải nhập đúng mật khẩu mới đọc được bài.",
      fields: [{ name: "password", label: "Mật khẩu (4–128 ký tự)", required: true, minlength: 4, maxlength: 128, placeholder: "vd: vip2026" }],
      confirmText: "Lưu",
      icon: "🔒",
    });
    if (!values) return;
    await patch({ password: values.password }, "Đã đặt mật khẩu");
    draw();
  });
  body.querySelector("#copyLink").onclick = async () => {
    try {
      await navigator.clipboard.writeText(publicUrl(post));
      toast(post.is_public ? "Đã sao chép link" : "Đã sao chép — nhớ chuyển sang Công khai để người khác xem được", post.is_public ? "ok" : "warn");
    } catch {
      toast("Không sao chép được, hãy bôi đen link để copy", "err");
    }
  };
  const saveMeta = async (e) => {
    e?.preventDefault();
    const f = body.querySelector("#metaForm");
    await patch({ slug: f.slug.value, summary: f.summary.value }, "Đã lưu");
    f.slug.value = post.slug;
    draw();
  };
  body.querySelector("#metaForm").addEventListener("submit", saveMeta);
  body.querySelector("#saveMeta").onclick = saveMeta;
  body.querySelector("#deletePost").onclick = async () => {
    const ok = await confirmDialog({
      title: "Xóa bài viết",
      message: html`Xóa vĩnh viễn <b>${post.title || "bài viết này"}</b>? Link chia sẻ sẽ không còn mở được.`,
      confirmText: "Xóa",
      danger: true,
    });
    if (!ok) return;
    await run(api(`/posts/${post.id}`, { method: "DELETE" }), "Đã xóa bài viết");
    closeDrawer();
    location.hash = "#/blog";
  };
}

// ---------------- xem trước ----------------

function openPreview(id, post) {
  const prevFocus = document.activeElement;
  const root = document.createElement("div");
  root.className = "preview-modal";
  root.setAttribute("role", "dialog");
  root.setAttribute("aria-modal", "true");
  root.setAttribute("aria-label", "Xem trước bài viết");
  root.innerHTML = html`<div class="preview-bar">
      <div class="chips" role="group" aria-label="Kích thước">
        <button class="chip active" data-w="100%">Máy tính</button>
        <button class="chip" data-w="390px">Điện thoại</button>
      </div>
      <span class="muted small preview-note">${post.is_public ? "Đang công khai" : "Riêng tư — chỉ admin thấy"}${post.has_password ? " · có mật khẩu (người xem sẽ được hỏi)" : ""}</span>
      <div class="preview-actions">
        <a class="btn sm ghost" href="/admin/blog/preview/${id}" target="_blank" rel="noopener">Mở tab mới</a>
        <button class="btn sm" data-close-preview>Đóng</button>
      </div>
    </div>
    <div class="preview-stage"><iframe title="Xem trước" src="/admin/blog/preview/${id}?t=${Date.now()}"></iframe></div>`.value;
  document.body.append(root);
  requestAnimationFrame(() => root.classList.add("open"));
  const frame = root.querySelector("iframe");
  const close = () => {
    document.removeEventListener("keydown", onKey, true);
    root.classList.remove("open");
    setTimeout(() => root.remove(), 200);
    prevFocus?.focus?.();
  };
  const onKey = (e) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopImmediatePropagation();
      close();
    }
  };
  document.addEventListener("keydown", onKey, true);
  root.addEventListener("click", (e) => {
    if (e.target.closest("[data-close-preview]")) return close();
    const c = e.target.closest("[data-w]");
    if (!c) return;
    root.querySelectorAll("[data-w]").forEach((x) => x.classList.toggle("active", x === c));
    frame.style.width = c.dataset.w;
    root.querySelector(".preview-stage").classList.toggle("phone", c.dataset.w !== "100%");
  });
  root.querySelector("[data-close-preview]").focus();
}
