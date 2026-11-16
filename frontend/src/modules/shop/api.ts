/** Client API shop (/api/shop/*). Kiểu khớp JSON backend (backend/app/modules/shop/api). */
import { api, apiFetch, ApiError } from '@/core/api'

export type Paged<T> = { items: T[]; total: number; page: number; pages: number }

export type DeliveryType = 'stock' | 'manual' | 'digital' | 'license'
export type WarrantyUnit = 'none' | 'hour' | 'day' | 'month' | 'year' | 'lifetime'
export type OrderStatus = 'awaiting_payment' | 'pending' | 'completed' | 'cancelled' | 'expired'
export type ButtonStyle = '' | 'primary' | 'success' | 'danger' | null

export type Category = { id: number; name: string; sort_order: number; is_active: boolean; products: number; icon: string | null; button_style: ButtonStyle }
export type Product = {
  id: number
  category_id: number | null
  category: string | null
  is_pinned: boolean
  name: string
  description: string
  price: number
  delivery_type: DeliveryType
  min_qty: number
  max_qty: number
  sort_order: number
  is_active: boolean
  stock: number
  sold: number
  delivery_note: string
  once_per_user: boolean
  file_name: string | null
  file_size: number | null
  warranty_unit: WarrantyUnit
  warranty_value: number
  warranty_label: string
  icon: string | null
  button_style: ButtonStyle
  /** delivery_type 'license': gói XenMetaTool và số ngày của key (null = trọn đời) */
  license_plan: string | null
  license_days: number | null
}
export type ProductInput = Partial<Omit<Product, 'id' | 'category' | 'stock' | 'sold' | 'file_name' | 'file_size' | 'warranty_label'>>
export type StockRow = { id: number; content: string; is_file: boolean; order_id: number | null; created_at: string }
export type ShopLayout = { category_columns: number; order: 'categories_first' | 'products_first'; show_stock: boolean }

export type Order = {
  id: number
  code: string
  user_id: number
  product_name: string
  quantity: number
  unit_price: number
  discount: number
  total: number
  coupon_code: string | null
  status: OrderStatus
  note: string | null
  created_at: string
  completed_at: string | null
  expires_at: string | null
  warranty_label: string
  warranty_until: string | null
  warranty_active: boolean
}
export type OrderDetail = Order & { items: string[] }

export type Customer = {
  id: number
  username: string | null
  full_name: string
  balance: number
  is_banned: boolean
  referrer_id: number | null
  created_at: string
  last_seen_at: string
}
export type Tx = { id: number; user_id: number; amount: number; balance_after: number; type: string; ref: string | null; note: string | null; created_at: string }
export type CustomerDetail = Customer & { orders: Order[]; transactions: Tx[]; referrals: number; total_spent: number }
export type Payment = {
  id: number
  user_id: number | null
  provider: string
  provider_txn_id: string
  amount: number
  content: string
  status: 'pending' | 'success' | 'failed'
  created_at: string
  paid_at: string | null
}
export type MoneyOverview = {
  balance_held: number
  topup_30d: number
  revenue_30d: number
  by_type_30d: Record<string, number>
  unmatched_count: number
  unmatched_amount: number
  series: { day: string; topup: number }[]
}

export type TopProduct = { name: string; quantity: number; revenue: number; orders: number }
export type ShopEvent = {
  id: number
  name: string
  type: 'sale' | 'topup_bonus'
  percent: number
  category_id: number | null
  starts_at: string
  ends_at: string
  is_active: boolean
  state: 'live' | 'scheduled' | 'ended' | 'off'
}
export type Dashboard = {
  today: { revenue: number; orders: number; topup: number; new_users: number }
  week: { revenue: number; orders: number }
  month: { revenue: number; orders: number; topup: number; prev_revenue: number }
  series: { day: string; revenue: number; orders: number; topup: number }[]
  top_products: TopProduct[]
  users_total: number
  balance_held: number
  pending_orders: number
  unmatched_payments: number
  warranty_open: number
  stock_total: number
  spins_today: number
  low_stock: { id: number; name: string; stock: number }[]
  recent_orders: Order[]
  live_events: ShopEvent[]
}

export type Coupon = { id: number; code: string; percent: number; max_uses: number | null; used_count: number; expires_at: string | null; is_active: boolean; owner_user_id: number | null }
export type GamePrize = { id: number; label: string; amount: number; weight: number; is_active: boolean }
export type GameState = {
  config: { enabled: boolean; spins_per_day: number; cost: number }
  prizes: GamePrize[]
  recent: { id: number; user_id: number; prize_label: string; cost: number; amount: number; created_at: string }[]
  week: { spins: number; collected: number; paid_out: number }
}
export type ReportSummary = {
  from: string
  to: string
  orders: number
  revenue: number
  discount: number
  topup: number
  new_users: number
  cancelled: number
  aov: number
  days: { day: string; orders: number; revenue: number; topup: number; new_users: number }[]
  top_products: TopProduct[]
  by_tx_type: Record<string, number>
}
export type ClaimStatus = 'open' | 'replaced' | 'refunded' | 'rejected'
export type Claim = {
  id: number
  order_id: number
  user_id: number
  reason: string
  has_photo: boolean
  status: ClaimStatus
  resolution: string | null
  refund_amount: number
  resolved_by: number | null
  created_at: string
  resolved_at: string | null
  order: Order
  user: { id: number; username: string | null; full_name: string }
}
export type ClaimDetail = Claim & { order: OrderDetail; refunded_total: number; stock_available: number; history: Claim[] }
export type CheckinConfig = { enabled: boolean; base: number; step: number; max_streak: number; require_deposit: boolean }
export type ReferralConfig = { enabled: boolean; percent: number; basis: 'purchase' | 'topup'; window_days: number; min_amount: number; welcome_percent: number; welcome_days: number }
export type Rewards = {
  checkin: { config: CheckinConfig; stats: { today: number; week_checkins: number; week_paid: number; week_users: number; top_streaks_today: { user_id: number; streak: number }[] } }
  referral: { config: ReferralConfig; referred: number; paid_30d: number; top: { id: number; full_name: string; username: string | null; referrals: number; earned: number }[] }
}
export type Post = {
  id: number
  title: string
  slug: string
  summary: string
  excerpt: string
  cover_url: string | null
  thumb: string | null
  is_public: boolean
  is_listed: boolean
  has_password: boolean
  views: number
  word_count: number
  reading_minutes: number
  published_at: string | null
  updated_at: string
  created_at: string
  path: string
}
export type PostFull = Post & { content: Record<string, unknown> }
export type BinanceInvoice = {
  id: number
  code: string
  user_id: number
  order_id: number | null
  purpose: 'topup' | 'order'
  usdt: string
  paid_usdt: string | null
  rate: number
  amount_vnd: number
  status: 'pending' | 'paid' | 'cancelled'
  expires_at: string
  paid_at: string | null
  created_at: string
  txn_id: string | null
}
export type BinanceState = {
  enabled: boolean
  pay_id: string
  rate: number
  keys_configured: boolean
  ready: boolean
  poll_seconds: number
  status: { last_poll_at: string | null; last_ok_at: string | null; last_error: string | null; matched: number }
  invoices: BinanceInvoice[]
  new?: number
}

const q = (params: Record<string, string | number | boolean | null | undefined>) => {
  const s = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== '') s.set(k, String(v))
  const out = s.toString()
  return out ? `?${out}` : ''
}
const json = <T>(path: string, method: string, body?: unknown) => api<T>(path, { method, json: body ?? {} })

/** Upload multipart (file + field khác). Ném ApiError như api(). */
export async function upload<T>(path: string, files: File[], fields: Record<string, string> = {}): Promise<T> {
  const form = new FormData()
  for (const [k, v] of Object.entries(fields)) form.append(k, v)
  for (const f of files) form.append('file', f, f.name)
  const res = await apiFetch(path, { method: 'POST', body: form, timeoutMs: 300_000 })
  const body = (await res.json().catch(() => ({}))) as { detail?: string; code?: string }
  if (!res.ok) throw new ApiError(res.status, body.detail ?? res.statusText, body.code ?? '')
  return body as T
}

/** Tải file cần đăng nhập (CSV, file sản phẩm, item kho): fetch có token rồi lưu về máy. */
export async function download(path: string, fallbackName: string) {
  const res = await apiFetch(path, { timeoutMs: 120_000 })
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { detail?: string }
    throw new ApiError(res.status, body.detail ?? res.statusText)
  }
  const cd = res.headers.get('Content-Disposition') ?? ''
  const star = /filename\*=UTF-8''([^;]+)/i.exec(cd)?.[1]
  const plain = /filename="?([^";]+)"?/i.exec(cd)?.[1]
  const name = star ? decodeURIComponent(star) : (plain ?? fallbackName)
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.append(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 30_000)
}

export type AccountLink = {
  linked: boolean
  telegram: { id: number; username: string | null; full_name: string } | null
  bot_username: string | null
}
export type LinkStart = { url: string | null; command: string; expires_at: string }

export const shopApi = {
  accountLink: () => api<AccountLink>('/shop/account-link'),
  startAccountLink: () => json<LinkStart>('/shop/account-link', 'POST'),
  removeAccountLink: () => api<{ ok: boolean; removed: boolean }>('/shop/account-link', { method: 'DELETE' }),
  me: () => api<{ user: { user_id: string; email: string; name: string }; timezone: string }>('/shop/me'),
  dashboard: () => api<Dashboard>('/shop/dashboard'),

  // kho hàng
  categories: () => api<Category[]>('/shop/categories'),
  createCategory: (b: Partial<Category>) => json<Category>('/shop/categories', 'POST', b),
  updateCategory: (id: number, b: Partial<Category>) => json<Category>(`/shop/categories/${id}`, 'PATCH', b),
  deleteCategory: (id: number) => api<{ ok: boolean }>(`/shop/categories/${id}`, { method: 'DELETE' }),
  products: () => api<Product[]>('/shop/products'),
  createProduct: (b: ProductInput) => json<Product>('/shop/products', 'POST', b),
  updateProduct: (id: number, b: ProductInput) => json<Product>(`/shop/products/${id}`, 'PATCH', b),
  deleteProduct: (id: number) => api<{ ok: boolean }>(`/shop/products/${id}`, { method: 'DELETE' }),
  uploadProductFile: (id: number, file: File) => upload<Product>(`/shop/products/${id}/file`, [file]),
  deleteProductFile: (id: number) => api<Product>(`/shop/products/${id}/file`, { method: 'DELETE' }),
  downloadProductFile: (p: Product) => download(`/shop/products/${p.id}/file`, p.file_name ?? 'file'),
  notifyBuyers: (id: number, text = '') => json<{ queued: number }>(`/shop/products/${id}/notify-buyers`, 'POST', { text }),
  stock: (id: number, status: 'available' | 'sold') => api<StockRow[]>(`/shop/products/${id}/stock${q({ status })}`),
  addStock: (id: number, text: string, dedupe: boolean) => json<{ added: number; stock: number }>(`/shop/products/${id}/stock`, 'POST', { text, dedupe }),
  addStockFiles: (id: number, files: File[], dedupe: boolean) =>
    upload<{ added: number; skipped: number; names: string[]; stock: number }>(`/shop/products/${id}/stock/files`, files, { dedupe: dedupe ? '1' : '0' }),
  clearStock: (id: number) => api<{ removed: number }>(`/shop/products/${id}/stock`, { method: 'DELETE' }),
  deleteStockItem: (id: number) => api<{ ok: boolean }>(`/shop/stock/${id}`, { method: 'DELETE' }),
  downloadStockItem: (id: number) => download(`/shop/stock/${id}/download`, `item-${id}.txt`),
  layout: () => api<ShopLayout>('/shop/shop-layout'),
  licensePlans: () => api<{ id: string; label: string }[]>('/shop/license-plans'),
  saveLayout: (b: ShopLayout) => json<ShopLayout>('/shop/shop-layout', 'PUT', b),

  // đơn hàng & bảo hành
  orders: (p: { status?: string; q?: string; page?: number }) => api<Paged<Order>>(`/shop/orders${q(p)}`),
  order: (id: number) => api<OrderDetail>(`/shop/orders/${id}`),
  deliver: (id: number, content: string) => json<Order>(`/shop/orders/${id}/deliver`, 'POST', { content }),
  cancelOrder: (id: number, reason: string) => json<Order>(`/shop/orders/${id}/cancel`, 'POST', { reason }),
  claims: (p: { status?: string; q?: string; page?: number }) => api<Paged<Claim> & { open: number }>(`/shop/warranty${q(p)}`),
  claim: (id: number) => api<ClaimDetail>(`/shop/warranty/${id}`),
  claimPhoto: async (id: number) => {
    const res = await apiFetch(`/shop/warranty/${id}/photo`)
    if (!res.ok) throw new ApiError(res.status, res.statusText)
    return URL.createObjectURL(await res.blob())
  },
  replaceClaim: (id: number, b: { quantity: number; content: string; note: string }) => json<Claim>(`/shop/warranty/${id}/replace`, 'POST', b),
  refundClaim: (id: number, b: { amount: number; note: string }) => json<Claim>(`/shop/warranty/${id}/refund`, 'POST', b),
  rejectClaim: (id: number, note: string) => json<Claim>(`/shop/warranty/${id}/reject`, 'POST', { note }),

  // khách & tiền
  customers: (p: { q?: string; page?: number; sort?: string; banned?: string }) => api<Paged<Customer>>(`/shop/users${q(p)}`),
  customer: (id: number) => api<CustomerDetail>(`/shop/users/${id}`),
  adjustBalance: (id: number, amount: number, note: string) => json<{ balance: number }>(`/shop/users/${id}/balance`, 'POST', { amount, note }),
  ban: (id: number, banned: boolean) => json<Customer>(`/shop/users/${id}/ban`, 'POST', { banned }),
  payments: (p: { status?: string; page?: number }) => api<Paged<Payment>>(`/shop/payments${q(p)}`),
  assignPayment: (id: number, user_id: number) => json<{ balance: number }>(`/shop/payments/${id}/assign`, 'POST', { user_id }),
  transactions: (p: { type?: string; page?: number }) => api<Paged<Tx>>(`/shop/transactions${q(p)}`),
  moneyOverview: () => api<MoneyOverview>('/shop/money/overview'),
  binance: () => api<BinanceState>('/shop/binance'),
  saveBinance: (b: { enabled: boolean; pay_id: string; rate: number }) => json<BinanceState>('/shop/binance', 'PUT', b),
  pollBinance: () => json<BinanceState>('/shop/binance/poll', 'POST'),

  // marketing & báo cáo
  coupons: () => api<Coupon[]>('/shop/coupons'),
  createCoupon: (b: { code: string; percent: number; max_uses: number; expires_at: string | null }) => json<Coupon>('/shop/coupons', 'POST', b),
  updateCoupon: (id: number, b: Partial<Coupon>) => json<Coupon>(`/shop/coupons/${id}`, 'PATCH', b),
  deleteCoupon: (id: number) => api<{ ok: boolean }>(`/shop/coupons/${id}`, { method: 'DELETE' }),
  events: () => api<ShopEvent[]>('/shop/events'),
  createEvent: (b: Partial<ShopEvent>) => json<ShopEvent>('/shop/events', 'POST', b),
  updateEvent: (id: number, b: Partial<ShopEvent>) => json<ShopEvent>(`/shop/events/${id}`, 'PATCH', b),
  deleteEvent: (id: number) => api<{ ok: boolean }>(`/shop/events/${id}`, { method: 'DELETE' }),
  announceEvent: (id: number) => json<{ queued: number }>(`/shop/events/${id}/announce`, 'POST'),
  game: () => api<GameState>('/shop/game'),
  saveGameConfig: (b: GameState['config']) => json<GameState['config']>('/shop/game/config', 'PUT', b),
  addPrize: (b: Omit<GamePrize, 'id' | 'is_active'>) => json<GamePrize>('/shop/game/prizes', 'POST', b),
  updatePrize: (id: number, b: Partial<GamePrize>) => json<GamePrize>(`/shop/game/prizes/${id}`, 'PATCH', b),
  deletePrize: (id: number) => api<{ ok: boolean }>(`/shop/game/prizes/${id}`, { method: 'DELETE' }),
  rewards: () => api<Rewards>('/shop/rewards'),
  saveCheckin: (b: CheckinConfig) => json<CheckinConfig>('/shop/rewards/checkin', 'PUT', b),
  saveReferral: (b: ReferralConfig) => json<ReferralConfig>('/shop/rewards/referral', 'PUT', b),
  broadcast: (text: string) => json<{ queued: number }>('/shop/broadcast', 'POST', { text }),
  reportSummary: (from: string, to: string) => api<ReportSummary>(`/shop/reports/summary${q({ from, to })}`),
  reportCsv: (kind: 'orders' | 'transactions', from: string, to: string) => download(`/shop/reports/${kind}.csv${q({ from, to })}`, `${kind}.csv`),

  // blog
  posts: () => api<Post[]>('/shop/posts'),
  post: (id: number) => api<PostFull>(`/shop/posts/${id}`),
  createPost: (title = '') => json<PostFull>('/shop/posts', 'POST', { title }),
  updatePost: (id: number, b: Record<string, unknown>) => json<Post>(`/shop/posts/${id}`, 'PATCH', b),
  deletePost: (id: number) => api<{ ok: boolean }>(`/shop/posts/${id}`, { method: 'DELETE' }),
  uploadImage: (file: File) => upload<{ url: string }>('/shop/posts/images', [file]),
  previewHtml: async (id: number) => {
    const res = await apiFetch(`/shop/posts/${id}/preview`)
    if (!res.ok) throw new ApiError(res.status, res.statusText)
    return res.text()
  },
}
