import { Navigate, Outlet } from 'react-router'
import { useMe } from '../api/auth'

/** Route guard. This is only for the user's convenience; the API enforces access. */
export default function RequireSession({ loggedIn }: { loggedIn: boolean }) {
  const me = useMe()

  if (me.isPending) {
    return (
      <p role="status" className="p-8">
        Loading… the first load can take about a minute.
      </p>
    )
  }
  if (me.isError) {
    return (
      <div className="p-8">
        <p role="alert">{me.error.message}</p>
        <button className="mt-2 underline" onClick={() => me.refetch()}>
          Try again
        </button>
      </div>
    )
  }
  if (Boolean(me.data) !== loggedIn) return <Navigate to={loggedIn ? '/login' : '/'} replace />
  return <Outlet />
}
