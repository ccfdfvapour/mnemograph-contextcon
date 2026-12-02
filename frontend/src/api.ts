export async function api<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, { method: body === undefined ? 'GET' : 'POST', headers: body === undefined ? undefined : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(30000) })
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`
    try { const error = await response.json(); message = typeof error.detail === 'string' ? error.detail : JSON.stringify(error.detail ?? error) } catch { /* preserve HTTP status */ }
    throw new Error(message)
  }
  return response.json() as Promise<T>
}
