import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import type { Organizacion, PerfilIn, TipoOrg } from '../types'

interface Props {
  organizacion: Organizacion | null
  onSaved: (o: Organizacion) => void
  onCancel: () => void
}

const TIPOS: { valor: TipoOrg; etiqueta: string }[] = [
  { valor: 'junta_vecinos', etiqueta: 'Junta de vecinos' },
  { valor: 'organizacion_funcional', etiqueta: 'Organización comunitaria funcional' },
  { valor: 'club_deportivo', etiqueta: 'Club deportivo' },
  { valor: 'centro_cultural', etiqueta: 'Centro cultural' },
  { valor: 'adulto_mayor', etiqueta: 'Club de adulto mayor' },
  { valor: 'otra_osc', etiqueta: 'Otra organización sin fines de lucro' },
]

const COMUNAS = [
  'Santiago', 'Ñuñoa', 'La Pintana', 'Pudahuel', 'Providencia', 'Estación Central', 'Independencia',
  'Recoleta', 'San Miguel', 'Macul', 'La Florida', 'Puente Alto', 'Maipú',
]

const normaliza = (s: string) => s.trim().toLocaleLowerCase('es-CL')

const inputCls =
  'mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-slate-900 ' +
  'focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/30 aria-[invalid=true]:border-red-600'

export default function PerfilForm({ organizacion, onSaved, onCancel }: Props) {
  const [nombre, setNombre] = useState(organizacion?.nombre ?? '')
  const [tipo, setTipo] = useState<string>(organizacion?.tipo ?? '')
  const [comuna, setComuna] = useState(organizacion?.comuna ?? '')
  const [fechaVig, setFechaVig] = useState(organizacion?.fecha_vigencia_directiva ?? '')
  const [i19862, setI19862] = useState(organizacion?.inscrita_19862 ?? false)
  const [iMuni, setIMuni] = useState(organizacion?.inscrita_registro_municipal ?? false)
  const [errTipo, setErrTipo] = useState('')
  const [errComuna, setErrComuna] = useState('')
  const [errApi, setErrApi] = useState('')
  const [guardando, setGuardando] = useState(false)

  const comunaConocida = COMUNAS.some((c) => normaliza(c) === normaliza(comuna))
  const mostrarNota = comuna.trim() !== '' && !comunaConocida

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    const eT = tipo ? '' : 'Elige el tipo de organización.'
    const eC = comuna.trim() ? '' : 'Indica tu comuna.'
    setErrTipo(eT)
    setErrComuna(eC)
    setErrApi('')
    if (eT || eC) return

    const perfil: PerfilIn = {
      nombre: nombre.trim() || 'Mi organización',
      tipo: tipo as TipoOrg,
      comuna: comuna.trim(),
      fecha_vigencia_directiva: fechaVig || null,
      inscrita_19862: i19862,
      inscrita_registro_municipal: iMuni,
    }
    setGuardando(true)
    try {
      const o = organizacion
        ? await api.actualizarOrganizacion(organizacion.id, perfil)
        : await api.crearOrganizacion(perfil)
      onSaved(o)
    } catch (err) {
      setErrApi(err instanceof Error ? err.message : 'No se pudo guardar el perfil. Intenta de nuevo.')
    } finally {
      setGuardando(false)
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate className="rounded-lg bg-white p-6 shadow">
      <h2 className="text-xl font-semibold text-slate-900">Mi organización</h2>
      <p className="mt-1 text-sm text-slate-600">
        Completa estos datos para saber a qué fondos aplicas y qué te falta. No pedimos RUT ni datos personales.
      </p>

      {errApi && (
        <div role="alert" className="mt-4 rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800">
          No pudimos guardar tus datos: {errApi}
        </div>
      )}

      <div className="mt-4 space-y-4">
        <div>
          <label htmlFor="pf-nombre" className="block text-sm font-medium text-slate-800">
            Nombre de la organización (opcional)
          </label>
          <input
            id="pf-nombre"
            type="text"
            maxLength={120}
            value={nombre}
            onChange={(e) => setNombre(e.target.value)}
            className={inputCls}
          />
        </div>

        <div>
          <label htmlFor="pf-tipo" className="block text-sm font-medium text-slate-800">
            Tipo de organización
          </label>
          <select
            id="pf-tipo"
            required
            value={tipo}
            onChange={(e) => { setTipo(e.target.value); setErrTipo('') }}
            aria-invalid={errTipo ? true : undefined}
            aria-describedby={errTipo ? 'pf-tipo-error' : undefined}
            className={inputCls}
          >
            <option value="">Selecciona...</option>
            {TIPOS.map((t) => (
              <option key={t.valor} value={t.valor}>{t.etiqueta}</option>
            ))}
          </select>
          {errTipo && <p id="pf-tipo-error" className="mt-1 text-sm text-red-700">{errTipo}</p>}
        </div>

        <div>
          <label htmlFor="pf-comuna" className="block text-sm font-medium text-slate-800">
            Comuna
          </label>
          <input
            id="pf-comuna"
            type="text"
            list="pf-comunas"
            required
            autoComplete="off"
            value={comuna}
            onChange={(e) => { setComuna(e.target.value); setErrComuna('') }}
            aria-invalid={errComuna ? true : undefined}
            aria-describedby={[errComuna ? 'pf-comuna-error' : '', mostrarNota ? 'pf-comuna-nota' : '']
              .filter(Boolean).join(' ') || undefined}
            className={inputCls}
          />
          <datalist id="pf-comunas">
            {COMUNAS.map((c) => <option key={c} value={c} />)}
          </datalist>
          {errComuna && <p id="pf-comuna-error" className="mt-1 text-sm text-red-700">{errComuna}</p>}
          {mostrarNota && (
            <p id="pf-comuna-nota" className="mt-1 text-sm text-slate-500">
              Los fondos regionales se marcarán 'por verificar' para esta comuna.
            </p>
          )}
        </div>

        <div>
          <label htmlFor="pf-fecha" className="block text-sm font-medium text-slate-800">
            Vigencia de la directiva (opcional)
          </label>
          <input
            id="pf-fecha"
            type="date"
            value={fechaVig}
            onChange={(e) => setFechaVig(e.target.value)}
            aria-describedby="pf-fecha-ayuda"
            className={inputCls}
          />
          <p id="pf-fecha-ayuda" className="mt-1 text-sm text-slate-500">
            Fecha hasta la que está vigente tu directiva (certificado del Registro Civil)
          </p>
        </div>

        <div className="flex items-start gap-2">
          <input
            id="pf-19862"
            type="checkbox"
            checked={i19862}
            onChange={(e) => setI19862(e.target.checked)}
            className="mt-1 h-4 w-4"
          />
          <label htmlFor="pf-19862" className="text-sm text-slate-800">
            Inscrita en el Registro de Receptores de Fondos Públicos (Ley 19.862)
          </label>
        </div>

        <div className="flex items-start gap-2">
          <input
            id="pf-muni"
            type="checkbox"
            checked={iMuni}
            onChange={(e) => setIMuni(e.target.checked)}
            className="mt-1 h-4 w-4"
          />
          <label htmlFor="pf-muni" className="text-sm text-slate-800">
            Inscrita en el registro municipal de organizaciones / transferencias
          </label>
        </div>
      </div>

      <div className="mt-6 flex flex-wrap gap-3">
        <button
          type="submit"
          disabled={guardando}
          className="rounded-md bg-blue-700 px-4 py-2 font-medium text-white hover:bg-blue-800 disabled:opacity-60"
        >
          {guardando ? 'Guardando...' : 'Guardar y ver mis fondos'}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-md border border-slate-300 bg-white px-4 py-2 font-medium text-slate-700 hover:bg-slate-50"
        >
          Cancelar
        </button>
      </div>
    </form>
  )
}
