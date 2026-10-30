import { useTranslation } from 'react-i18next'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from '@/shared/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/components/ui/select'
import { pageNumbers } from '../lib'

const PAGE_SIZES = [25, 50, 100, 200]

type Props = {
  page: number
  pageCount: number
  pageSize: number
  shown: number
  total: number
  onPage: (page: number) => void
  onPageSize: (size: number) => void
}

export function Pagination({ page, pageCount, pageSize, shown, total, onPage, onPageSize }: Props) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t px-4 py-3 text-sm">
      <div className="flex items-center gap-2 text-muted-foreground">
        <span>{t('accounts.perPage')}</span>
        <Select value={String(pageSize)} onValueChange={(v) => onPageSize(Number(v))}>
          <SelectTrigger size="sm" className="w-20 rounded-lg" aria-label={t('accounts.perPage')}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {PAGE_SIZES.map((n) => (
              <SelectItem key={n} value={String(n)}>
                {n}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <span className="tabular-nums">{t('accounts.range', { from: page * pageSize + 1, to: page * pageSize + shown, total })}</span>
      </div>
      <nav className="flex items-center gap-1" aria-label="pagination">
        <Button variant="outline" size="icon-sm" aria-label={t('accounts.prev')} disabled={page === 0} onClick={() => onPage(page - 1)}>
          <ChevronLeft />
        </Button>
        {pageNumbers(page, pageCount).map((n, i) =>
          n === null ? (
            <span key={`gap${i}`} className="px-1 text-muted-foreground">
              …
            </span>
          ) : (
            <Button
              key={n}
              size="icon-sm"
              variant={n === page ? 'default' : 'ghost'}
              aria-current={n === page ? 'page' : undefined}
              className="tabular-nums"
              onClick={() => onPage(n)}
            >
              {n + 1}
            </Button>
          ),
        )}
        <Button variant="outline" size="icon-sm" aria-label={t('accounts.next')} disabled={page >= pageCount - 1} onClick={() => onPage(page + 1)}>
          <ChevronRight />
        </Button>
      </nav>
    </div>
  )
}
