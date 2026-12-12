import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { z } from 'zod'
import { ApiError } from '../api/client'
import { useLogin } from '../auth/useAuth'
import { Button } from '../components/Button'
import { ErrorNotice } from '../components/ErrorNotice'
import { Field, Input } from '../components/Field'
import { safeNext } from '../lib/redirect'

const schema = z.object({
  email: z.string().trim().min(1, 'Enter your email address.'),
  password: z.string().min(1, 'Enter your password.'),
})
type Values = z.infer<typeof schema>

export function LoginPage() {
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const navigate = useNavigate()
  const login = useLogin()
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: '', password: '' } })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await login.mutateAsync(values)
      navigate(next, { replace: true })
    } catch {
      // shown below from login.error
    }
  })

  const wrongCredentials = login.error instanceof ApiError && login.error.code === 'INVALID_CREDENTIALS'

  return (
    <section className="mx-auto max-w-md py-8">
      <h1 className="text-4xl font-medium">Sign in</h1>
      <p className="mt-2 text-stone">Book seats and manage your tickets.</p>
      <form onSubmit={onSubmit} noValidate className="mt-8 flex flex-col gap-5">
        {login.error && (
          wrongCredentials ? (
            <p role="alert" className="rounded-sm border border-danger/40 bg-paper p-4">
              That email and password don't match an account. Check them and try again.
            </p>
          ) : (
            <ErrorNotice error={login.error} />
          )
        )}
        <Field label="Email" error={errors.email?.message}>
          {(a11y) => <Input {...a11y} type="email" autoComplete="email" {...form.register('email')} />}
        </Field>
        <Field label="Password" error={errors.password?.message}>
          {(a11y) => (
            <Input {...a11y} type="password" autoComplete="current-password" {...form.register('password')} />
          )}
        </Field>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>
      <p className="mt-6 text-stone">
        New here?{' '}
        <Link to={`/register${next === '/events' ? '' : `?next=${encodeURIComponent(next)}`}`} className="text-ink underline underline-offset-4">
          Create an account
        </Link>
      </p>
    </section>
  )
}
