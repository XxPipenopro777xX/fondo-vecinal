import { useEffect, useState } from 'react'
import { api } from './api'
import type { Config, Organizacion } from './types'
import RadarFondos from './components/RadarFondos'
import FichaFondo from './components/FichaFondo'
import Calendario from './components/Calendario'
import MapaAdjudicaciones from './components/MapaAdjudicaciones'

// Contrato de props de cada componente (cada uno pide sus propios datos a la API):
//   <RadarFondos organizacionId fechaReferencia onSelectFondo />
//   <FichaFondo fondoId organizacionId onClose />   (incluye Checklist y normativa)
//   <Calendario organizacionId fechaReferencia onSelectFondo />
//   <MapaAdjudicaciones />

export default function App() {
  const [config, setConfig] = useState<Config | null>(null)
  const [org, setOrg] = useState<Organizacion | null>(null)
  const [fondoId, setFondoId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([api.config(), api.organizaciones()])
      .then(([c, orgs]) => {
        setConfig(c)
        setOrg(orgs[0] ?? null)
      })
      .catch((e: Error) => setError(e.message))
  }, [])

  if (error) return <p className="p-8 text-red-700">No se pudo conectar con la API: {error}</p>
  if (!config || !org) return <p className="p-8 text-slate-500">Cargando…</p>

  const fechaRef = config.fecha_simulada

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-4">
          <div>
            <h1 className="text-2xl font-bold">Fondo Vecinal</h1>
            <p className="text-sm text-slate-600">
              {org.nombre} · {org.comuna}
            </p>
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            {org.ficticia && (
              <span className="rounded-full bg-amber-100 px-3 py-1 font-medium text-amber-800">Organización ficticia</span>
            )}
            <span className="rounded-full bg-sky-100 px-3 py-1 font-medium text-sky-800">
              Fecha simulada: {fechaRef} (hoy real: {config.fecha_real})
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-6xl gap-6 px-4 py-6 lg:grid-cols-3">
        <section className="lg:col-span-2">
          <RadarFondos organizacionId={org.id} fechaReferencia={fechaRef} onSelectFondo={setFondoId} />
        </section>
        <aside>
          <Calendario organizacionId={org.id} fechaReferencia={fechaRef} onSelectFondo={setFondoId} />
        </aside>
        <section className="lg:col-span-3">
          <MapaAdjudicaciones />
        </section>
      </main>

      {fondoId !== null && (
        <FichaFondo fondoId={fondoId} organizacionId={org.id} onClose={() => setFondoId(null)} />
      )}

      <footer className="mx-auto max-w-6xl px-4 pb-8 text-xs text-slate-500">
        Datos extraídos de fuentes oficiales; cada ficha enlaza a su fuente. Normativa vía Croma.
      </footer>
    </div>
  )
}
