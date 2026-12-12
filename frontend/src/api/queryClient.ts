import { QueryCache, QueryClient } from '@tanstack/react-query'
import { ApiError } from './client'
import { ME_KEY } from '../auth/useAuth'

/** When any request finds the session gone (401), forget the user: the route guards then
 * send them to sign in, with a link back to where they were. */
export function createQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      onError: (error) => {
        if (error instanceof ApiError && error.status === 401) client.setQueryData(ME_KEY, null)
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        // A 4xx will not fix itself; only retry network trouble and 5xx, once.
        retry: (count, error) =>
          count < 1 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  })
  return client
}
