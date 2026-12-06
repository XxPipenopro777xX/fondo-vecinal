import { useEffect, useRef, useState } from 'react'
import { api, clp, fecha } from '../api'
import type { Etapa, FondoDetalle } from '../types'
import Checklist from './Checklist'
import NormaPanel from './NormaPanel'

const ETAPAS: Record<Etapa, string> = {
  postulacion: 'Postulación',
  subsanacion: 'Subsanación',
  evaluacion: 'Evaluación',
  adjudicacion: 'Adjudicación',
  rendicion: 'Rendición',
}

interface Props {
  fondoId: number
  organizacionId: number
  onClose: () => void
}

export default function FichaFondo({ fondoId, organizacionId, onClose }: Props) {
  const [fondo, setFondo] = useState<FondoDetalle | null>(null)
  const [error, setError] = useState(false)
  const panelRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    panelRef.current?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  useEffect(() => {
    let vivo = true
    setFondo(null)
    setError(false)
    api.fondo(fondoId).then(
      (r) => vivo && setFondo(r),
      () => vivo && setError(true),
    )
    return () => {
      vivo = false
    }
  }, [fondoId])

  const link =
    'text-blue-700 underline focus-visible:outline-2 focus-visible:outline-blue-600'

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/40" onClick={onClose}>
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="ficha-titulo"
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
        className="h-full w-full max-w-xl overflow-y-auto bg-white p-5 shadow-xl focus:outline-none"
      >
        <div className="flex items-start justify-between gap-3">
          <h2 id="ficha-titulo" className="text-lg font-bold text-slate-900">
            {fondo ? fondo.nombre : 'Ficha del fondo'}
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded border border-slate-300 px-3 py-1 text-sm hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-blue-600"
          >
            Cerrar
          </button>
        </div>

        {error && <p className="mt-4 text-sm text-slate-600">No pudimos cargar la ficha del fondo.</p>}
        {!error && !fondo && <p className="mt-4 text-sm text-slate-500">Cargando…</p>}

        {fondo && !fondo.fuente_url && (
          <p className="mt-4 rounded bg-amber-50 p-3 text-sm text-amber-900">Ficha sin fuente: no se muestra</p>
        )}

        {fondo && fondo.fuente_url && (
          <>
            {fondo.confianza < 0.7 && (
              <p className="mt-3 inline-block rounded-full bg-amber-100 px-3 py-1 text-xs font-medium text-amber-900">
                Confianza baja en la extracción ({Math.round(fondo.confianza * 100)}%): revisa las bases
              </p>
            )}
            <p className="mt-2 text-sm text-slate-700">{fondo.institucion}</p>
            <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
              <dt className="text-slate-500">Ámbito</dt>
              <dd>
                {[fondo.comuna, fondo.region].filter(Boolean).join(', ') || '—'} · {fondo.alcance}
              </dd>
              <dt className="text-slate-500">Monto máximo</dt>
              <dd>{clp(fondo.monto_max)}</dd>
              <dt className="text-slate-500">Postulación</dt>
              <dd>
                {fecha(fondo.fecha_inicio)} al {fecha(fondo.fecha_fin)}
              </dd>
              <dt className="text-slate-500">Beneficiarios</dt>
              <dd>{fondo.beneficiarios ?? '—'}</dd>
            </dl>
            <p className="mt-3 flex gap-4 text-sm">
              {fondo.url_bases && (
                <a href={fondo.url_bases} target="_blank" rel="noreferrer" className={link}>
                  Bases (PDF)
                </a>
              )}
              <a href={fondo.fuente_url} target="_blank" rel="noreferrer" className={link}>
                Fuente
              </a>
            </p>

            {fondo.hitos.length > 0 && (
              <section aria-labelledby="hitos-titulo" className="mt-5">
                <h3 id="hitos-titulo" className="text-base font-semibold text-slate-900">
                  Hitos
                </h3>
                <ul className="mt-2 space-y-1 text-sm">
                  {fondo.hitos.map((h) => (
                    <li key={h.id}>
                      <span className="font-medium">{ETAPAS[h.etapa] ?? h.etapa}:</span> {fecha(h.fecha_inicio)}
                      {h.fecha_fin && h.fecha_fin !== h.fecha_inicio && <> al {fecha(h.fecha_fin)}</>}
                    </li>
                  ))}
                </ul>
              </section>
            )}

            <Checklist fondoId={fondoId} organizacionId={organizacionId} />
            <NormaPanel ley="19418" />
          </>
        )}
      </div>
    </div>
  )
}
