import type {
  AdjudicacionesResponse, Calendario, Checklist, Config, Fondo, FondoDetalle, MatchResponse,
  NormasResponse, Organizacion, PerfilIn,
} from './types'

export const API = '/api'

export async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(API + path)
  if (!res.ok) {
    throw new Error(`HTTP ${res.status} al pedir ${path}`)
  }
  return (await res.json()) as T
}

async function postJSON<T>(path: string, body: unknown, method: 'POST' | 'PUT' = 'POST'): Promise<T> {
  const res = await fetch(API + path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`HTTP ${res.status} al pedir ${path}`)
  return (await res.json()) as T
}

const qs = (p: Record<string, string | number | boolean | undefined | null>) => {
  const s = new URLSearchParams()
  for (const [k, v] of Object.entries(p)) if (v !== undefined && v !== null && v !== '') s.set(k, String(v))
  const t = s.toString()
  return t ? `?${t}` : ''
}

export const api = {
  config: () => getJSON<Config>('/config'),
  organizaciones: () => getJSON<Organizacion[]>('/organizaciones'),
  crearOrganizacion: (p: PerfilIn) => postJSON<Organizacion>('/organizaciones', p),
  actualizarOrganizacion: (id: number, p: PerfilIn) => postJSON<Organizacion>(`/organizaciones/${id}`, p, 'PUT'),
  fondos: (p: { comuna?: string; abiertos?: boolean; fecha_referencia?: string } = {}) =>
    getJSON<Fondo[]>('/fondos' + qs(p)),
  fondo: (id: number) => getJSON<FondoDetalle>(`/fondos/${id}`),
  match: (organizacion_id: number, fecha_referencia?: string) =>
    postJSON<MatchResponse>('/match', { organizacion_id, fecha_referencia }),
  checklist: (fondoId: number, organizacion_id?: number) =>
    getJSON<Checklist>(`/fondos/${fondoId}/checklist` + qs({ organizacion_id })),
  calendario: (p: { organizacion_id?: number; fecha_referencia?: string; solo_califica?: boolean }) =>
    getJSON<Calendario>('/calendario' + qs(p)),
  normas: (ley: string, articulo?: string) => getJSON<NormasResponse>('/normas' + qs({ ley, articulo })),
  adjudicaciones: (p: { comuna?: string; adjudicado?: boolean; limit?: number } = {}) =>
    getJSON<AdjudicacionesResponse>('/adjudicaciones' + qs(p)),
}

// Formato común
export const clp = (n: number | null | undefined) =>
  n == null ? '—' : n.toLocaleString('es-CL', { style: 'currency', currency: 'CLP', maximumFractionDigits: 0 })

export const fecha = (iso: string | null | undefined) =>
  iso ? new Date(iso + 'T12:00:00').toLocaleDateString('es-CL', { day: '2-digit', month: 'short', year: 'numeric' }) : '—'
