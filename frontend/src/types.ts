// Contrato con backend/app/main.py. Muestras reales en docs/api_samples.json.

export type Etapa = 'postulacion' | 'subsanacion' | 'evaluacion' | 'adjudicacion' | 'rendicion'

export interface Config {
  fecha_simulada: string
  fecha_real: string
  comunas: string[] // comunas habilitadas
}

export interface Organizacion {
  id: number
  nombre: string
  tipo: string
  comuna: string
  fecha_vigencia_directiva: string | null
  inscrita_19862: boolean
  inscrita_registro_municipal: boolean
  ficticia: boolean
}

export type TipoOrg = 'junta_vecinos' | 'organizacion_funcional' | 'club_deportivo' | 'centro_cultural' |
  'adulto_mayor' | 'otra_osc'

// Cuerpo de POST /organizaciones y PUT /organizaciones/{id}. Sin RUT ni datos de personas.
export interface PerfilIn {
  nombre: string
  tipo: TipoOrg
  comuna: string
  fecha_vigencia_directiva: string | null
  inscrita_19862: boolean
  inscrita_registro_municipal: boolean
}

export interface Fondo {
  id: number
  slug: string
  nombre: string
  institucion: string
  comuna: string | null
  region: string | null
  alcance: 'comunal' | 'regional' | 'nacional' | 'privado'
  monto_max: number | null
  fecha_inicio: string | null
  fecha_fin: string | null
  beneficiarios: string | null
  tipos_org: string[]
  url_bases: string | null
  fuente_url: string
  extraido_en: string
  confianza: number
  n_requisitos?: number
  abierto?: boolean
}

export interface Requisito {
  id: number
  fondo_id: number
  documento: string
  condicion: string | null
  codigo: string | null
  cita_textual: string | null
  pagina: number | null
  fuente_url: string
}

export interface Hito {
  id: number
  fondo_id: number
  etapa: Etapa
  fecha_inicio: string | null
  fecha_fin: string | null
  fuente_url: string | null
}

export interface FondoDetalle extends Fondo {
  requisitos: Requisito[]
  hitos: Hito[]
}

export type EstadoPostulacion = 'abierta' | 'proxima' | 'cerrada' | 'sin_fecha'

export interface ResultadoMatch {
  fondo: Pick<Fondo, 'id' | 'nombre' | 'institucion' | 'comuna' | 'alcance' | 'monto_max' |
    'fecha_inicio' | 'fecha_fin' | 'confianza' | 'fuente_url'>
  califica: boolean
  motivos: string[]
  bloqueos: string[]
  por_verificar: string[]
  dias_para_cierre: number | null
  estado_postulacion: EstadoPostulacion
}

export interface MatchResponse {
  organizacion: { id: number; nombre: string; ficticia: boolean }
  fecha_referencia: string
  califica_n: number
  total: number
  resultados: ResultadoMatch[]
}

export type EstadoChecklist = 'cumple' | 'falta' | 'por_verificar'

export interface ChecklistItem extends Requisito {
  estado: EstadoChecklist
  nota: string
}

export interface Checklist {
  fondo_id: number
  fondo: string
  organizacion: string
  resumen: Record<EstadoChecklist, number>
  items: ChecklistItem[]
}

export interface EventoCalendario {
  fondo_id: number
  fondo: string
  etapa: Etapa
  fecha_inicio: string | null
  fecha_fin: string | null
  fuente_url: string
}

export interface Calendario {
  fecha_referencia: string
  proxima: EventoCalendario | null
  eventos: EventoCalendario[]
}

export interface Dictamen {
  id: string
  numero: string
  fecha: string
  materia: string
  url: string
  fuentes_legales?: string
  articulos_citados?: string[]
  pdf_url?: string
}

export interface NormaArticulo {
  id: number
  ley: string
  articulo: string | null
  texto: string
  fuente: string
  fuente_url: string | null
  consultado_en: string
}

export interface NormasResponse {
  ley: string
  fuente: string
  disponible: boolean
  nota?: string
  articulos: NormaArticulo[]
  dictamenes: Dictamen[]
}

export interface Adjudicacion {
  id: number
  fondo_id: number | null
  fondo_nombre: string | null
  organizacion: string
  proyecto: string | null
  monto: number | null
  anio: number | null
  comuna: string
  adjudicado: boolean
  lat: number | null
  lon: number | null
  fuente_url: string
}

export interface ResumenComuna {
  comuna: string
  adjudicados: number
  no_adjudicados: number
  monto_total: number
  anios: number[]
}

export interface AdjudicacionesResponse {
  resumen: ResumenComuna[]
  total: number
  filas: Adjudicacion[]
}
