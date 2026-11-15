import { Extension, type Editor, type Range } from '@tiptap/core'
import type { ChainedCommands } from '@tiptap/core'
import { PluginKey } from '@tiptap/pm/state'
import Suggestion, { type SuggestionKeyDownProps, type SuggestionProps } from '@tiptap/suggestion'

export type BlockKey = 'text' | 'h1' | 'h2' | 'h3' | 'ul' | 'ol' | 'todo' | 'quote' | 'code' | 'hr' | 'image'
export type SlashItem = { key: BlockKey; icon: string; words: string; run?: (c: ChainedCommands) => ChainedCommands }

/** Các khối chèn bằng "/" (nhãn tiếng Việt lấy từ i18n theo key). `words` để tìm không dấu. */
export const SLASH_ITEMS: SlashItem[] = [
  { key: 'text', icon: '¶', words: 'text paragraph van ban doan', run: (c) => c.setParagraph() },
  { key: 'h1', icon: 'H1', words: 'h1 heading tieu de lon', run: (c) => c.setHeading({ level: 1 }) },
  { key: 'h2', icon: 'H2', words: 'h2 heading tieu de vua', run: (c) => c.setHeading({ level: 2 }) },
  { key: 'h3', icon: 'H3', words: 'h3 heading tieu de nho', run: (c) => c.setHeading({ level: 3 }) },
  { key: 'ul', icon: '•', words: 'bullet list danh sach gach', run: (c) => c.toggleBulletList() },
  { key: 'ol', icon: '1.', words: 'number ordered list danh sach so thu tu', run: (c) => c.toggleOrderedList() },
  { key: 'todo', icon: '☑', words: 'todo task check viec can lam', run: (c) => c.toggleTaskList() },
  { key: 'quote', icon: '❝', words: 'quote blockquote trich dan', run: (c) => c.toggleBlockquote() },
  { key: 'code', icon: '</>', words: 'code block khoi ma lenh', run: (c) => c.toggleCodeBlock() },
  { key: 'hr', icon: '—', words: 'divider hr line duong ke', run: (c) => c.setHorizontalRule() },
  { key: 'image', icon: '▣', words: 'image anh hinh photo' },
]

export const fold = (s: string) =>
  s
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/đ/g, 'd')
    .toLowerCase()

/** Lọc + xếp hạng theo truy vấn: khớp đầu nhãn trước ("anh" -> Ảnh trước "Danh sách"). */
export function filterItems(query: string, label: (k: BlockKey) => string): SlashItem[] {
  const q = fold(query.trim())
  if (!q) return SLASH_ITEMS
  const score = (it: SlashItem) => {
    const l = fold(label(it.key))
    if (l.startsWith(q)) return 0
    if (l.split(' ').some((w) => w.startsWith(q))) return 1
    if (it.words.split(' ').some((w) => w.startsWith(q))) return 2
    return l.includes(q) || it.words.includes(q) ? 3 : 9
  }
  return SLASH_ITEMS.map((it) => [score(it), it] as const)
    .filter(([s]) => s < 9)
    .sort((a, b) => a[0] - b[0])
    .map(([, it]) => it)
}

export type SlashHandlers = {
  items: (query: string) => SlashItem[]
  onOpen: (p: SuggestionProps<SlashItem, SlashItem>) => void
  onUpdate: (p: SuggestionProps<SlashItem, SlashItem>) => void
  onKeyDown: (p: SuggestionKeyDownProps) => boolean
  onClose: () => void
  onPick: (editor: Editor, range: Range, item: SlashItem) => void
}

/** Cầu nối giữa plugin (tạo 1 lần) và component React (đổi handlers mỗi lần render). */
export class SlashBridge {
  private h: SlashHandlers | null = null
  set(h: SlashHandlers) {
    this.h = h
  }
  get current(): SlashHandlers {
    if (!this.h) throw new Error('slash handlers not ready')
    return this.h
  }
}

/** Extension "/": giao diện menu do React vẽ, ở đây chỉ chuyển sự kiện sang `bridge`. */
export function slashCommand(handlers: SlashBridge) {
  return Extension.create({
    name: 'slashCommand',
    addProseMirrorPlugins() {
      return [
        Suggestion<SlashItem, SlashItem>({
          editor: this.editor,
          char: '/',
          allowSpaces: true, // "/tieu de vua": tên khối tiếng Việt có dấu cách
          pluginKey: new PluginKey('slash'),
          startOfLine: false,
          allow: ({ state, range }) => !state.doc.resolve(range.from).parent.type.spec.code,
          items: ({ query }) => handlers.current.items(query),
          command: ({ editor, range, props }) => handlers.current.onPick(editor, range, props),
          render: () => ({
            onStart: (p) => handlers.current.onOpen(p),
            onUpdate: (p) => handlers.current.onUpdate(p),
            onKeyDown: (p) => handlers.current.onKeyDown(p),
            onExit: () => handlers.current.onClose(),
          }),
        }),
      ]
    },
  })
}
