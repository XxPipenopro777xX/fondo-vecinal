import { useEffect, useState } from 'react'
import { api } from './api'
import type { Config, Organizacion } from './types'
import RadarFondos from './components/RadarFondos'
import FichaFondo from './components/FichaFondo'
import Calendario from './components/Calendario'
import MapaAdjudicaciones from './components/MapaAdjudicaciones'
import PerfilForm from './components/PerfilForm'

// Contrato de props de cada componente (cada uno pide sus propios datos a la API):
//   <RadarFondos organizacionId fechaReferencia onSelectFondo />
//   <FichaFondo fondoId organizacionId onClose />   (incluye Checklist y normativa)
//   <Calendario organizacionId fechaReferencia onSelectFondo />
//   <MapaAdjudicaciones />
//   <PerfilForm organizacion onSaved onCancel />      (organizacion null = crear perfil nuevo)

const LS_ORG = 'fv_org_id'

export default function App() {
  const [config, setConfig] = useState<Config | null>(null)
  const [orgs, setOrgs] = useState<Organizacion[]>([])
  const [orgId, setOrgId] = useState<number | null>(null)
  const [usarSimulada, setUsarSimulada] = useState(false)
  const [editando, setEditando] = useState<null | 'nuevo' | 'editar'>(null)
  const [fondoId, setFondoId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([api.config(), api.organizaciones()])
      .then(([c, os]) => {
        setConfig(c)
        setOrgs(os)
        const guardado = Number(localStorage.getItem(LS_ORG))
        const propia = os.find((o) => o.id === guardado && !o.ficticia)
        setOrgId(propia?.id ?? os[0]?.id ?? null)
        if (!propia) setEditando(os.some((o) => !o.ficticia) ? null : 'nuevo')
      })
      .catch((e: Error) => setError(e.message))
  }, [])

  if (error) return <p className="p-8 text-red-700">No se pudo conectar con la API: {error}</p>
  if (!config) return <p className="p-8 text-slate-500">Cargando…</p>

  const org = orgs.find((o) => o.id === orgId) ?? null
  const fechaRef = usarSimulada ? config.fecha_simulada : config.fecha_real

  const onSaved = (o: Organizacion) => {
    setOrgs((prev) => [...prev.filter((x) => x.id !== o.id), o])
    setOrgId(o.id)
    localStorage.setItem(LS_ORG, String(o.id))
    setEditando(null)
  }

  const elegirOrg = (id: number) => {
    setOrgId(id)
    const o = orgs.find((x) => x.id === id)
    if (o && !o.ficticia) localStorage.setItem(LS_ORG, String(id))
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-4">
          <div>
            <h1 className="text-2xl font-bold">Fondo Vecinal</h1>
            {org && (
              <p className="text-sm text-slate-600">
                {org.nombre} · {org.comuna}
                {org.ficticia && (
                  <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
                    ficticia
                  </span>
                )}
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2 text-sm">
            <label className="flex items-center gap-2">
              <span className="text-slate-600">Perfil</span>
              <select
                className="rounded border px-2 py-1"
                value={orgId ?? ''}
                onChange={(e) => elegirOrg(Number(e.target.value))}
              >
                {orgs.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.nombre}
                  </option>
                ))}
              </select>
            </label>
            {org && !org.ficticia && (
              <button className="rounded border px-3 py-1 hover:bg-slate-100" onClick={() => setEditando('editar')}>
                Editar mi perfil
              </button>
            )}
            <button
              className="rounded bg-slate-900 px-3 py-1 text-white hover:bg-slate-700"
              onClick={() => setEditando('nuevo')}
            >
              {orgs.some((o) => !o.ficticia) ? 'Nuevo perfil' : 'Ingresar mis datos'}
            </button>
            <label className="flex items-center gap-2 rounded-full bg-sky-50 px-3 py-1 text-xs text-sky-900">
              <input type="checkbox" checked={usarSimulada} onChange={(e) => setUsarSimulada(e.target.checked)} />
              {usarSimulada
                ? `Fecha simulada: ${config.fecha_simulada}`
                : `Fecha real: ${config.fecha_real} (simular postulación abierta)`}
            </label>
          </div>
        </div>
      </header>

      {editando && (
        <div className="mx-auto max-w-6xl px-4 pt-6">
          <PerfilForm
            organizacion={editando === 'editar' ? org : null}
            onSaved={onSaved}
            onCancel={() => setEditando(null)}
          />
        </div>
      )}

      {org && (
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
      )}

      {fondoId !== null && org && (
        <FichaFondo fondoId={fondoId} organizacionId={org.id} onClose={() => setFondoId(null)} />
      )}

      <footer className="mx-auto max-w-6xl px-4 pb-8 text-xs text-slate-500">
        Datos extraídos de fuentes oficiales; cada ficha enlaza a su fuente. Normativa vía Croma. Tu perfil se
        guarda solo en la base local de esta demo.
      </footer>
    </div>
  )
}
