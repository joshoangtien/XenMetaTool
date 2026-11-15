import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { EditorContent, useEditor, type Editor } from '@tiptap/react'
import { BubbleMenu } from '@tiptap/react/menus'
import StarterKit from '@tiptap/starter-kit'
import Image from '@tiptap/extension-image'
import Highlight from '@tiptap/extension-highlight'
import { TaskItem, TaskList } from '@tiptap/extension-list'
import { Placeholder } from '@tiptap/extensions'
import type { SuggestionProps } from '@tiptap/suggestion'
import { ArrowLeft, Bold, Code, Eye, Highlighter, ImagePlus, Italic, Link2, Share2, Strikethrough, Trash2, Underline } from 'lucide-react'
import { describeError } from '@/core/i18n/errors'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { num, shopApi, shopKeys, usePrompt, type PostFull } from '@/modules/shop'
import { cn } from '@/shared/lib/utils'
import { filterItems, SlashBridge, slashCommand, type BlockKey, type SlashItem } from './slash'
import { PostBadges } from './badges'
import { PreviewPanel } from './preview'
import { SharePanel } from './share'
import './editor.css'

const IMAGE_TYPES = /^image\/(png|jpeg|gif|webp)$/
const MAX_IMAGE = 10 * 1024 * 1024

type SaveState = 'saved' | 'saving' | 'unsaved' | 'error'
type SlashState = { items: SlashItem[]; index: number; rect: DOMRect | null; command: (item: SlashItem) => void } | null

function SlashMenu({ state, onPick }: { state: NonNullable<SlashState>; onPick: (i: number) => void }) {
  const { t } = useTranslation()
  const ref = useRef<HTMLDivElement>(null)
  const [pos, setPos] = useState<CSSProperties>({ visibility: 'hidden' })
  useEffect(() => {
    const el = ref.current
    const r = state.rect
    if (!el || !r) return
    const h = el.offsetHeight
    const below = r.bottom + 8
    const top = below + h > innerHeight - 8 ? Math.max(8, r.top - h - 8) : below
    setPos({ top, left: Math.max(8, Math.min(r.left, innerWidth - el.offsetWidth - 8)) })
    el.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' })
  }, [state])
  return (
    <div
      ref={ref}
      role="listbox"
      tabIndex={-1}
      aria-label={t('shop.blog.insertBlock')}
      className="fixed z-[130] max-h-[min(340px,60vh)] w-72 overflow-x-hidden overflow-y-auto rounded-xl border bg-popover p-1.5 text-popover-foreground shadow-lg"
      style={pos}
      onMouseDown={(e) => e.preventDefault()}
    >
      {state.items.length ? (
        <>
          <div className="px-2 pt-1 pb-1.5 text-[11px] font-medium tracking-wider text-muted-foreground uppercase">{t('shop.blog.insertBlock')}</div>
          {state.items.map((it, i) => (
            <button
              key={it.key}
              type="button"
              role="option"
              aria-selected={i === state.index}
              className={cn('flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-left', i === state.index ? 'bg-accent text-accent-foreground' : 'hover:bg-muted')}
              onClick={() => onPick(i)}
            >
              <span className={cn('grid size-9 shrink-0 place-items-center rounded-lg border bg-muted font-mono text-xs font-semibold', i === state.index && 'border-primary bg-primary text-primary-foreground')}>{it.icon}</span>
              <span className="min-w-0">
                <span className="block text-sm font-medium">{t(`shop.blog.blocks.${it.key}.label`)}</span>
                <span className="block text-xs text-muted-foreground">{t(`shop.blog.blocks.${it.key}.hint`)}</span>
              </span>
            </button>
          ))}
        </>
      ) : (
        <div className="px-3 py-2.5 text-sm text-muted-foreground">{t('shop.blog.noBlock')}</div>
      )}
    </div>
  )
}

function Bubble({ editor, onLink }: { editor: Editor; onLink: () => void }) {
  const { t } = useTranslation()
  const btn = (key: string, active: boolean, run: () => void, icon: React.ReactNode) => (
    <button
      key={key}
      type="button"
      title={t(`shop.blog.fmt.${key}` as 'shop.blog.fmt.bold')}
      aria-label={t(`shop.blog.fmt.${key}` as 'shop.blog.fmt.bold')}
      aria-pressed={active}
      onMouseDown={(e) => e.preventDefault()}
      onClick={run}
      className={cn('grid h-8 min-w-8 place-items-center rounded-md px-1.5 text-sm', active ? 'bg-primary text-primary-foreground' : 'hover:bg-muted')}
    >
      {icon}
    </button>
  )
  const c = () => editor.chain().focus()
  return (
    <BubbleMenu
      editor={editor}
      options={{ strategy: 'fixed', placement: 'top', offset: 10, flip: true, shift: { padding: 8 } }}
      shouldShow={({ editor: ed, view, state }) => view.hasFocus() && !state.selection.empty && !ed.isActive('image') && !ed.isActive('codeBlock')}
      className="z-50 flex w-max max-w-[calc(100vw-16px)] flex-wrap items-center gap-0.5 rounded-xl border bg-popover p-1 shadow-lg"
    >
      {btn('bold', editor.isActive('bold'), () => c().toggleBold().run(), <Bold className="size-4" />)}
      {btn('italic', editor.isActive('italic'), () => c().toggleItalic().run(), <Italic className="size-4" />)}
      {btn('underline', editor.isActive('underline'), () => c().toggleUnderline().run(), <Underline className="size-4" />)}
      {btn('strike', editor.isActive('strike'), () => c().toggleStrike().run(), <Strikethrough className="size-4" />)}
      {btn('code', editor.isActive('code'), () => c().toggleCode().run(), <Code className="size-4" />)}
      {btn('highlight', editor.isActive('highlight'), () => c().toggleHighlight().run(), <Highlighter className="size-4" />)}
      <span className="mx-0.5 h-5 w-px bg-border" />
      {btn('h1', editor.isActive('heading', { level: 1 }), () => c().toggleHeading({ level: 1 }).run(), <span className="text-xs font-bold">H1</span>)}
      {btn('h2', editor.isActive('heading', { level: 2 }), () => c().toggleHeading({ level: 2 }).run(), <span className="text-xs font-bold">H2</span>)}
      <span className="mx-0.5 h-5 w-px bg-border" />
      {btn('link', editor.isActive('link'), onLink, <Link2 className="size-4" />)}
    </BubbleMenu>
  )
}

function Editing({ initial }: { initial: PostFull }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const id = initial.id
  const [post, setPost] = useState(initial)
  const [title, setTitle] = useState(initial.title)
  const [state, setState] = useState<SaveState>('saved')
  const [words, setWords] = useState(0)
  const [slash, setSlash] = useState<SlashState>(null)
  const [panel, setPanel] = useState<'share' | 'preview' | null>(null)
  const [prompt, promptUi] = usePrompt()
  const titleRef = useRef<HTMLTextAreaElement>(null)
  const imgPick = useRef<HTMLInputElement>(null)
  const dirty = useRef(false)
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const saving = useRef<Promise<unknown> | null>(null)
  const titleVal = useRef(initial.title)
  const editorRef = useRef<Editor | null>(null)
  const slashRef = useRef<SlashState>(null)

  // ---- lưu tự động ----
  const save = useCallback(async () => {
    const ed = editorRef.current
    if (!dirty.current || !ed) return saving.current
    dirty.current = false
    setState('saving')
    const body = { title: titleVal.current.trim(), content: ed.getJSON() }
    saving.current = shopApi
      .updatePost(id, body)
      .then((p) => {
        setPost((o) => ({ ...o, ...p, content: body.content }))
        setState((s) => (dirty.current ? s : 'saved'))
        void qc.invalidateQueries({ queryKey: shopKeys.posts })
      })
      .catch((e: unknown) => {
        dirty.current = true
        setState('error')
        toast.error(t('common.error'), { description: describeError(e) })
      })
    return saving.current
  }, [id, qc, t])
  const markDirty = useCallback(() => {
    dirty.current = true
    setState('unsaved')
    clearTimeout(timer.current)
    timer.current = setTimeout(() => void save(), 900)
  }, [save])
  const flush = useCallback(async () => {
    clearTimeout(timer.current)
    await save()
    await saving.current
  }, [save])

  // ---- ảnh ----
  const uploadImage = useCallback(
    async (file: File) => {
      if (!IMAGE_TYPES.test(file.type)) return void toast.error(t('shop.blog.imageType'))
      if (file.size > MAX_IMAGE) return void toast.error(t('shop.blog.imageSize'))
      const tid = toast.loading(t('shop.blog.imageUploading', { name: file.name }))
      try {
        return (await shopApi.uploadImage(file)).url
      } catch (e) {
        toast.error(t('common.error'), { description: describeError(e) })
      } finally {
        toast.dismiss(tid)
      }
    },
    [t],
  )
  const insertImages = useCallback(
    async (files: File[], pos?: number) => {
      for (const f of files) {
        const url = await uploadImage(f)
        const ed = editorRef.current
        if (!url || !ed) continue
        const chain = ed.chain().focus()
        ;(pos != null ? chain.insertContentAt(pos, { type: 'image', attrs: { src: url, alt: '' } }) : chain.setImage({ src: url, alt: '' })).run()
      }
    },
    [uploadImage],
  )

  // ---- menu "/" ----
  const label = useCallback((k: BlockKey) => t(`shop.blog.blocks.${k}.label`), [t])
  const [bridge] = useState(() => new SlashBridge())
  const show = useCallback((s: SlashState) => {
    slashRef.current = s
    setSlash(s)
  }, [])
  useLayoutEffect(() => {
    bridge.set({
    items: (q) => filterItems(q, label),
    onOpen: (p: SuggestionProps<SlashItem, SlashItem>) => show({ items: p.items, index: 0, rect: p.clientRect?.() ?? null, command: p.command }),
    onUpdate: (p) => {
      // gõ tiếp chữ thường sau "/" mà không khớp khối nào -> ẩn menu
      if (!p.items.length && /\s/.test(p.query)) return show(null)
      const prev = slashRef.current
      show({ items: p.items, index: Math.min(prev?.index ?? 0, Math.max(0, p.items.length - 1)), rect: p.clientRect?.() ?? null, command: p.command })
    },
    onKeyDown: ({ event }) => {
      const s = slashRef.current
      if (!s) return false
      const n = s.items.length
      if (event.key === 'ArrowDown' && n) return show({ ...s, index: (s.index + 1) % n }), true
      if (event.key === 'ArrowUp' && n) return show({ ...s, index: (s.index - 1 + n) % n }), true
      if ((event.key === 'Enter' || event.key === 'Tab') && n) return s.command(s.items[s.index]), true
      if (event.key === 'Escape') return show(null), true
      return false
    },
    onClose: () => show(null),
    onPick: (ed, range, item) => {
      const chain = ed.chain().focus().deleteRange(range)
      if (!item.run) {
        chain.run()
        imgPick.current?.click()
        return
      }
      item.run(chain).run()
    },
    })
  })
  const extensions = useMemo(
    () => [
      StarterKit.configure({
        heading: { levels: [1, 2, 3] },
        link: { openOnClick: false, autolink: true, defaultProtocol: 'https', HTMLAttributes: { rel: 'noopener noreferrer nofollow', target: '_blank' } },
      }),
      Image.configure({ inline: false, allowBase64: false }),
      TaskList,
      TaskItem.configure({ nested: true }),
      Highlight,
      Placeholder.configure({
        placeholder: ({ node, pos }) =>
          node.type.name === 'heading' ? t('shop.blog.placeholderHeading', { level: node.attrs.level }) : pos === 0 ? t('shop.blog.placeholderFirst') : t('shop.blog.placeholder'),
      }),
      slashCommand(bridge),
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps -- tạo 1 lần cho mỗi editor
    [],
  )
  const countWords = (ed: Editor) => setWords(ed.getText().split(/\s+/).filter(Boolean).length)

  const editor = useEditor({
    extensions,
    content: initial.content,
    immediatelyRender: true,
    editorProps: {
      attributes: { class: 'nt-prose', spellcheck: 'true', 'aria-label': t('shop.blog.posts') },
      handlePaste: (_v, event) => {
        const files = [...(event.clipboardData?.files ?? [])].filter((f) => f.type.startsWith('image/'))
        if (!files.length) return false
        void insertImages(files)
        return true
      },
      handleDrop: (v, event, _slice, moved) => {
        if (moved) return false
        const files = [...(event.dataTransfer?.files ?? [])].filter((f) => f.type.startsWith('image/'))
        if (!files.length) return false
        event.preventDefault()
        void insertImages(files, v.posAtCoords({ left: event.clientX, top: event.clientY })?.pos)
        return true
      },
    },
    onCreate: ({ editor: ed }) => countWords(ed),
    onUpdate: ({ editor: ed }) => {
      editorRef.current = ed
      markDirty()
      countWords(ed)
    },
  })
  // StrictMode/HMR có thể tạo editor 2 lần: luôn trỏ ref vào instance đang hiển thị
  useEffect(() => {
    editorRef.current = editor
  }, [editor])

  // ---- link ----
  const editLink = useCallback(async () => {
    const ed = editorRef.current
    if (!ed) return
    const prev = (ed.getAttributes('link').href as string | undefined) ?? ''
    const v = await prompt({
      title: prev ? t('shop.blog.linkEdit') : t('shop.blog.linkTitle'),
      fields: [{ name: 'href', label: t('shop.blog.linkUrl'), value: prev, placeholder: 'https://…', hint: t('shop.blog.linkHint') }],
      confirmText: t('shop.common.save'),
    })
    if (!v) return void ed.commands.focus()
    const href = v.href.trim()
    const chain = ed.chain().focus().extendMarkRange('link')
    if (!href) return void chain.unsetLink().run()
    if (/^\s*javascript:/i.test(href)) return void toast.error(t('shop.blog.badLink'))
    chain.setLink({ href: /^(https?:|mailto:|tel:|\/|#)/i.test(href) ? href : `https://${href}` }).run()
  }, [prompt, t])

  // ---- phím tắt, rời trang ----
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.ctrlKey || e.metaKey
      if (mod && e.key.toLowerCase() === 's') {
        e.preventDefault()
        dirty.current = true
        void flush().then(() => toast.success(t('shop.blog.saved')))
      } else if (mod && e.key.toLowerCase() === 'k' && editorRef.current?.isFocused) {
        e.preventDefault()
        void editLink()
      }
    }
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      if (dirty.current) {
        void save()
        e.preventDefault()
      }
    }
    document.addEventListener('keydown', onKey)
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => {
      document.removeEventListener('keydown', onKey)
      window.removeEventListener('beforeunload', onBeforeUnload)
      clearTimeout(timer.current)
      if (dirty.current) void save() // rời trang khi còn thay đổi: lưu nốt
    }
  }, [editLink, flush, save, t])

  // ---- tiêu đề tự giãn ----
  useEffect(() => {
    const el = titleRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight}px`
  }, [title])
  useEffect(() => {
    if (!initial.title) setTimeout(() => titleRef.current?.focus(), 50)
  }, [initial.title])

  const patch = async (b: Record<string, unknown>, okMsg?: string) => {
    try {
      const p = await shopApi.updatePost(id, b)
      setPost((o) => ({ ...o, ...p }))
      void qc.invalidateQueries({ queryKey: shopKeys.posts })
      if (okMsg) toast.success(okMsg)
      return p
    } catch (e) {
      toast.error(t('common.error'), { description: describeError(e) })
      throw e
    }
  }
  const setCover = async (file?: File) => {
    if (!file) return
    const url = await uploadImage(file)
    if (url) await patch({ cover_url: url }, t('shop.blog.coverSet')).catch(() => {})
  }
  const stateLabel = { saved: t('shop.blog.saved'), saving: t('shop.blog.saving'), unsaved: t('shop.blog.unsaved'), error: t('shop.blog.saveError') }[state]

  return (
    <div className="-mt-2">
      {/* thanh thao tác dính trên cùng khi cuộn */}
      <div className="sticky top-0 z-20 -mx-4 mb-4 border-b bg-background/85 px-4 py-2 backdrop-blur sm:-mx-6 sm:px-6 lg:-mx-8 lg:px-8">
        <div className="mx-auto flex max-w-3xl items-center gap-2">
          <Button variant="ghost" size="sm" onClick={() => void flush().then(() => navigate('/shop/blog'))}>
            <ArrowLeft /> {t('shop.blog.back')}
          </Button>
          <span className={cn('text-xs', state === 'error' ? 'text-destructive' : 'text-muted-foreground')} aria-live="polite">
            {stateLabel}
          </span>
          <span className="flex-1" />
          <Button variant="outline" size="sm" onClick={() => void flush().then(() => setPanel('preview'))}>
            <Eye /> {t('shop.blog.preview')}
          </Button>
          <Button size="sm" onClick={() => void flush().then(() => setPanel('share'))}>
            <Share2 /> {t('shop.blog.share')}
          </Button>
        </div>
      </div>

      <div className="mx-auto max-w-3xl">
        {post.cover_url ? (
          <div className="group relative mb-6 overflow-hidden rounded-2xl border">
            <img src={post.cover_url} alt="" className="max-h-72 w-full object-cover" />
            <div className="absolute right-3 bottom-3 flex gap-2 opacity-100 transition-opacity sm:opacity-0 sm:group-hover:opacity-100">
              <Button size="sm" variant="secondary" asChild>
                <label className="cursor-pointer">
                  <ImagePlus /> {t('shop.blog.changeCover')}
                  <input type="file" accept="image/*" hidden onChange={(e) => void setCover(e.target.files?.[0])} />
                </label>
              </Button>
              <Button size="sm" variant="secondary" className="text-destructive" onClick={() => void patch({ cover_url: null }, t('shop.blog.coverRemoved')).catch(() => {})}>
                <Trash2 /> {t('shop.blog.removeCover')}
              </Button>
            </div>
          </div>
        ) : (
          <Button variant="ghost" size="sm" asChild className="mb-2 text-muted-foreground">
            <label className="cursor-pointer">
              <ImagePlus /> {t('shop.blog.addCover')}
              <input type="file" accept="image/*" hidden onChange={(e) => void setCover(e.target.files?.[0])} />
            </label>
          </Button>
        )}

        <PostBadges post={post} />
        <textarea
          ref={titleRef}
          rows={1}
          maxLength={200}
          value={title}
          placeholder={t('shop.blog.titlePlaceholder')}
          aria-label={t('shop.blog.titlePlaceholder')}
          className="mt-2 block w-full resize-none overflow-hidden border-0 bg-transparent p-0 text-3xl font-semibold tracking-tight outline-none placeholder:text-muted-foreground/50 sm:text-4xl"
          onChange={(e) => {
            setTitle(e.target.value)
            titleVal.current = e.target.value
            markDirty()
          }}
          onKeyDown={(e) => {
            const el = e.currentTarget
            if (e.key === 'Enter' || (e.key === 'ArrowDown' && el.selectionStart === el.value.length)) {
              e.preventDefault()
              // focus đồng bộ: commands.focus chạy trễ 1 khung hình -> phím gõ nhanh lọt vào ô tiêu đề
              editor?.view.focus()
              editor?.commands.setTextSelection(1)
            }
          }}
        />
        <div className="mt-2 mb-6 flex flex-wrap gap-x-2 text-xs text-muted-foreground">
          <span className="tabular-nums">{t('shop.blog.wordsRead', { count: num(words), minutes: Math.max(1, Math.round(words / 220)) })}</span>
          <span>·</span>
          <span>{t('shop.blog.hint')}</span>
        </div>

        {editor && (
          <>
            <EditorContent editor={editor} />
            <Bubble editor={editor} onLink={() => void editLink()} />
          </>
        )}
        <input
          ref={imgPick}
          type="file"
          accept="image/png,image/jpeg,image/gif,image/webp"
          multiple
          hidden
          onChange={(e) => {
            void insertImages([...(e.target.files ?? [])])
            e.target.value = ''
          }}
        />
      </div>

      {slash && <SlashMenu state={slash} onPick={(i) => slash.command(slash.items[i])} />}
      {panel === 'share' && <SharePanel post={post} patch={patch} onClose={() => setPanel(null)} onDeleted={() => navigate('/shop/blog')} />}
      {panel === 'preview' && <PreviewPanel post={post} onClose={() => setPanel(null)} />}
      {promptUi}
    </div>
  )
}

export function PostEditor({ id }: { id: number }) {
  const [post, setPost] = useState<PostFull | null>(null)
  const [error, setError] = useState<unknown>(null)
  const { t } = useTranslation()
  useEffect(() => {
    let alive = true
    shopApi
      .post(id)
      .then((p) => alive && setPost(p))
      .catch((e: unknown) => alive && setError(e))
    return () => {
      alive = false
    }
  }, [id])
  if (error) return <p className="text-sm text-destructive">{describeError(error) || t('common.error')}</p>
  if (!post)
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <Skeleton className="h-10 w-2/3 rounded-lg" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    )
  return <Editing key={post.id} initial={post} />
}
