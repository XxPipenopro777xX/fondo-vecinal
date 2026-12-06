import { useEffect, useMemo, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'
import type { Point } from 'geojson' // carga @types/geojson (namespace global usado en types.ts)
import { api, clp } from '../api'
import type { AdjudicacionesResponse, ResumenComuna } from '../types'

const POR_PAGINA = 20
const COMUNAS = ['Todas', 'Santiago', 'Ñuñoa']

function popupDom(r: ResumenComuna): HTMLElement {
  const div = document.createElement('div')
  div.style.fontSize = '13px'
  const t = document.createElement('strong')
  t.textContent = r.comuna
  div.appendChild(t)
  const lineas = [
    `Adjudicados: ${r.adjudicados}`,
    `No adjudicados: ${r.no_adjudicados}`,
    r.monto_total > 0 ? `Monto total: ${clp(r.monto_total)}` : 'Montos no publicados',
    `Años: ${r.anios.join(', ') || '—'}`,
  ]
  for (const l of lineas) {
    const p = document.createElement('div')
    p.textContent = l
    div.appendChild(p)
  }
  return div
}

export default function MapaAdjudicaciones() {
  const contenedor = useRef<HTMLDivElement>(null)
  const mapaRef = useRef<maplibregl.Map | null>(null)
  const [cargado, setCargado] = useState(false)
  const [data, setData] = useState<AdjudicacionesResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [comuna, setComuna] = useState('Todas')
  const [pagina, setPagina] = useState(0)

  useEffect(() => {
    let vivo = true
    api.adjudicaciones({ limit: 1000 })
      .then((d) => { if (vivo) setData(d) })
      .catch((e: unknown) => { if (vivo) setError(e instanceof Error ? e.message : 'Error desconocido') })
    return () => { vivo = false }
  }, [])

  // Crear mapa (seguro ante doble montaje de StrictMode)
  useEffect(() => {
    if (!contenedor.current) return
    const map = new maplibregl.Map({
      container: contenedor.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: 'raster',
            tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
            tileSize: 256,
            attribution: '© OpenStreetMap',
          },
        },
        layers: [{ id: 'osm', type: 'raster', source: 'osm' }],
        glyphs: 'https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf',
      },
      center: [-70.64, -33.49],
      zoom: 10.5,
    })
    mapaRef.current = map
    map.on('load', () => setCargado(true))
    return () => {
      setCargado(false)
      mapaRef.current = null
      map.remove()
    }
  }, [])

  // Capa de círculos
  useEffect(() => {
    const map = mapaRef.current
    if (!map || !cargado || !data) return
    const max = Math.max(1, ...data.geojson.features.map((f) => f.properties.adjudicados))
    const radio: maplibregl.ExpressionSpecification = [
      'interpolate', ['linear'], ['sqrt', ['get', 'adjudicados']],
      0, 12, Math.sqrt(max), 40,
    ]
    if (!map.getSource('adj')) {
      map.addSource('adj', { type: 'geojson', data: data.geojson })
      map.addLayer({
        id: 'adj-circulos', type: 'circle', source: 'adj',
        paint: {
          'circle-radius': radio,
          'circle-color': '#1d4ed8',
          'circle-opacity': 0.6,
          'circle-stroke-color': '#1e3a8a',
          'circle-stroke-width': 2,
        },
      })
      map.addLayer({
        id: 'adj-etiquetas', type: 'symbol', source: 'adj',
        layout: {
          'text-field': ['get', 'comuna'],
          'text-font': ['Open Sans Semibold'],
          'text-size': 13,
          'text-allow-overlap': true,
        },
        paint: { 'text-color': '#0f172a', 'text-halo-color': '#ffffff', 'text-halo-width': 1.5 },
      })
      map.on('click', 'adj-circulos', (ev) => {
        const f = ev.features?.[0]
        if (!f) return
        const p = f.properties as Record<string, unknown>
        const nombre = String(p.comuna)
        const r = data.resumen.find((x) => x.comuna === nombre)
        if (!r) return
        new maplibregl.Popup({ offset: 12 })
          .setLngLat((f.geometry as Point).coordinates as [number, number])
          .setDOMContent(popupDom(r))
          .addTo(map)
      })
      map.on('mouseenter', 'adj-circulos', () => { map.getCanvas().style.cursor = 'pointer' })
      map.on('mouseleave', 'adj-circulos', () => { map.getCanvas().style.cursor = '' })
    }
  }, [cargado, data])

  const filas = useMemo(() => {
    if (!data) return []
    return comuna === 'Todas' ? data.filas : data.filas.filter((f) => f.comuna === comuna)
  }, [data, comuna])

  const paginas = Math.max(1, Math.ceil(filas.length / POR_PAGINA))
  const actual = Math.min(pagina, paginas - 1)
  const visibles = filas.slice(actual * POR_PAGINA, (actual + 1) * POR_PAGINA)

  return (
    <section aria-labelledby="mapa-titulo" className="space-y-3">
      <h2 id="mapa-titulo" className="text-lg font-semibold text-slate-900">Adjudicaciones por comuna</h2>
      {error && <p role="alert" className="rounded bg-red-50 p-3 text-sm text-red-700">No se pudieron cargar las adjudicaciones: {error}</p>}
      <div
        ref={contenedor}
        role="region"
        aria-label="Mapa de adjudicaciones por comuna. La misma información está en la tabla inferior."
        className="w-full rounded-lg border border-slate-300"
        style={{ height: 420 }}
      />
      <p className="text-xs text-slate-600">
        Ubicación a nivel de comuna: las nóminas oficiales no publican direcciones.
      </p>

      <div className="flex items-center gap-2">
        <label htmlFor="sel-comuna" className="text-sm font-medium text-slate-700">Comuna</label>
        <select
          id="sel-comuna"
          value={comuna}
          onChange={(e) => { setComuna(e.target.value); setPagina(0) }}
          className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
        >
          {COMUNAS.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <span className="text-sm text-slate-500" aria-live="polite">{filas.length} registros</span>
      </div>

      {!data && !error ? (
        <p role="status" className="text-sm text-slate-500">Cargando adjudicaciones…</p>
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">Adjudicaciones de fondos vecinales</caption>
              <thead className="border-b border-slate-300 text-xs uppercase text-slate-600">
                <tr>
                  <th scope="col" className="py-1 pr-2">Organización</th>
                  <th scope="col" className="py-1 pr-2">Proyecto</th>
                  <th scope="col" className="py-1 pr-2">Monto</th>
                  <th scope="col" className="py-1 pr-2">Año</th>
                  <th scope="col" className="py-1 pr-2">Estado</th>
                  <th scope="col" className="py-1">Fuente</th>
                </tr>
              </thead>
              <tbody>
                {visibles.map((f) => (
                  <tr key={f.id} className="border-b border-slate-100 align-top">
                    <td className="py-1 pr-2">{f.organizacion}</td>
                    <td className="py-1 pr-2">{f.proyecto ?? '—'}</td>
                    <td className="py-1 pr-2 whitespace-nowrap">{f.monto ? clp(f.monto) : 'No publicado'}</td>
                    <td className="py-1 pr-2">{f.anio ?? '—'}</td>
                    <td className="py-1 pr-2">{f.adjudicado ? 'Adjudicado' : 'No adjudicado'}</td>
                    <td className="py-1">
                      <a href={f.fuente_url} target="_blank" rel="noreferrer noopener" className="text-blue-700 underline">fuente</a>
                    </td>
                  </tr>
                ))}
                {visibles.length === 0 && (
                  <tr><td colSpan={6} className="py-3 text-slate-500">Sin adjudicaciones para esta comuna.</td></tr>
                )}
              </tbody>
            </table>
          </div>
          <nav aria-label="Paginación de adjudicaciones" className="flex items-center gap-3 text-sm">
            <button
              type="button"
              disabled={actual === 0}
              onClick={() => setPagina(actual - 1)}
              className="rounded border border-slate-300 px-2 py-1 disabled:opacity-40"
            >
              Anterior
            </button>
            <span>Página {actual + 1} de {paginas}</span>
            <button
              type="button"
              disabled={actual >= paginas - 1}
              onClick={() => setPagina(actual + 1)}
              className="rounded border border-slate-300 px-2 py-1 disabled:opacity-40"
            >
              Siguiente
            </button>
          </nav>
        </>
      )}
    </section>
  )
}
