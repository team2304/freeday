import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from './client'
import type { ContainerRow, Port, Rule, ShipmentDetail, Shipment, Status, Container } from './types'

export type SortOrder = 'urgency' | 'last_free_day' | 'cost'

export function useContainers(status: Status | '', sort: SortOrder) {
  const query = new URLSearchParams({ sort })
  if (status) query.set('status', status)
  return useQuery({
    queryKey: ['containers', status, sort],
    queryFn: () => api<ContainerRow[]>(`/containers?${query}`),
  })
}

export const usePorts = () =>
  useQuery({ queryKey: ['ports'], queryFn: () => api<Port[]>('/ports'), staleTime: Infinity })

export const useShipments = () =>
  useQuery({ queryKey: ['shipments'], queryFn: () => api<Shipment[]>('/shipments') })

export const useShipment = (id: string) =>
  useQuery({ queryKey: ['shipment', id], queryFn: () => api<ShipmentDetail>(`/shipments/${id}`) })

export const useRules = () =>
  useQuery({ queryKey: ['rules'], queryFn: () => api<Rule[]>('/rules') })

/**
 * A write that refreshes everything that may show its result, so the dashboard is current
 * without reloading. Invalidating by prefix is cheap: only mounted queries refetch.
 */
export function useWrite<Body, Result = unknown>(
  method: 'POST' | 'PATCH' | 'DELETE',
  path: (body: Body) => string,
  { body }: { body?: (input: Body) => unknown } = {},
) {
  const queryClient = useQueryClient()
  return useMutation<Result, ApiError, Body>({
    mutationFn: (input) => api<Result>(path(input), { method, body: body?.(input) }),
    onSuccess: () => {
      for (const key of ['containers', 'shipments', 'shipment', 'rules']) {
        queryClient.invalidateQueries({ queryKey: [key] })
      }
    },
  })
}

export type { Container }
