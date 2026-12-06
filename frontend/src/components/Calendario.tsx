import { useEffect, useMemo, useState } from 'react'
import { api, fecha } from '../api'
import type { Calendario as CalendarioData, Etapa, EventoCalendario } from '../types'

interface Props {
  organizacionId: number
  fechaReferencia: string
  onSelectFondo: (id: number) => void
}

const ETAPAS: Record<Etapa, string> = {
  postulacion: 'Postulación',
  subsanacion: 'Subsanación',
  evaluacion: 'Evaluación',
  adjudicacion: 'Adjudicación',
  rendicion: 'Rendición',
}

const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
  'septiembre', 'octubre', 'noviembre', 'diciembre']

const DIA_MS = 86_400_000
const aMs = (iso: string) => new Date(iso + 'T12:00:00').getTime()
const fechaClave = (e: EventoCalendario) => e.fecha_fin ?? e.fecha_inicio
const diasHasta = (iso: string, ref: string) => Math.round((aMs(iso) - aMs(ref)) / DIA_MS)

function rangoTexto(e: EventoCalendario) {
  if (e.fecha_inicio && e.fecha_fin && e.fecha_inicio !== e.fecha_fin) {
    return `${fecha(e.fecha_inicio)} – ${fecha(e.fecha_fin)}`
  }
  return fecha(e.fecha_fin ?? e.fecha_inicio)
}

interface GrupoDia {
  clave: string
  fondoId: number
  fondo: string
  fecha: string | null
  eventos: EventoCalendario[]
}
interface GrupoMes {
  titulo: string
  dias: GrupoDia[]
}

export default function Calendario({ organizacionId, fechaReferencia, onSelectFondo }: Props) {
  const [data, setData] = useState<CalendarioData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let vivo = true
    setData(null)
    setError(null)
    api.calendario({ organizacion_id: organizacionId, fecha_referencia: fechaReferencia })
      .then((d) => { if (vivo) setData(d) })
      .catch((e: unknown) => { if (vivo) setError(e instanceof Error ? e.message : 'Error desconocido') })
    return () => { vivo = false }
  }, [organizacionId, fechaReferencia])

  const meses = useMemo<GrupoMes[]>(() => {
    if (!data) return []
    const ordenados = [...data.eventos].sort((a, b) =>
      (fechaClave(a) ?? '9999').localeCompare(fechaClave(b) ?? '9999'))
    const res: GrupoMes[] = []
    for (const e of ordenados) {
      const f = fechaClave(e)
      const titulo = f
        ? `${MESES[Number(f.slice(5, 7)) - 1]} ${f.slice(0, 4)}`
        : 'Sin fecha'
      let mes = res.find((m) => m.titulo === titulo)
      if (!mes) { mes = { titulo, dias: [] }; res.push(mes) }
      const clave = `${e.fondo_id}|${f ?? ''}`
      let dia = mes.dias.find((d) => d.clave === clave)
      if (!dia) {
        dia = { clave, fondoId: e.fondo_id, fondo: e.fondo, fecha: f, eventos: [] }
        mes.dias.push(dia)
      }
      dia.eventos.push(e)
    }
    return res
  }, [data])

  if (error) {
    return <p role="alert" className="rounded bg-red-50 p-3 text-sm text-red-700">No se pudo cargar el calendario: {error}</p>
  }
  if (!data) return <p role="status" className="text-sm text-slate-500">Cargando calendario…</p>

  const prox = data.proxima
  const fProx = prox ? fechaClave(prox) : null
  const dias = fProx ? diasHasta(fProx, fechaReferencia) : null
  const faltan = dias === null ? '' : dias === 0 ? 'es hoy' : dias === 1 ? 'falta 1 día'
    : dias > 0 ? `faltan ${dias} días` : `venció hace ${-dias} días`

  return (
    <section aria-labelledby="cal-titulo" className="space-y-4">
      <h2 id="cal-titulo" className="text-lg font-semibold text-slate-900">Calendario de fechas límite</h2>

      {prox ? (
        <div className="rounded-lg border-2 border-blue-600 bg-blue-50 p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-blue-800">Próxima fecha límite</p>
          <p className="mt-1 text-xl font-bold text-slate-900">{ETAPAS[prox.etapa] ?? prox.etapa}</p>
          <button
            type="button"
            onClick={() => onSelectFondo(prox.fondo_id)}
            className="mt-1 text-left text-sm font-medium text-blue-800 underline hover:text-blue-950 focus:outline-2 focus:outline-blue-700"
          >
            {prox.fondo}
          </button>
          <p className="mt-1 text-sm text-slate-700">
            {fecha(fProx)}{faltan && <> · <strong>{faltan}</strong></>}
          </p>
        </div>
      ) : (
        <p className="rounded border border-slate-200 bg-slate-50 p-3 text-sm text-slate-600">
          No hay fechas límite próximas.
        </p>
      )}

      {meses.length === 0 ? (
        <p className="text-sm text-slate-500">No hay eventos para mostrar.</p>
      ) : (
        meses.map((mes) => (
          <div key={mes.titulo}>
            <h3 className="mb-2 border-b border-slate-200 pb-1 text-sm font-semibold capitalize text-slate-700">
              {mes.titulo}
            </h3>
            <ul className="space-y-2">
              {mes.dias.map((dia) => {
                const pasado = !!dia.fecha && dia.fecha < fechaReferencia
                return (
                  <li key={dia.clave} className={pasado ? 'opacity-50' : ''}>
                    <p className="text-sm font-medium text-slate-900">
                      {dia.fondo}
                      <span className="ml-2 font-normal text-slate-600">{fecha(dia.fecha)}</span>
                      {pasado && <span className="ml-2 text-xs text-slate-500">(pasado)</span>}
                    </p>
                    <ul className="mt-1 flex flex-wrap gap-2">
                      {dia.eventos.map((e, i) => (
                        <li key={`${e.etapa}-${i}`} className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => onSelectFondo(e.fondo_id)}
                            aria-label={`${ETAPAS[e.etapa] ?? e.etapa}, ${e.fondo}, ${rangoTexto(e)}`}
                            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs hover:bg-slate-100 focus:outline-2 focus:outline-blue-700"
                          >
                            {ETAPAS[e.etapa] ?? e.etapa}
                            <span className="ml-1 text-slate-500">{rangoTexto(e)}</span>
                          </button>
                          <a
                            href={e.fuente_url}
                            target="_blank"
                            rel="noreferrer noopener"
                            className="text-xs text-blue-700 underline"
                            aria-label={`Fuente: ${ETAPAS[e.etapa] ?? e.etapa} de ${e.fondo}`}
                          >
                            fuente
                          </a>
                        </li>
                      ))}
                    </ul>
                  </li>
                )
              })}
            </ul>
          </div>
        ))
      )}
    </section>
  )
}
