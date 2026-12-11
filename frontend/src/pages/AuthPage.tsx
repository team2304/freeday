import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useDemo, useSignIn } from '../api/auth'
import Field from '../components/Field'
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

export default function AuthPage({ mode }: { mode: keyof typeof MODES }) {
  const { title, button, other, autoComplete } = MODES[mode]
  // Client state: what is being typed. It never goes into the query cache.
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const signIn = useSignIn(mode)
  const demo = useDemo()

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
          required
          label="Email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={setEmail}
          error={signIn.error?.fields.email}
        />
        <Field
          name="password"
          required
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
      <div className="space-y-1 border-t border-gray-300 pt-4">
        <button
          type="button"
          onClick={() => demo.mutate()}
          disabled={demo.isPending}
          className="w-full rounded border border-blue-700 px-3 py-2 text-blue-700 disabled:opacity-60"
        >
          {demo.isPending ? 'Setting up the demo…' : 'Try demo'}
        </button>
        <p className="text-sm text-gray-600">
          No sign-up: a temporary account with fictional sample data.
        </p>
        {demo.error && (
          <p role="alert" className="text-red-700">
            {demo.error.message}
          </p>
        )}
      </div>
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
