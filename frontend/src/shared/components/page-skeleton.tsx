import { Skeleton } from '@/shared/components/ui/skeleton'

/** Suspense fallback while a module chunk loads — same frame as a real page so nothing jumps. */
export function PageSkeleton() {
  return (
    <div aria-busy="true" className="flex flex-col gap-6">
      <div className="space-y-2">
        <Skeleton className="h-7 w-48 rounded-lg" />
        <Skeleton className="h-4 w-72 rounded-lg" />
      </div>
      <Skeleton className="h-64 w-full rounded-2xl" />
    </div>
  )
}
