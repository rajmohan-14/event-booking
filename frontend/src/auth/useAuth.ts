import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { ApiError } from '../api/client'
import { auth } from '../api/endpoints'
import type { LoginRequest, RegisterRequest, User } from '../api/types'

export const ME_KEY = ['me'] as const

/** The signed-in user, from GET /api/auth/me. null = signed out (401). */
async function fetchMe(): Promise<User | null> {
  try {
    return await auth.me()
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

/**
 * Switch the cache to a new user (or none). Every other cached query is dropped, so nothing
 * from the previous user survives, but `me` itself is updated in place, never removed:
 * components already watching it (the header) must see the change at once.
 */
function switchUser(client: QueryClient, user: User | null): void {
  client.removeQueries({ predicate: (query) => query.queryKey[0] !== ME_KEY[0] })
  client.setQueryData(ME_KEY, user)
}

export type AuthStatus = 'loading' | 'signed-in' | 'signed-out'

export function useAuth() {
  const me = useQuery({ queryKey: ME_KEY, queryFn: fetchMe, staleTime: 5 * 60_000 })
  const user = me.data ?? null
  const status: AuthStatus = me.isPending ? 'loading' : user ? 'signed-in' : 'signed-out'
  return { user, status, isAdmin: user?.role === 'admin', error: me.error }
}

export function useLogin() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: LoginRequest) => auth.login(body),
    onSuccess: ({ user }) => switchUser(client, user),
  })
}

export function useRegister() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: RegisterRequest) => auth.register(body),
    onSuccess: ({ user }) => switchUser(client, user),
  })
}

export function useLogout() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      try {
        await auth.logout()
      } catch (error) {
        // 401: the session had already expired, so the user is signed out anyway.
        if (!(error instanceof ApiError && error.status === 401)) throw error
      }
    },
    onSuccess: () => switchUser(client, null),
  })
}
