import { useLogout, useMe } from '../api/auth'

export default function DashboardPage() {
  const me = useMe()
  const logout = useLogout()

  return (
    <main className="mx-auto max-w-3xl p-8">
      <header className="flex items-center justify-between gap-4">
        <span>{me.data?.email}</span>
        <button className="underline" disabled={logout.isPending} onClick={() => logout.mutate()}>
          Log out
        </button>
      </header>
      {logout.error && <p role="alert">{logout.error.message}</p>}
      <h1 className="mt-6 text-2xl font-semibold">Dashboard</h1>
      <p>No shipments yet. Tracking arrives in the next milestone.</p>
    </main>
  )
}
