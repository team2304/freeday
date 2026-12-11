export class ApiError extends Error {
  status: number
  /** Validation messages by field name, from a 422 response. */
  fields: Record<string, string>

  constructor(status: number, message: string, fields: Record<string, string> = {}) {
    super(message)
    this.status = status
    this.fields = fields
  }
}

type Detail = string | { loc: (string | number)[]; msg: string }[]

const UNREACHABLE = 'Cannot reach the server.'

function toApiError(status: number, detail: Detail | undefined): ApiError {
  if (typeof detail === 'string') return new ApiError(status, detail)
  if (Array.isArray(detail)) {
    const fields = Object.fromEntries(detail.map((e) => [String(e.loc.at(-1)), e.msg]))
    return new ApiError(status, 'Please check the highlighted fields.', fields)
  }
  return new ApiError(status, UNREACHABLE)
}

/** Call the API. The session cookie is sent by the browser because it is the same origin. */
export async function api<T>(
  path: string,
  { method = 'GET', body }: { method?: string; body?: unknown } = {},
): Promise<T> {
  const headers: Record<string, string> = {}
  // The server rejects state-changing requests without this header (CSRF protection).
  if (method !== 'GET') headers['X-FreeDay-CSRF'] = '1'
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, UNREACHABLE)
  }
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => undefined)
  if (!response.ok) throw toApiError(response.status, data?.detail)
  return data as T
}
