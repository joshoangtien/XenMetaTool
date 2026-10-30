export function LangCode({ code }: { code: string }) {
  return (
    <span className="inline-grid h-4 min-w-6 place-items-center rounded bg-muted px-1 text-[10px] font-semibold text-muted-foreground uppercase">
      {code}
    </span>
  )
}
