/** Khối giao diện dùng chung cho các màn hình shop (đồng bộ với giao diện XenMeta). */
import { useCallback, useState, type ComponentProps, type ReactNode } from 'react'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { ChevronLeft, ChevronRight, Search, type LucideIcon } from 'lucide-react'
import { cn } from '@/shared/lib/utils'
import { item } from '@/shared/components'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Card } from '@/shared/components/ui/card'
import { Input } from '@/shared/components/ui/input'
import { Tabs, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/shared/components/ui/dialog'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { TONE, type Tone } from './lib'

const MotionCard = motion.create(Card)

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = 'bg-primary',
  loading,
  className,
  brut,
}: {
  label: string
  value: ReactNode
  hint?: ReactNode
  icon: LucideIcon
  tone?: string
  loading?: boolean
  className?: string
  /** thẻ nổi bật kiểu "brut": nền xanh chanh, viền + bóng đổ đen */
  brut?: boolean
}) {
  return (
    <MotionCard
      variants={item}
      whileHover={{ y: -3 }}
      transition={{ type: 'spring', stiffness: 400, damping: 28 }}
      className={cn(
        'group relative gap-0 overflow-hidden rounded-2xl p-5 shadow-soft',
        brut &&
          'border-2 border-black bg-primary text-primary-foreground shadow-brut backdrop-blur-none [&_.text-destructive]:text-primary-foreground [&_.text-muted-foreground]:text-primary-foreground/75 [&_.text-success]:font-semibold [&_.text-success]:text-primary-foreground',
        className,
      )}
    >
      {!brut && <div className={cn('absolute -top-10 -right-10 size-32 rounded-full opacity-0 blur-3xl transition-opacity duration-500 group-hover:opacity-30', tone)} />}
      <div className="flex items-center justify-between gap-3">
        <span className="text-sm text-muted-foreground">{label}</span>
        <div
          className={cn(
            'grid size-9 shrink-0 place-items-center rounded-xl border-2 border-black shadow-[2px_2px_0_0_#000]',
            brut ? 'bg-black text-primary' : tone,
            !brut && (tone === 'bg-primary' ? 'text-primary-foreground' : 'text-white'),
          )}
        >
          <Icon className="size-4" />
        </div>
      </div>
      {loading ? <Skeleton className="mt-4 h-9 w-24 rounded-lg" /> : <div className="mt-4 text-3xl font-semibold tracking-tighter tabular-nums">{value}</div>}
      {hint && !loading && <div className="mt-1 text-xs text-muted-foreground">{hint}</div>}
    </MotionCard>
  )
}

export function ToneBadge({ tone, children, className }: { tone: Tone; children: ReactNode; className?: string }) {
  return (
    <Badge variant="outline" className={cn('whitespace-nowrap', TONE[tone], className)}>
      {children}
    </Badge>
  )
}

/** Thẻ có tiêu đề + phần thân; dùng cho các khối trong trang. */
export function SectionCard({ title, actions, children, className, bodyClassName }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; bodyClassName?: string }) {
  return (
    <MotionCard variants={item} className={cn('gap-0 overflow-hidden rounded-2xl py-0 shadow-soft', className)}>
      {(title || actions) && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
          <div className={cn('min-w-0', typeof title === 'string' ? 'label-mono text-muted-foreground' : 'text-sm font-medium')}>{title}</div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={cn('min-w-0', bodyClassName)}>{children}</div>
    </MotionCard>
  )
}

export function Pager({ page, pages, onPage }: { page: number; pages: number; onPage: (p: number) => void }) {
  const { t } = useTranslation()
  if (pages <= 1) return null
  return (
    <div className="flex items-center justify-end gap-2 border-t px-4 py-2 text-xs text-muted-foreground">
      <span className="tabular-nums">{t('shop.common.page', { page, pages })}</span>
      <Button size="icon" variant="ghost" className="size-8" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label={t('shop.common.prev')}>
        <ChevronLeft />
      </Button>
      <Button size="icon" variant="ghost" className="size-8" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label={t('shop.common.next')}>
        <ChevronRight />
      </Button>
    </div>
  )
}

/**
 * Panel chi tiết / form: header và footer cố định, chỉ phần thân cuộn.
 * Footer chuẩn: [nút nguy hiểm] … [Đóng] [nút chính].
 */
export function Panel({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  wide,
}: {
  open: boolean
  onClose: () => void
  title: ReactNode
  description?: ReactNode
  children: ReactNode
  footer?: ReactNode
  wide?: boolean
}) {
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className={cn('flex max-h-[calc(100dvh-2rem)] flex-col gap-0 overflow-hidden rounded-2xl p-0', wide ? 'sm:max-w-3xl' : 'sm:max-w-xl')}>
        <DialogHeader className="shrink-0 border-b px-5 py-4 text-left">
          <DialogTitle className="truncate pr-6">{title}</DialogTitle>
          {description ? <DialogDescription>{description}</DialogDescription> : <DialogDescription className="sr-only">{title}</DialogDescription>}
        </DialogHeader>
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-4">{children}</div>
        {footer && <DialogFooter className="shrink-0 flex-row flex-wrap items-center gap-2 border-t px-5 py-3 sm:justify-end">{footer}</DialogFooter>}
      </DialogContent>
    </Dialog>
  )
}

/**
 * Biểu đồ cột 1 chuỗi (SVG): cột mảnh bo đầu 4px bám đáy, khe 2px, lưới/trục mờ, tooltip khi rê chuột,
 * bảng số liệu ẩn cho trình đọc màn hình. Không chú giải: tiêu đề thẻ đã gọi tên chuỗi.
 */
export function ColumnChart({
  data,
  format,
  label,
  height = 180,
}: {
  data: { label: string; value: number; tip?: string }[]
  format: (n: number) => string
  label: string
  height?: number
}) {
  const [hover, setHover] = useState<number | null>(null)
  const [W, setW] = useState(600)
  // vẽ theo đúng bề ngang thật (px) để chữ/cột không phình to khi thẻ rộng
  const measure = useCallback((el: HTMLDivElement | null) => {
    if (!el) return
    const ro = new ResizeObserver(([e]) => setW(Math.max(200, Math.round(e.contentRect.width))))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const max = Math.max(1, ...data.map((d) => d.value))
  const n = Math.max(1, data.length)
  const H = height
  const padB = 20
  const padR = 40 // chừa lề phải cho nhãn trục, không đè lên cột
  const plotH = H - padB - 8
  const slot = (W - padR) / n
  const bw = Math.max(2, Math.min(24, slot - 2))
  const ticks = [0.5, 1].map((f) => ({ y: 8 + plotH * (1 - f), v: max * f }))
  const h = hover !== null ? data[hover] : null

  return (
    <div className="relative" ref={measure}>
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} className="block max-w-full" role="img" aria-label={label} onMouseLeave={() => setHover(null)}>
        {ticks.map((tk) => (
          <g key={tk.y}>
            <line x1={0} x2={W - padR} y1={tk.y} y2={tk.y} stroke="var(--border)" strokeDasharray="2 4" />
             <text x={W} y={tk.y + 4} textAnchor="end" fontSize="10" fill="var(--muted-foreground)">
              {format(tk.v)}
            </text>
          </g>
        ))}
        <line x1={0} x2={W - padR} y1={8 + plotH} y2={8 + plotH} stroke="var(--border)" />
        {data.map((d, i) => {
          const bh = d.value > 0 ? Math.max(2, (d.value / max) * plotH) : 0
          const x = i * slot + (slot - bw) / 2
          const y = 8 + plotH - bh
          const r = Math.min(4, bw / 2, bh)
          return (
            <g key={i} onMouseEnter={() => setHover(i)}>
              <rect x={i * slot} y={0} width={slot} height={H} fill="transparent" />
              {bh > 0 && (
                <path
                  d={`M${x},${8 + plotH} V${y + r} Q${x},${y} ${x + r},${y} H${x + bw - r} Q${x + bw},${y} ${x + bw},${y + r} V${8 + plotH} Z`}
                  fill="var(--chart-1)"
                  opacity={hover === null || hover === i ? 1 : 0.45}
                />
              )}
              {(i === 0 || i === n - 1 || (n > 10 && i % Math.ceil(n / 6) === 0 && i < n - 3)) && (
                <text
                  x={i === 0 ? i * slot : i === n - 1 ? (i + 1) * slot : i * slot + slot / 2}
                  y={H - 4}
                  textAnchor={i === 0 ? 'start' : i === n - 1 ? 'end' : 'middle'}
                  fontSize="10"
                  fill="var(--muted-foreground)"
                >
                  {d.label}
                </text>
              )}
            </g>
          )
        })}
      </svg>
      {h && (
        <div
          className="pointer-events-none absolute top-0 z-10 -translate-x-1/2 rounded-lg border bg-popover px-2.5 py-1.5 text-xs shadow-md"
          style={{ left: ((hover ?? 0) + 0.5) * slot }}
        >
          <div className="text-muted-foreground">{h.tip ?? h.label}</div>
          <div className="font-medium tabular-nums">{format(h.value)}</div>
        </div>
      )}
      <table className="sr-only">
        <caption>{label}</caption>
        <tbody>
          {data.map((d, i) => (
            <tr key={i}>
              <th>{d.label}</th>
              <td>{format(d.value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** Danh sách thanh ngang (top sản phẩm…): nhãn + số bằng màu chữ, thanh màu primary. */
export function BarList({ data, format }: { data: { label: string; value: number; tip?: string }[]; format: (n: number) => string }) {
  const max = Math.max(1, ...data.map((d) => d.value))
  return (
    <ul className="space-y-3">
      {data.map((d) => (
        <li key={d.label} title={d.tip}>
          <div className="mb-1 flex items-baseline justify-between gap-3 text-sm">
            <span className="min-w-0 truncate">{d.label}</span>
            <span className="shrink-0 font-medium tabular-nums">{format(d.value)}</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-muted">
            <motion.div className="h-full rounded-full bg-chart-1" initial={{ width: 0 }} animate={{ width: `${(d.value / max) * 100}%` }} transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }} />
          </div>
        </li>
      ))}
    </ul>
  )
}

/** Hàng cài đặt dạng công tắc (thay cho các nút bật/tắt rời). */
export function SettingRow({ title, hint, control }: { title: ReactNode; hint?: ReactNode; control: ReactNode }) {
  return (
    <label className="flex cursor-pointer items-center justify-between gap-4 py-3">
      <span className="min-w-0">
        <span className="block text-sm font-medium">{title}</span>
        {hint && <span className="mt-0.5 block text-xs text-muted-foreground">{hint}</span>}
      </span>
      <span className="shrink-0">{control}</span>
    </label>
  )
}

const textareaClass =
  'w-full min-h-[96px] rounded-[10px] border-2 border-input bg-white/60 px-3 py-2 text-sm outline-none placeholder:text-muted-foreground focus-visible:border-foreground focus-visible:ring-4 focus-visible:ring-primary/25 disabled:opacity-50 dark:bg-black/35 dark:focus-visible:border-primary dark:focus-visible:ring-primary/15'

export function Textarea({ className, ...props }: ComponentProps<'textarea'>) {
  return <textarea className={cn(textareaClass, className)} {...props} />
}

/** Ô nhập có nhãn (+ gợi ý) — dùng trong form của panel. */
export function Field({ label, hint, children, className }: { label: ReactNode; hint?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <div className={cn('grid min-w-0 content-start gap-1.5 [&>*]:min-w-0', className)}>
      <span className="text-sm font-medium">{label}</span>
      {children}
      {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
    </div>
  )
}

/** Vùng kéo thả / bấm chọn file. */
export function DropZone({
  onFiles,
  accept,
  multiple,
  title,
  hint,
  disabled,
}: {
  onFiles: (files: File[]) => void
  accept?: string
  multiple?: boolean
  title: ReactNode
  hint?: ReactNode
  disabled?: boolean
}) {
  const [over, setOver] = useState(false)
  return (
    <label
      className={cn(
        'flex cursor-pointer flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed px-4 py-6 text-center text-sm transition-colors',
        over ? 'border-primary bg-primary/5' : 'border-border hover:bg-muted/50',
        disabled && 'pointer-events-none opacity-60',
      )}
      onDragOver={(e) => {
        e.preventDefault()
        setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault()
        setOver(false)
        const files = [...e.dataTransfer.files]
        if (files.length) onFiles(multiple ? files : files.slice(0, 1))
      }}
    >
      <input
        type="file"
        hidden
        accept={accept}
        multiple={multiple}
        onChange={(e) => {
          const files = [...(e.target.files ?? [])]
          e.target.value = ''
          if (files.length) onFiles(files)
        }}
      />
      <span className="font-medium">{title}</span>
      {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
    </label>
  )
}

/** Bộ lọc dạng tab (trạng thái…): cuộn ngang trên màn hẹp thay vì vỡ dòng. */
export function FilterTabs<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[] }) {
  return (
    <div className="-mx-1 max-w-full overflow-x-auto px-1">
      <Tabs value={value} onValueChange={(v) => onChange(v as T)}>
        <TabsList>
          {options.map((o) => (
            <TabsTrigger key={o.value || '_all'} value={o.value}>
              {o.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
    </div>
  )
}

export function SearchBox({ value, onChange, placeholder, className }: { value: string; onChange: (v: string) => void; placeholder: string; className?: string }) {
  return (
    <div className={cn('relative w-full sm:w-72', className)}>
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
      <Input className="pl-9" type="search" placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />
    </div>
  )
}

/** Bảng nhãn – giá trị trong panel chi tiết. */
export function KV({ rows }: { rows: [ReactNode, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(0,9rem)_minmax(0,1fr)] gap-x-4 gap-y-2.5 text-sm">
      {rows.map(([k, v], i) => (
        <div key={i} className="contents">
          <dt className="text-muted-foreground">{k}</dt>
          <dd className="min-w-0 break-words">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

/** Một khối trong panel chi tiết (gạch trên + tiêu đề). */
export function PanelSection({ title, hint, actions, children }: { title: ReactNode; hint?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className="grid gap-3 border-t pt-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">{title}</h3>
        {actions}
      </div>
      {hint && <p className="-mt-1 text-xs text-muted-foreground">{hint}</p>}
      {children}
    </section>
  )
}

/** Khung chữ đơn cách cho hàng đã giao / nội dung khách gửi. */
export function Pre({ children, className }: { children: ReactNode; className?: string }) {
  return <pre className={cn('max-h-72 overflow-auto rounded-xl border bg-muted/40 p-3 font-mono text-xs break-all whitespace-pre-wrap', className)}>{children}</pre>
}

/** Ô số liệu nhỏ trong panel. */
export function MiniStat({ label, value, hint }: { label: ReactNode; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="rounded-xl border bg-muted/30 p-4">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 text-xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-muted-foreground">{hint}</div>}
    </div>
  )
}

