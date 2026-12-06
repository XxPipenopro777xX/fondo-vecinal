import { useEffect, useState } from 'react'
import { api, clp, fecha } from '../api'
import type { EstadoPostulacion, MatchResponse, ResultadoMatch } from '../types'

interface Props {
  organizacionId: number
  fechaReferencia: string
  onSelectFondo: (id: number) => void
}

type Filtro = 'todos' | EstadoPostulacion

const FILTROS: { id: Filtro; label: string }[] = [
  { id: 'todos', label: 'Todos' },
  { id: 'abierta', label: 'Disponibles' },
  { id: 'proxima', label: 'Abren pronto' },
  { id: 'cerrada', label: 'No disponibles (cerrados)' },
  { id: 'sin_fecha', label: 'Sin fecha publicada' },
]

const pasaFiltro = (r: ResultadoMatch, f: Filtro) => f === 'todos' || r.estado_postulacion === f

const FOCO =
  'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700'

function Urgencia({ dias, estado }: { dias: number | null; estado: EstadoPostulacion }) {
  let cls = 'bg-gray-100 text-gray-800'
  let txt = 'sin fecha'
  if (estado === 'proxima') {
    cls = 'bg-sky-100 text-sky-900'
    txt = 'abre pronto'
  } else if (dias != null) {
    if (dias <= 7) cls = 'bg-red-100 text-red-800'
    else if (dias <= 21) cls = 'bg-amber-100 text-amber-900'
    else cls = 'bg-green-100 text-green-800'
    txt = dias < 0 ? 'cerrado' : dias === 0 ? 'cierra hoy' : `cierra en ${dias} ${dias === 1 ? 'día' : 'días'}`
  }
  return <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${cls}`}>{txt}</span>
}

function Tarjeta({ r, onSelectFondo }: { r: ResultadoMatch; onSelectFondo: (id: number) => void }) {
  const f = r.fondo
  return (
    <li className="rounded-lg border border-gray-300 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-lg font-semibold text-gray-900">{f.nombre}</h3>
          <p className="text-sm text-gray-700">{f.institucion}</p>
        </div>
        <Urgencia dias={r.dias_para_cierre} estado={r.estado_postulacion} />
      </div>

      <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm text-gray-800">
        <div>
          <dt className="inline text-gray-600">Monto máximo: </dt>
          <dd className="inline font-medium">{clp(f.monto_max)}</dd>
        </div>
        <div>
          <dt className="inline text-gray-600">Cierre: </dt>
          <dd className="inline font-medium">{fecha(f.fecha_fin)}</dd>
        </div>
      </dl>

      {f.confianza < 0.7 && (
        <p className="mt-2 inline-block rounded bg-yellow-100 px-2 py-0.5 text-xs font-medium text-yellow-900">
          dato con baja confianza
        </p>
      )}

      {(r.motivos.length > 0 || r.bloqueos.length > 0) && (
        <ul className="mt-3 space-y-1 text-sm">
          {r.motivos.map((m, i) => (
            <li key={'m' + i} className="flex gap-2 text-gray-900">
              <span aria-hidden="true" className="font-bold text-green-700">✓</span>
              <span className="sr-only">Cumple: </span>
              {m}
            </li>
          ))}
          {r.bloqueos.map((b, i) => (
            <li key={'b' + i} className="flex gap-2 text-gray-900">
              <span aria-hidden="true" className="font-bold text-red-700">✕</span>
              <span className="sr-only">Bloqueo: </span>
              {b}
            </li>
          ))}
        </ul>
      )}

      {r.por_verificar.length > 0 && (
        <p className="mt-2 text-sm text-gray-600">
          por verificar: {r.por_verificar.length} {r.por_verificar.length === 1 ? 'requisito' : 'requisitos'}
        </p>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-4">
        <button
          type="button"
          onClick={() => onSelectFondo(f.id)}
          className={`rounded-md bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 ${FOCO}`}
        >
          Ver ficha y requisitos
        </button>
        <a
          href={f.fuente_url}
          target="_blank"
          rel="noopener noreferrer"
          className={`text-sm text-blue-800 underline hover:text-blue-950 ${FOCO}`}
        >
          Fuente
        </a>
      </div>
    </li>
  )
}

export default function RadarFondos({ organizacionId, fechaReferencia, onSelectFondo }: Props) {
  const [data, setData] = useState<MatchResponse | null>(null)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [abierto, setAbierto] = useState(false)
  const [filtro, setFiltro] = useState<Filtro>('todos')

  useEffect(() => {
    let vigente = true
    setCargando(true)
    setError(null)
    api
      .match(organizacionId, fechaReferencia)
      .then((d) => vigente && setData(d))
      .catch((e: unknown) => vigente && setError(e instanceof Error ? e.message : 'Error desconocido'))
      .finally(() => vigente && setCargando(false))
    return () => {
      vigente = false
    }
  }, [organizacionId, fechaReferencia])

  if (cargando && !data) {
    return <p role="status" className="p-4 text-gray-700">Cargando fondos…</p>
  }
  if (error) {
    return (
      <div role="alert" className="rounded-lg border border-red-300 bg-red-50 p-4 text-red-900">
        No se pudo cargar el radar de fondos: {error}
      </div>
    )
  }
  if (!data) return null

  const conteo = (f: Filtro) => data.resultados.filter((r) => pasaFiltro(r, f)).length
  const visibles = data.resultados.filter((r) => pasaFiltro(r, filtro))
  const si = visibles.filter((r) => r.califica)
  const no = visibles.filter((r) => !r.califica)

  return (
    <section aria-busy={cargando} aria-label="Radar de fondos">
      <header className="mb-4">
        <h2 className="text-3xl font-bold text-gray-900">
          Calificas a {data.califica_n} {data.califica_n === 1 ? 'fondo' : 'fondos'}
        </h2>
        <p className="text-gray-700">
          de {data.total} revisados al {fecha(data.fecha_referencia)}
        </p>
      </header>

      <div role="group" aria-label="Filtrar por disponibilidad" className="mb-4 flex flex-wrap gap-2">
        {FILTROS.filter((f) => f.id === 'todos' || conteo(f.id) > 0 || f.id === 'abierta').map((f) => (
          <button
            key={f.id}
            type="button"
            aria-pressed={filtro === f.id}
            onClick={() => setFiltro(f.id)}
            className={`rounded-full border px-3 py-1 text-sm font-medium ${FOCO} ${
              filtro === f.id
                ? 'border-gray-900 bg-gray-900 text-white'
                : 'border-gray-300 bg-white text-gray-800 hover:bg-gray-100'
            }`}
          >
            {f.label} ({conteo(f.id)})
          </button>
        ))}
      </div>

      {si.length === 0 && filtro === 'todos' && (() => {
        const soloPlazo = no.filter(
          (r) => r.bloqueos.length > 0 && r.bloqueos.every((b) => b.startsWith('Postulación cerrada')),
        )
        return (
          <div className="mb-4 rounded-lg border border-sky-200 bg-sky-50 p-4 text-sm text-sky-900">
            <p className="font-semibold">No hay fondos con postulación abierta para tu perfil a esta fecha.</p>
            {soloPlazo.length > 0 && (
              <p className="mt-1">
                Cumples el perfil de {soloPlazo.length} {soloPlazo.length === 1 ? 'fondo' : 'fondos'} cuya postulación
                ya cerró: revisa sus requisitos para prepararte para la próxima convocatoria.
              </p>
            )}
          </div>
        )
      })()}

      <ul className="space-y-4">
        {si.map((r) => (
          <Tarjeta key={r.fondo.id} r={r} onSelectFondo={onSelectFondo} />
        ))}
      </ul>

      {no.length > 0 && (
        <div className="mt-6">
          <button
            type="button"
            aria-expanded={abierto || si.length === 0}
            aria-controls="no-calificas"
            onClick={() => setAbierto((v) => !v)}
            className={`rounded-md border border-gray-400 bg-white px-4 py-2 text-sm font-semibold text-gray-900 hover:bg-gray-100 ${FOCO}`}
          >
            {abierto ? '▾' : '▸'} No calificas ({no.length})
          </button>
          {(abierto || si.length === 0) && (
            <ul id="no-calificas" className="mt-4 space-y-4">
              {no.map((r) => (
                <Tarjeta key={r.fondo.id} r={r} onSelectFondo={onSelectFondo} />
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}
