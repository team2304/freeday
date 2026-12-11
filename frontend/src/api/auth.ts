import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from './client'
import { ME_KEY } from './queryClient'

export type User = { id: number; email: string; is_demo: boolean; can_extract: boolean }
export type Credentials = { email: string; password: string }

const ME = ME_KEY

/** The logged-in user, or null. Server state: the cache is the only copy in the browser. */
export function useMe() {
  return useQuery({
    queryKey: ME,
    queryFn: async () => {
      try {
        return await api<User>('/auth/me')
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null
        throw error
      }
    },
  })
}

export function useSignIn(action: 'login' | 'register') {
  const queryClient = useQueryClient()
  return useMutation<User, ApiError, Credentials>({
    mutationFn: (body) => api<User>(`/auth/${action}`, { method: 'POST', body }),
    onSuccess: (user) => queryClient.setQueryData(ME, user),
  })
}

/** Sign in to a throwaway account with sample data. */
export function useDemo() {
  const queryClient = useQueryClient()
  return useMutation<User, ApiError>({
    mutationFn: () => api<User>('/auth/demo', { method: 'POST' }),
    onSuccess: (user) => queryClient.setQueryData(ME, user),
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation<void, ApiError>({
    mutationFn: () => api<void>('/auth/logout', { method: 'POST' }),
    onSuccess: () => {
      queryClient.setQueryData(ME, null)
      // Drop everything else so the next account never sees this one's data.
      queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== ME[0] })
    },
  })
}
