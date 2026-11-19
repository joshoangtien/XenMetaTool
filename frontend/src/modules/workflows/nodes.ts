import {
  AppWindow,
  MessageSquareWarning,
  Database,
  Dices,
  TextCursorInput,
  ListChecks,
  Bell,
  Camera,
  CircleX,
  Keyboard,
  MousePointer2,
  Navigation,
  ScanSearch,
  TextSearch,
  CalendarClock,
  Clock,
  Globe,
  MailPlus,
  MailOpen,
  MousePointerClick,
  OctagonX,
  Repeat,
  ScrollText,
  Split,
  SquarePen,
  UserCog,
  Webhook,
  type LucideIcon,
} from 'lucide-react'

/** Editor side of the node types. The backend (`app/modules/workflows/nodes.py`) runs and validates the same list. */

export type FieldDef =
  | { key: string; kind: 'text' | 'textarea' | 'code'; placeholder?: string }
  | { key: string; kind: 'number'; min?: number; max?: number; step?: number }
  /** `values`: what each option stores, when that isn't the option itself (e.g. booleans) */
  | { key: string; kind: 'select'; options: readonly string[]; translate?: boolean; values?: readonly unknown[] }
  | { key: string; kind: 'switch' }
  /** `keyLabel` / `valueLabel`: i18n keys under workflows.config for the two columns */
  | { key: string; kind: 'keyvalue'; keyLabel?: 'selector' | 'key'; keyPlaceholder?: string }
  | { key: string; kind: 'random' }
  | { key: string; kind: 'platform' }
  | { key: string; kind: 'action' }
  | { key: string; kind: 'account' }
  /** domains from GET /mail/domains (same as Hộp thư tạm) */
  | { key: string; kind: 'mailDomain' }
  /** Custom | Random value source (global) */
  | { key: string; kind: 'valueSource'; placeholder?: string }

export type Category = 'trigger' | 'flow' | 'data' | 'browser' | 'app'

export type NodeDef = {
  type: string
  /** i18n key under `workflows.nodes.` */
  key: string
  category: Category
  icon: LucideIcon
  /** tailwind classes for the icon tile */
  tone: string
  outputs: readonly string[]
  fields: readonly FieldDef[]
  defaults: Record<string, unknown>
  /** needed to save a workflow that uses it */
  permission?: string
  /** `fields` shown only when another field has a value */
  showIf?: Record<string, (params: Record<string, unknown>) => boolean>
}

export const OPERATORS = [
  'equals',
  'not_equals',
  'contains',
  'not_contains',
  'starts_with',
  'ends_with',
  'gt',
  'gte',
  'lt',
  'lte',
  'is_empty',
  'not_empty',
  'is_true',
  'is_false',
  'regex',
] as const

/** Every trigger can run the whole graph again: `repeat` times (0 = until stopped), `interval` seconds apart. */
const REPEAT_FIELDS: readonly FieldDef[] = [
  { key: 'repeat', kind: 'number', min: 0, max: 1000000 },
  { key: 'interval', kind: 'number', min: 0, max: 86400, step: 1 },
  { key: 'continue_on_error', kind: 'switch' },
]
const REPEAT_DEFAULTS = { repeat: 1, interval: 0, continue_on_error: false }
const REPEAT_SHOW_IF = {
  interval: (p: Record<string, unknown>) => Number(p.repeat ?? 1) !== 1,
  continue_on_error: (p: Record<string, unknown>) => Number(p.repeat ?? 1) !== 1,
}

const UNARY = new Set(['is_empty', 'not_empty', 'is_true', 'is_false'])

export const NODE_DEFS: readonly NodeDef[] = [
  {
    type: 'trigger.manual',
    key: 'manual',
    category: 'trigger',
    icon: MousePointerClick,
    tone: 'bg-primary/15 text-primary',
    outputs: ['main'],
    fields: REPEAT_FIELDS,
    defaults: { ...REPEAT_DEFAULTS },
    showIf: REPEAT_SHOW_IF,
  },
  {
    type: 'trigger.schedule',
    key: 'schedule',
    category: 'trigger',
    icon: CalendarClock,
    tone: 'bg-primary/15 text-primary',
    outputs: ['main'],
    fields: [{ key: 'minutes', kind: 'number', min: 1, max: 10080 }, ...REPEAT_FIELDS],
    defaults: { minutes: 60, ...REPEAT_DEFAULTS },
    showIf: REPEAT_SHOW_IF,
  },
  {
    type: 'trigger.webhook',
    key: 'webhook',
    category: 'trigger',
    icon: Webhook,
    tone: 'bg-primary/15 text-primary',
    outputs: ['main'],
    fields: REPEAT_FIELDS,
    defaults: { ...REPEAT_DEFAULTS },
    showIf: REPEAT_SHOW_IF,
  },
  {
    type: 'http.request',
    key: 'http',
    category: 'data',
    icon: Globe,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    fields: [
      { key: 'method', kind: 'select', options: ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD'] },
      { key: 'url', kind: 'text', placeholder: 'https://api.example.com/items' },
      { key: 'query', kind: 'keyvalue' },
      { key: 'headers', kind: 'keyvalue' },
      { key: 'body_type', kind: 'select', options: ['none', 'json', 'text', 'form'], translate: true },
      { key: 'body', kind: 'code', placeholder: '{"name": "{{ trigger.name }}"}' },
      { key: 'timeout', kind: 'number', min: 1, max: 120 },
      { key: 'fail_on_status', kind: 'switch' },
    ],
    defaults: { method: 'GET', url: '', query: [], headers: [], body_type: 'none', body: '', timeout: 30, fail_on_status: true },
    showIf: { body: (p) => p.body_type !== 'none' && p.method !== 'GET' && p.method !== 'HEAD' },
  },
  {
    type: 'data.set',
    key: 'set',
    category: 'data',
    icon: SquarePen,
    tone: 'bg-success/15 text-success',
    outputs: ['main'],
    fields: [{ key: 'fields', kind: 'keyvalue' }],
    defaults: { fields: [{ key: '', value: '' }] },
  },
  {
    type: 'data.random',
    key: 'random',
    category: 'data',
    icon: Dices,
    tone: 'bg-success/15 text-success',
    outputs: ['main'],
    fields: [{ key: 'fields', kind: 'random' }],
    defaults: { fields: [{ key: 'email', kind: 'email', option: '' }] },
  },
  {
    type: 'data.save',
    key: 'save',
    category: 'data',
    icon: Database,
    tone: 'bg-success/15 text-success',
    outputs: ['main'],
    fields: [{ key: 'fields', kind: 'keyvalue' }],
    defaults: { fields: [{ key: '', value: '' }] },
  },
  {
    type: 'log',
    key: 'log',
    category: 'data',
    icon: ScrollText,
    tone: 'bg-muted text-muted-foreground',
    outputs: ['main'],
    fields: [{ key: 'message', kind: 'textarea', placeholder: 'Status: {{ nodes.http_1.status }}' }],
    defaults: { message: '' },
  },
  {
    type: 'notify',
    key: 'notify',
    category: 'data',
    icon: Bell,
    tone: 'bg-warning/15 text-warning',
    outputs: ['main'],
    fields: [
      { key: 'title', kind: 'text' },
      { key: 'message', kind: 'textarea' },
      { key: 'level', kind: 'select', options: ['info', 'success', 'warning', 'error'], translate: true },
    ],
    defaults: { title: '', message: '', level: 'info' },
  },
  {
    type: 'flow.if',
    key: 'if',
    category: 'flow',
    icon: Split,
    tone: 'bg-warning/15 text-warning',
    outputs: ['true', 'false'],
    fields: [
      { key: 'left', kind: 'text', placeholder: '{{ nodes.http_1.status }}' },
      { key: 'operator', kind: 'select', options: OPERATORS, translate: true },
      { key: 'right', kind: 'text', placeholder: '200' },
    ],
    defaults: { left: '', operator: 'equals', right: '' },
    showIf: { right: (p) => !UNARY.has(String(p.operator)) },
  },
  {
    type: 'flow.loop',
    key: 'loop',
    category: 'flow',
    icon: Repeat,
    tone: 'bg-warning/15 text-warning',
    outputs: ['item', 'done'],
    fields: [
      { key: 'mode', kind: 'select', options: ['items', 'count'], translate: true },
      { key: 'items', kind: 'textarea', placeholder: '{{ nodes.http_1.body.items }}' },
      { key: 'count', kind: 'number', min: 1, max: 10000 },
    ],
    defaults: { mode: 'items', items: '', count: 3 },
    showIf: { items: (p) => p.mode !== 'count', count: (p) => p.mode === 'count' },
  },
  {
    type: 'flow.delay',
    key: 'delay',
    category: 'flow',
    icon: Clock,
    tone: 'bg-warning/15 text-warning',
    outputs: ['main'],
    fields: [{ key: 'seconds', kind: 'number', min: 0, max: 86400, step: 0.5 }],
    defaults: { seconds: 5 },
  },
  {
    type: 'flow.stop',
    key: 'stop',
    category: 'flow',
    icon: OctagonX,
    tone: 'bg-destructive/15 text-destructive',
    outputs: [],
    fields: [
      { key: 'mode', kind: 'select', options: ['error', 'success'], translate: true },
      { key: 'message', kind: 'text' },
    ],
    defaults: { mode: 'error', message: '' },
  },
  {
    type: 'accounts.action',
    key: 'accounts',
    category: 'app',
    icon: UserCog,
    tone: 'bg-primary/15 text-primary',
    outputs: ['main'],
    permission: 'accounts.write',
    fields: [
      { key: 'platform', kind: 'platform' },
      { key: 'action', kind: 'action' },
      { key: 'validity', kind: 'select', options: ['', 'valid', 'expired', 'invalid', 'banned', 'unknown'], translate: true },
      { key: 'tag', kind: 'text' },
      { key: 'ids', kind: 'textarea', placeholder: '{{ trigger.ids }}' },
      { key: 'limit', kind: 'number', min: 1, max: 1000 },
    ],
    defaults: { platform: '', action: '', validity: '', tag: '', ids: '', limit: 50 },
  },
  {
    type: 'mail.create',
    key: 'mailCreate',
    category: 'app',
    icon: MailPlus,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'mail.use',
    fields: [
      { key: 'mode', kind: 'select', options: ['random', 'custom', 'prefix'], translate: true },
      { key: 'domain', kind: 'mailDomain' },
      { key: 'local_part', kind: 'valueSource', placeholder: 'my.name' },
      { key: 'prefix', kind: 'valueSource', placeholder: 'xen' },
    ],
    defaults: { mode: 'random', domain: '', local_part: '', prefix: '' },
  },
  {
    type: 'mail.wait',
    key: 'mailWait',
    category: 'app',
    icon: MailOpen,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'mail.use',
    fields: [
      { key: 'address', kind: 'text', placeholder: '{{ nodes.mail_create_1.email }}' },
      { key: 'subject_contains', kind: 'text' },
      { key: 'sender_contains', kind: 'text' },
      { key: 'require_code', kind: 'switch' },
      { key: 'timeout', kind: 'number', min: 5, max: 1800 },
    ],
    defaults: { address: '', subject_contains: '', sender_contains: '', require_code: true, timeout: 120 },
  },

  // ---- browser (Automa-style) ----
  {
    type: 'browser.open',
    key: 'browserOpen',
    category: 'browser',
    icon: AppWindow,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'workflows.browser',
    fields: [
      { key: 'headless', kind: 'select', options: ['shown', 'hidden'], translate: true, values: [false, true] },
      { key: 'url', kind: 'text', placeholder: 'https://example.com' },
      { key: 'profile', kind: 'select', options: ['none', 'workflow', 'account'], translate: true },
      { key: 'account_id', kind: 'account' },
      { key: 'width', kind: 'number', min: 320, max: 3840 },
      { key: 'height', kind: 'number', min: 240, max: 2160 },
    ],
    defaults: { headless: false, url: '', profile: 'none', account_id: '', width: 1280, height: 800 },
    showIf: { account_id: (p) => p.profile === 'account' },
  },
  {
    type: 'browser.goto',
    key: 'browserGoto',
    category: 'browser',
    icon: Navigation,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'workflows.browser',
    fields: [
      { key: 'url', kind: 'text', placeholder: 'https://example.com/login' },
      { key: 'wait_until', kind: 'select', options: ['load', 'domcontentloaded', 'networkidle'], translate: true },
      { key: 'timeout', kind: 'number', min: 1, max: 300 },
    ],
    defaults: { url: '', wait_until: 'load', timeout: 30 },
  },
  {
    type: 'browser.click',
    key: 'browserClick',
    category: 'browser',
    icon: MousePointer2,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'workflows.browser',
    fields: [
      { key: 'selector', kind: 'text', placeholder: '#submit, text=Đăng nhập' },
      { key: 'button', kind: 'select', options: ['left', 'right', 'middle'], translate: true },
      { key: 'double', kind: 'switch' },
      { key: 'timeout', kind: 'number', min: 1, max: 300 },
    ],
    defaults: { selector: '', button: 'left', double: false, timeout: 30 },
  },
  {
    type: 'browser.type',
    key: 'browserType',
    category: 'browser',
    icon: Keyboard,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'workflows.browser',
    fields: [
      { key: 'selector', kind: 'text', placeholder: 'input[name=email]' },
      { key: 'text', kind: 'textarea', placeholder: '{{ trigger.email }}' },
      { key: 'clear', kind: 'switch' },
      { key: 'press_enter', kind: 'switch' },
      { key: 'delay_ms', kind: 'number', min: 0, max: 1000 },
      { key: 'timeout', kind: 'number', min: 1, max: 300 },
    ],
    defaults: { selector: '', text: '', clear: true, press_enter: false, delay_ms: 0, timeout: 30 },
  },
  {
    type: 'browser.wait',
    key: 'browserWait',
    category: 'browser',
    icon: ScanSearch,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'workflows.browser',
    fields: [
      { key: 'selector', kind: 'text', placeholder: '.dashboard' },
      { key: 'state', kind: 'select', options: ['visible', 'hidden', 'attached', 'detached', 'filled'], translate: true },
      { key: 'timeout', kind: 'number', min: 1, max: 600 },
    ],
    defaults: { selector: '', state: 'visible', timeout: 30 },
  },
  {
    type: 'browser.fill',
    key: 'browserFill',
    category: 'browser',
    icon: TextCursorInput,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'workflows.browser',
    fields: [
      { key: 'fields', kind: 'keyvalue', keyLabel: 'selector', keyPlaceholder: '#email' },
      { key: 'submit', kind: 'text', placeholder: 'button[type=submit]' },
      { key: 'delay_ms', kind: 'number', min: 0, max: 1000 },
      { key: 'timeout', kind: 'number', min: 1, max: 300 },
    ],
    defaults: { fields: [{ key: '', value: '' }], submit: '', delay_ms: 0, timeout: 30 },
  },
  {
    type: 'browser.check',
    key: 'browserCheck',
    category: 'browser',
    icon: ListChecks,
    tone: 'bg-warning/15 text-warning',
    outputs: ['success', 'failure'],
    permission: 'workflows.browser',
    fields: [
      { key: 'success', kind: 'text', placeholder: 'text=Thành công, .alert-success' },
      { key: 'failure', kind: 'text', placeholder: '.alert-danger, text=Lỗi' },
      { key: 'timeout', kind: 'number', min: 1, max: 600 },
    ],
    defaults: { success: '', failure: '', timeout: 30 },
  },
  {
    type: 'browser.extract',
    key: 'browserExtract',
    category: 'browser',
    icon: TextSearch,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'workflows.browser',
    fields: [
      { key: 'selector', kind: 'text', placeholder: '.price' },
      { key: 'attribute', kind: 'text', placeholder: 'href' },
      { key: 'all', kind: 'switch' },
      { key: 'timeout', kind: 'number', min: 1, max: 300 },
    ],
    defaults: { selector: '', attribute: '', all: false, timeout: 30 },
  },
  {
    type: 'browser.toast',
    key: 'browserToast',
    category: 'browser',
    icon: MessageSquareWarning,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'workflows.browser',
    fields: [
      { key: 'action', kind: 'select', options: ['watch', 'read'], translate: true },
      { key: 'selector', kind: 'text', placeholder: '.el-message, .el-notification' },
      { key: 'wait', kind: 'number', min: 0, max: 60 },
    ],
    defaults: { action: 'read', selector: '.el-message, .el-notification', wait: 0 },
    showIf: { wait: (p) => p.action === 'read' },
  },
  {
    type: 'browser.screenshot',
    key: 'browserScreenshot',
    category: 'browser',
    icon: Camera,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'workflows.browser',
    fields: [
      { key: 'full_page', kind: 'switch' },
      { key: 'selector', kind: 'text', placeholder: '' },
    ],
    defaults: { full_page: false, selector: '' },
  },
  {
    type: 'browser.close',
    key: 'browserClose',
    category: 'browser',
    icon: CircleX,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'workflows.browser',
    fields: [],
    defaults: {},
  },
]

export const CATEGORIES: readonly Category[] = ['trigger', 'data', 'flow', 'browser', 'app']

const BY_TYPE = new Map(NODE_DEFS.map((d) => [d.type, d]))

export const nodeDef = (type: string): NodeDef | undefined => BY_TYPE.get(type)

export const isTrigger = (type: string) => nodeDef(type)?.category === 'trigger'
