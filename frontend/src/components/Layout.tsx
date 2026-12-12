import { Link, NavLink, Outlet } from 'react-router'
import { useLogout, useMe } from '../api/auth'
import Brand from './Brand'

const link = ({ isActive }: { isActive: boolean }) =>
  `border-b-2 px-1 py-3 text-sm font-semibold tracking-wider uppercase transition-colors ${
    isActive
      ? 'border-signal text-white'
      : 'border-transparent text-paper/70 hover:border-paper/40 hover:text-white'
  }`

/** Header and navigation around every screen that needs a login. */
export default function Layout() {
  const me = useMe()
  const logout = useLogout()
  return (
    <div className="min-h-screen">
      <header className="bg-ink text-paper">
        <div className="hazard h-1.5" aria-hidden="true" />
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-6 gap-y-1 px-4 pt-3 sm:px-8">
          <Link to="/" aria-label="FreeDay home" className="py-1">
            <Brand />
          </Link>
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <span className="font-mono text-paper/80">{me.data?.email}</span>
            <button
              className="rounded-sm border border-paper/40 px-2 py-1 text-xs font-semibold tracking-wider uppercase hover:border-signal hover:text-white disabled:opacity-60"
              disabled={logout.isPending}
              onClick={() => logout.mutate()}
            >
              Log out
            </button>
          </div>
        </div>
        <nav
          aria-label="Main"
          className="mx-auto flex max-w-5xl flex-wrap gap-x-4 px-4 sm:gap-x-6 sm:px-8"
        >
          <NavLink to="/" end className={link}>
            Dashboard
          </NavLink>
          <NavLink to="/shipments" className={link}>
            Shipments
          </NavLink>
          <NavLink to="/rules" className={link}>
            Rules
          </NavLink>
          <NavLink to="/documents" className={link}>
            Documents
          </NavLink>
        </nav>
      </header>
      <div className="mx-auto max-w-5xl px-4 pb-16 sm:px-8">
        {me.data?.is_demo && (
          <p role="status" className="alert-info mt-4 text-sm">
            Demo account, sample data. Everything here is fictional and is deleted after a week.
          </p>
        )}
        {logout.error && (
          <p role="alert" className="alert-error mt-4">
            {logout.error.message}
          </p>
        )}
        <Outlet />
      </div>
    </div>
  )
}
