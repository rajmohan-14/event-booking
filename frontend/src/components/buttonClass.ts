export type Variant = 'primary' | 'secondary' | 'quiet' | 'danger'

const VARIANTS: Record<Variant, string> = {
  // Lime is the only action colour; the ink border keeps it visible on ivory.
  primary: 'bg-lime text-ink border border-ink hover:bg-ink hover:text-lime',
  secondary: 'bg-transparent text-ink border border-ink hover:bg-ink hover:text-ivory',
  quiet: 'bg-transparent text-ink underline underline-offset-4 decoration-1 hover:decoration-2 px-0',
  danger: 'bg-transparent text-danger border border-danger hover:bg-danger hover:text-paper',
}

export function buttonClass(variant: Variant = 'primary', extra = ''): string {
  return [
    'inline-flex items-center justify-center gap-2 rounded-sm px-4 py-2.5 font-display text-sm font-medium',
    'transition-colors disabled:cursor-not-allowed disabled:border-line disabled:bg-line disabled:text-stone',
    VARIANTS[variant],
    extra,
  ].join(' ')
}

