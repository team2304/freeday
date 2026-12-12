import { NavLink, Outlet } from 'react-router'
import { useLogout, useMe } from '../api/auth'

const link = ({ isActive }: { isActive: boolean }) =>
  `px-2 py-1 ${isActive ? 'font-semibold underline' : ''}`

/** Header and navigation around every screen that needs a login. */
export default function Layout() {
  const me = useMe()
  const logout = useLogout()
  return (
    <div className="mx-auto max-w-4xl p-4 sm:p-8">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <nav aria-label="Main" className="flex flex-wrap gap-1">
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
        <div className="flex flex-wrap items-center gap-3">
          <span>{me.data?.email}</span>
          <button className="underline" disabled={logout.isPending} onClick={() => logout.mutate()}>
            Log out
          </button>
        </div>
      </header>
      {me.data?.is_demo && (
        <p
          role="status"
          className="mt-3 rounded border border-blue-700 bg-blue-50 p-2 text-blue-900"
        >
          Demo account, sample data. Everything here is fictional and is deleted after a week.
        </p>
      )}
      {logout.error && <p role="alert">{logout.error.message}</p>}
      <Outlet />
    </div>
  )
}
