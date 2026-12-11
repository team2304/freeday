import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query'
import { ApiError } from './client'

export const ME_KEY = ['me']

/**
 * One place for server-state defaults. Any 401 means the session is gone (it lasts 7 days):
 * forget the user and everything cached for them, and the route guard sends them to /login.
 */
export function createQueryClient({ retry }: { retry?: false } = {}): QueryClient {
  function onError(error: Error) {
    if (error instanceof ApiError && error.status === 401) {
      // Order matters. The mounted route guard watches the existing "me" query, so set it to null
      // in place. Clearing the whole cache first would leave the guard on a removed query that
      // never hears about the null user: the page then stays on "Loading…" (M2 review).
      client.setQueryData(ME_KEY, null)
      client.removeQueries({ predicate: (query) => query.queryKey[0] !== ME_KEY[0] })
    }
  }
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      queries: {
        // Retrying a 4xx never helps; a sleeping server (5xx, network) is worth a couple of tries.
        retry:
          retry ??
          ((count, error) =>
            !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2),
      },
    },
  })
  return client
}
