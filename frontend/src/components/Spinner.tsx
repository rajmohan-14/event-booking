export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-3 py-16 text-stone">
      <span className="size-3 animate-pulse rounded-full bg-ink" aria-hidden="true" />
      <span>{label}…</span>
    </div>
  )
}
