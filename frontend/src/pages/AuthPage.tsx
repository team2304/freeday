import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useDemo, useSignIn } from '../api/auth'
import Brand from '../components/Brand'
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

/** The left panel: what the app does, as three lines of a manifest. */
function Pitch() {
  const steps = [
    ['01', 'Upload the Bill of Lading'],
    ['02', 'Check what was read, then confirm'],
    ['03', 'See which boxes start costing money'],
  ]
  return (
    <section className="relative flex flex-col justify-between overflow-hidden bg-ink p-8 text-paper sm:p-12">
      <div className="hazard absolute inset-x-0 top-0 h-2" aria-hidden="true" />
      <Brand />
      <div className="my-10">
        <p className="font-display text-5xl leading-[0.95] font-extrabold tracking-wide uppercase sm:text-6xl">
          Know before the <span className="text-signal">free days</span> run out.
        </p>
        <p className="mt-4 max-w-md text-paper/75">
          FreeDay tracks every container from discharge to gate-out and shows the demurrage clock,
          so nothing sits at the port costing money unnoticed.
        </p>
      </div>
      <ol className="space-y-3 border-t border-paper/20 pt-6">
        {steps.map(([n, text]) => (
          <li key={n} className="flex items-baseline gap-4">
            <span className="font-mono text-sm text-signal">{n}</span>
            <span className="text-sm tracking-wide text-paper/90">{text}</span>
          </li>
        ))}
      </ol>
    </section>
  )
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
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <Pitch />
      <main className="flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-sm space-y-6">
          <div>
            <p className="eyebrow">{mode === 'login' ? 'Welcome back' : 'New here'}</p>
            <h1 className="mt-1 text-4xl font-extrabold">{title}</h1>
          </div>
          {/* noValidate: the server is the one place that decides what is valid. */}
          <form onSubmit={submit} noValidate className="space-y-4">
            {signIn.error && (
              <p role="alert" className="alert-error">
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
            {mode === 'register' && <p className="muted">At least 10 characters.</p>}
            <button type="submit" disabled={signIn.isPending} className="btn btn-primary w-full">
              {signIn.isPending ? 'Please wait…' : button}
            </button>
          </form>
          <div className="relative text-center">
            <span className="absolute inset-x-0 top-1/2 border-t border-rule" aria-hidden="true" />
            <span className="eyebrow relative bg-paper px-3">or</span>
          </div>
          <div className="space-y-2">
            <button
              type="button"
              onClick={() => demo.mutate()}
              disabled={demo.isPending}
              className="btn btn-secondary w-full"
            >
              {demo.isPending ? 'Setting up the demo…' : 'Try demo'}
            </button>
            <p className="muted">No sign-up: a temporary account with fictional sample data.</p>
            {demo.error && (
              <p role="alert" className="alert-error">
                {demo.error.message}
              </p>
            )}
          </div>
          <Link to={other.to} className="link block font-semibold">
            {other.text}
          </Link>
          <div className="space-y-1 border-t border-rule pt-4">
            <p className="muted">
              This runs on free hosting: the first load after a quiet spell can take about a minute.
            </p>
            <HealthStatus />
          </div>
        </div>
      </main>
    </div>
  )
}
