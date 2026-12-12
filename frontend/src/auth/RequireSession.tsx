import { Navigate, Outlet } from 'react-router'
import { useMe } from '../api/auth'

/** Route guard. This is only for the user's convenience; the API enforces access. */
export default function RequireSession({ loggedIn }: { loggedIn: boolean }) {
  const me = useMe()

  if (me.isPending) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 p-8">
        <div className="hazard h-1.5 w-32 animate-pulse" aria-hidden="true" />
        <p role="status" className="muted">
          Loading… the first load can take about a minute.
        </p>
      </div>
    )
  }
  if (me.isError) {
    return (
      <div className="mx-auto max-w-md p-8">
        <p role="alert" className="alert-error">
          {me.error.message}
        </p>
        <button className="btn btn-primary mt-4" onClick={() => me.refetch()}>
          Try again
        </button>
      </div>
    )
  }
  if (Boolean(me.data) !== loggedIn) return <Navigate to={loggedIn ? '/login' : '/'} replace />
  return <Outlet />
}
