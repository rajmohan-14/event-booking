import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { z } from 'zod'
import { ApiError } from '../api/client'
import { useRegister } from '../auth/useAuth'
import { Button } from '../components/Button'
import { ErrorNotice } from '../components/ErrorNotice'
import { Field, Input } from '../components/Field'
import { applyServerErrors } from '../lib/formErrors'
import { safeNext } from '../lib/redirect'

// The same limits the API enforces (ADR-020): 8 to 128 characters, no composition rules.
const schema = z.object({
  full_name: z.string().trim().min(1, 'Enter your name.').max(100, 'Use at most 100 characters.'),
  email: z.string().trim().min(1, 'Enter your email address.').email('Enter a valid email address.'),
  password: z.string().min(8, 'Use at least 8 characters.').max(128, 'Use at most 128 characters.'),
})
type Values = z.infer<typeof schema>
const FIELDS = ['full_name', 'email', 'password'] as const

export function RegisterPage() {
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const navigate = useNavigate()
  const register = useRegister()
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { full_name: '', email: '', password: '' },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await register.mutateAsync(values)
      navigate(next, { replace: true })
    } catch (error) {
      if (error instanceof ApiError && error.code === 'EMAIL_ALREADY_REGISTERED') {
        form.setError('email', { message: 'An account with this email already exists. Sign in instead.' })
      } else if (error instanceof ApiError && error.code === 'EMAIL_DOMAIN_RESERVED') {
        form.setError('email', { message: error.message })
      } else {
        applyServerErrors(error, form.setError, FIELDS)
      }
    }
  })

  const handled =
    register.error instanceof ApiError &&
    (['EMAIL_ALREADY_REGISTERED', 'EMAIL_DOMAIN_RESERVED'].includes(register.error.code) ||
      register.error.errors.length > 0)

  return (
    <section className="mx-auto max-w-md py-8">
      <h1 className="text-4xl font-medium">Create an account</h1>
      <p className="mt-2 text-stone">You'll be signed in straight away.</p>
      <form onSubmit={onSubmit} noValidate className="mt-8 flex flex-col gap-5">
        {register.error && !handled && <ErrorNotice error={register.error} />}
        <Field label="Your name" error={errors.full_name?.message}>
          {(a11y) => <Input {...a11y} autoComplete="name" {...form.register('full_name')} />}
        </Field>
        <Field label="Email" error={errors.email?.message}>
          {(a11y) => <Input {...a11y} type="email" autoComplete="email" {...form.register('email')} />}
        </Field>
        <Field label="Password" error={errors.password?.message} hint="At least 8 characters.">
          {(a11y) => (
            <Input {...a11y} type="password" autoComplete="new-password" {...form.register('password')} />
          )}
        </Field>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? 'Creating your account…' : 'Create account'}
        </Button>
      </form>
      <p className="mt-6 text-stone">
        Already have an account?{' '}
        <Link to="/login" className="text-ink underline underline-offset-4">
          Sign in
        </Link>
      </p>
    </section>
  )
}
