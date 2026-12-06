import { useEffect, useState } from 'react'
import { api, fecha } from '../api'
import type { NormasResponse } from '../types'

const puntos = (ley: string) => ley.replace(/\B(?=(\d{3})+(?!\d))/g, '.')

export default function NormaPanel({ ley }: { ley: string }) {
  const [data, setData] = useState<NormasResponse | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    let vivo = true
    setData(null)
    setError(false)
    api.normas(ley).then(
      (r) => vivo && setData(r),
      () => vivo && setError(true),
    )
    return () => {
      vivo = false
    }
  }, [ley])

  return (
    <section aria-labelledby={`norma-${ley}`} className="mt-6 border-t border-slate-200 pt-4">
      <h3 id={`norma-${ley}`} className="text-base font-semibold text-slate-900">
        Normativa: Ley {puntos(ley)}
      </h3>
      {error && (
        <p className="mt-2 rounded bg-slate-50 p-3 text-sm text-slate-600">
          No pudimos cargar la normativa por ahora. Intenta de nuevo más tarde.
        </p>
      )}
      {!error && !data && <p className="mt-2 text-sm text-slate-500">Cargando normativa…</p>}
      {data && (
        <div className="mt-2 space-y-3">
          {data.disponible ? (
            <ul className="space-y-3">
              {data.articulos.map((a) => (
                <li key={a.id} className="text-sm text-slate-800">
                  {a.articulo && <span className="font-semibold">Art. {a.articulo}. </span>}
                  {a.texto}
                  {a.fuente_url && (
                    <>
                      {' '}
                      <a
                        href={a.fuente_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-blue-700 underline focus-visible:outline-2 focus-visible:outline-blue-600"
                      >
                        Ver fuente
                      </a>
                    </>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <>
              {data.nota && (
                <p className="rounded border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                  {data.nota}
                </p>
              )}
              {data.dictamenes.length > 0 && (
                <ul className="space-y-3">
                  {data.dictamenes.map((d) => (
                    <li key={d.id} className="rounded border border-slate-200 p-3 text-sm">
                      <p className="font-medium text-slate-900">
                        Dictamen {d.numero} · {fecha(d.fecha)}
                      </p>
                      <p className="mt-1 text-slate-700">{d.materia}</p>
                      {d.articulos_citados && d.articulos_citados.length > 0 && (
                        <ul className="mt-2 flex flex-wrap gap-1" aria-label="Artículos citados">
                          {d.articulos_citados.map((n) => (
                            <li
                              key={n}
                              className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700"
                            >
                              Art. {n}
                            </li>
                          ))}
                        </ul>
                      )}
                      <a
                        href={d.url}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-2 inline-block text-blue-700 underline focus-visible:outline-2 focus-visible:outline-blue-600"
                      >
                        Ver dictamen
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
          <p className="text-xs text-slate-500">Fuente: {data.fuente}</p>
        </div>
      )}
    </section>
  )
}
