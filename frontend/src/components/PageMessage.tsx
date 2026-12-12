import type { ReactNode } from 'react'

/** A whole-page state: empty, forbidden or not found. Says what to do next. */
export function PageMessage({
  title,
  children,
  action,
}: {
  title: string
  children?: ReactNode
  action?: ReactNode
}) {
  return (
    <section className="max-w-xl py-16">
      <h1 className="text-3xl font-medium">{title}</h1>
      {children && <p className="mt-3 text-lg text-stone">{children}</p>}
      {action && <div className="mt-6">{action}</div>}
    </section>
  )
}
