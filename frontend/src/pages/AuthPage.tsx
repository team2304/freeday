import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useSignIn } from '../api/auth'
import HealthStatus from '../HealthStatus'

const MODES = {
  login: {
    title: 'Log in',
    button: 'Log in',
    other: { to: '/register', text: 'Create an account' },
    autoComplete: 'current-password',
  },
  register: {
    title: 'Create account',
    button: 'Create account',
    other: { to: '/login', text: 'I already have an account' },
    autoComplete: 'new-password',
  },
}

function Field(props: {
  name: string
  label: string
  type: string
  autoComplete: string
  value: string
  onChange: (value: string) => void
  error?: string
}) {
  const { name, label, error, onChange, ...input } = props
  return (
    <div>
      <label htmlFor={name} className="block font-medium">
        {label}
      </label>
      <input
        {...input}
        id={name}
        name={name}
        required
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${name}-error` : undefined}
        onChange={(event) => onChange(event.target.value)}
        className="w-full rounded border border-gray-400 px-3 py-2"
      />
      {error && (
        <p id={`${name}-error`} className="text-sm text-red-700">
          {error}
        </p>
      )}
    </div>
  )
}

export default function AuthPage({ mode }: { mode: keyof typeof MODES }) {
  const { title, button, other, autoComplete } = MODES[mode]
  // Client state: what is being typed. It never goes into the query cache.
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const signIn = useSignIn(mode)

  function submit(event: FormEvent) {
    event.preventDefault()
    signIn.mutate({ email, password })
  }

  return (
    <main className="mx-auto max-w-sm space-y-4 p-8">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {/* noValidate: the server is the one place that decides what is valid. */}
      <form onSubmit={submit} noValidate className="space-y-4">
        {signIn.error && (
          <p role="alert" className="rounded border border-red-700 p-2 text-red-700">
            {signIn.error.message}
          </p>
        )}
        <Field
          name="email"
          label="Email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={setEmail}
          error={signIn.error?.fields.email}
        />
        <Field
          name="password"
          label="Password"
          type="password"
          autoComplete={autoComplete}
          value={password}
          onChange={setPassword}
          error={signIn.error?.fields.password}
        />
        {mode === 'register' && <p className="text-sm text-gray-600">At least 10 characters.</p>}
        <button
          type="submit"
          disabled={signIn.isPending}
          className="w-full rounded bg-blue-700 px-3 py-2 text-white disabled:opacity-60"
        >
          {signIn.isPending ? 'Please wait…' : button}
        </button>
      </form>
      <Link to={other.to} className="block underline">
        {other.text}
      </Link>
      <p className="text-sm text-gray-600">
        This runs on free hosting: the first load after a quiet spell can take about a minute.
      </p>
      <HealthStatus />
    </main>
  )
}
