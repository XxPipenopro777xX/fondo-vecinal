import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Checklist as ChecklistData, EstadoChecklist } from '../types'

const ESTILO: Record<EstadoChecklist, { icono: string; etiqueta: string; caja: string; chip: string }> = {
  cumple: { icono: '✓', etiqueta: 'Cumple', caja: 'bg-green-600 text-white', chip: 'bg-green-100 text-green-800' },
  falta: { icono: '✕', etiqueta: 'Falta', caja: 'bg-red-600 text-white', chip: 'bg-red-100 text-red-800' },
  por_verificar: { icono: '?', etiqueta: 'Por verificar', caja: 'bg-slate-400 text-white', chip: 'bg-slate-100 text-slate-700' },
}

export default function Checklist({ fondoId, organizacionId }: { fondoId: number; organizacionId: number }) {
  const [data, setData] = useState<ChecklistData | null>(null)
  const [error, setError] = useState(false)
  const [tengo, setTengo] = useState<Set<number>>(new Set())

  useEffect(() => {
    let vivo = true
    setData(null)
    setError(false)
    setTengo(new Set())
    api.checklist(fondoId, organizacionId).then(
      (r) => vivo && setData(r),
      () => vivo && setError(true),
    )
    return () => {
      vivo = false
    }
  }, [fondoId, organizacionId])

  const alternar = (id: number) =>
    setTengo((prev) => {
      const s = new Set(prev)
      if (s.has(id)) s.delete(id)
      else s.add(id)
      return s
    })

  if (error)
    return <p className="mt-4 rounded bg-slate-50 p-3 text-sm text-slate-600">No pudimos cargar el checklist.</p>
  if (!data) return <p className="mt-4 text-sm text-slate-500">Cargando checklist…</p>

  const estadoEfectivo = (id: number, e: EstadoChecklist): EstadoChecklist =>
    e === 'por_verificar' && tengo.has(id) ? 'cumple' : e

  const cuenta: Record<EstadoChecklist, number> = { cumple: 0, falta: 0, por_verificar: 0 }
  data.items.forEach((i) => {
    cuenta[estadoEfectivo(i.id, i.estado)]++
  })

  return (
    <section aria-labelledby="checklist-titulo" className="mt-6">
      <h3 id="checklist-titulo" className="text-base font-semibold text-slate-900">
        Checklist de requisitos
      </h3>
      <p className="mt-1 text-xs text-slate-500">Para {data.organizacion}</p>
      <ul className="mt-2 flex flex-wrap gap-2 text-sm" aria-label="Resumen">
        {(Object.keys(ESTILO) as EstadoChecklist[]).map((k) => (
          <li key={k} className={`rounded-full px-3 py-1 font-medium ${ESTILO[k].chip}`}>
            {cuenta[k]} {ESTILO[k].etiqueta.toLowerCase()}
          </li>
        ))}
      </ul>
      <ul className="mt-3 space-y-3">
        {data.items.map((it) => {
          const est = estadoEfectivo(it.id, it.estado)
          const e = ESTILO[est]
          return (
            <li key={it.id} className="flex gap-3 rounded border border-slate-200 p-3">
              <span
                className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded font-bold ${e.caja}`}
                role="img"
                aria-label={e.etiqueta}
              >
                {e.icono}
              </span>
              <div className="min-w-0 flex-1 text-sm">
                <p className="font-medium text-slate-900">{it.documento}</p>
                {it.condicion && <p className="text-slate-700">{it.condicion}</p>}
                {it.nota && <p className="mt-1 text-slate-600">{it.nota}</p>}
                {it.cita_textual && (
                  <blockquote className="mt-2 border-l-4 border-slate-300 pl-3 text-slate-700 italic">
                    “{it.cita_textual}”
                    {it.pagina != null && (
                      <footer className="mt-1 text-xs not-italic">
                        <a
                          href={`${it.fuente_url}#page=${it.pagina}`}
                          target="_blank"
                          rel="noreferrer"
                          className="text-blue-700 underline focus-visible:outline-2 focus-visible:outline-blue-600"
                        >
                          Bases, pág. {it.pagina}
                        </a>
                      </footer>
                    )}
                  </blockquote>
                )}
                {it.estado === 'por_verificar' && (
                  <label className="mt-2 flex items-center gap-2 text-slate-700">
                    <input
                      type="checkbox"
                      checked={tengo.has(it.id)}
                      onChange={() => alternar(it.id)}
                      className="h-4 w-4 focus-visible:outline-2 focus-visible:outline-blue-600"
                    />
                    Lo tengo
                  </label>
                )}
              </div>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
