import {
  Bell,
  CalendarClock,
  Clock,
  Globe,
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
  | { key: string; kind: 'select'; options: readonly string[]; translate?: boolean }
  | { key: string; kind: 'switch' }
  | { key: string; kind: 'keyvalue' }
  | { key: string; kind: 'platform' }
  | { key: string; kind: 'action' }

export type Category = 'trigger' | 'flow' | 'data' | 'app'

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

const UNARY = new Set(['is_empty', 'not_empty', 'is_true', 'is_false'])

export const NODE_DEFS: readonly NodeDef[] = [
  { type: 'trigger.manual', key: 'manual', category: 'trigger', icon: MousePointerClick, tone: 'bg-primary/15 text-primary', outputs: ['main'], fields: [], defaults: {} },
  {
    type: 'trigger.schedule',
    key: 'schedule',
    category: 'trigger',
    icon: CalendarClock,
    tone: 'bg-primary/15 text-primary',
    outputs: ['main'],
    fields: [{ key: 'minutes', kind: 'number', min: 1, max: 10080 }],
    defaults: { minutes: 60 },
  },
  { type: 'trigger.webhook', key: 'webhook', category: 'trigger', icon: Webhook, tone: 'bg-primary/15 text-primary', outputs: ['main'], fields: [], defaults: {} },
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
    fields: [{ key: 'items', kind: 'textarea', placeholder: '{{ nodes.http_1.body.items }}' }],
    defaults: { items: '' },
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
    type: 'mail.wait',
    key: 'mailWait',
    category: 'app',
    icon: MailOpen,
    tone: 'bg-info/15 text-info',
    outputs: ['main'],
    permission: 'mail.use',
    fields: [
      { key: 'address', kind: 'text', placeholder: 'name@guerrillamail.com' },
      { key: 'subject_contains', kind: 'text' },
      { key: 'sender_contains', kind: 'text' },
      { key: 'timeout', kind: 'number', min: 5, max: 1800 },
    ],
    defaults: { address: '', subject_contains: '', sender_contains: '', timeout: 120 },
  },
]

export const CATEGORIES: readonly Category[] = ['trigger', 'data', 'flow', 'app']

const BY_TYPE = new Map(NODE_DEFS.map((d) => [d.type, d]))

export const nodeDef = (type: string): NodeDef | undefined => BY_TYPE.get(type)

export const isTrigger = (type: string) => nodeDef(type)?.category === 'trigger'
