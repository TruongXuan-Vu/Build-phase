import { QueryClient, queryOptions, useQuery } from '@tanstack/react-query'
import { api, ApiError, type Ok, type Op, type OptArg, type PathsWith } from './client.ts'

export const REFRESH_MS = 15_000

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: 'always',
      refetchInterval: REFRESH_MS,
      retry: (n, e) => n < 1 && e instanceof ApiError && (e.status === 0 || e.status >= 500),
    },
  },
})

export function apiQuery<P extends PathsWith<'get'>>(path: P, ...args: OptArg<Op<P, 'get'>>) {
  return queryOptions({
    queryKey: [path, args[0] ?? null],
    queryFn: () => api.get(path, ...args) as Promise<Ok<Op<P, 'get'>>>,
  })
}

export const useApi = <P extends PathsWith<'get'>>(path: P, ...args: OptArg<Op<P, 'get'>>) => useQuery(apiQuery(path, ...args))

export const refetchAll = () => queryClient.invalidateQueries()
