import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { User } from './auth'
import { api, ApiError } from './client'
import { ME_KEY } from './queryClient'

export type JobStatus = 'queued' | 'processing' | 'needs_review' | 'confirmed' | 'failed'

export type DocumentRow = {
  id: number
  filename: string
  size: number
  pages: number
  shipment_id: number | null
  created_at: string
  job_id: number | null
  status: JobStatus | null
  error_code: string | null
}

/** What the LLM read. Untrusted: shown as text in inputs and only saved after the person confirms. */
export type ExtractedFields = {
  bl_number?: string | null
  carrier?: string | null
  vessel?: string | null
  voyage?: string | null
  pol_code?: string | null
  pod_code?: string | null
  containers?: { number?: string | null; iso_type?: string | null }[] | null
}

export type Job = {
  id: number
  document_id: number
  status: JobStatus
  attempts: number
  error_code: string | null
  message: string | null
  model: string | null
  prompt_version: string | null
  fields: ExtractedFields | null
  warnings: { field: string; message: string }[] | null
}

export const STATUS_WORDS: Record<JobStatus, string> = {
  queued: 'Waiting to be read',
  processing: 'Being read now',
  needs_review: 'Ready for your review',
  confirmed: 'Confirmed',
  failed: 'Could not be read',
}

export const useDocuments = () =>
  useQuery({ queryKey: ['documents'], queryFn: () => api<DocumentRow[]>('/documents') })

/** Asks again every 2 seconds while the worker has the job, and stops once it is done. */
export const useJob = (id: string) =>
  useQuery({
    queryKey: ['job', id],
    queryFn: () => api<Job>(`/jobs/${id}`),
    refetchInterval: (query) => {
      const status = query.state.data?.status
      return status === 'queued' || status === 'processing' ? 2000 : false
    },
  })

function useRefresh() {
  const queryClient = useQueryClient()
  return () => {
    for (const key of ['documents', 'job', 'containers', 'shipments', 'shipment']) {
      queryClient.invalidateQueries({ queryKey: [key] })
    }
  }
}

export function useUpload() {
  const refresh = useRefresh()
  return useMutation<{ document_id: number; job_id: number; duplicate: boolean }, ApiError, File>({
    mutationFn: (file) => {
      const form = new FormData()
      form.append('file', file)
      return api('/documents', { method: 'POST', body: form })
    },
    onSuccess: refresh,
  })
}

export function useRedeemInvite() {
  const queryClient = useQueryClient()
  return useMutation<User, ApiError, string>({
    mutationFn: (code) => api<User>('/auth/invite', { method: 'POST', body: { code } }),
    onSuccess: (user) => queryClient.setQueryData(ME_KEY, user),
  })
}

export type ConfirmBody = {
  carrier: string
  bl_number: string
  vessel: string | null
  voyage: string | null
  pol_code: string | null
  pod_code: string | null
  containers: { number: string; iso_type: string | null; discharge_date: string | null }[]
}

export function useConfirm(jobId: number) {
  const refresh = useRefresh()
  return useMutation<{ shipment_id: number }, ApiError, ConfirmBody>({
    mutationFn: (body) => api(`/jobs/${jobId}/confirm`, { method: 'POST', body }),
    onSuccess: refresh,
  })
}

export function useRetry(jobId: number) {
  const refresh = useRefresh()
  return useMutation<Job, ApiError>({
    mutationFn: () => api<Job>(`/jobs/${jobId}/retry`, { method: 'POST' }),
    onSuccess: refresh,
  })
}
