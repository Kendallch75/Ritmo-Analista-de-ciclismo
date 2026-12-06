export type Dict = Record<string, unknown>
export type Metrics = Record<string, number | string | null | unknown[] | Dict>
export type Activity = {
  id: number; title: string; started_at: string | null; configuration: number;
  rpe: number | null; filename: string; analysis_id: number | null;
  metrics: Metrics | null; job: Job | null
}
export type Job = { id: number; activity_id: number; state: string; progress: number; error: string }
export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] }
export const climbLabels = { HC: 'HC', '1': 'Cat. 1', '2': 'Cat. 2', '3': 'Cat. 3', '4': 'Cat. 4', minor: 'Menor' } as const
export type Climb = Metrics & { id: number; number: number; category: keyof typeof climbLabels;
  start_t: number; end_t: number; start_m: number; end_m: number; activity_id?: number; activity_title?: string }

export type LoadPoint = { date: string; load: number | null; ctl: number | null; atl: number | null;
  tsb: number | null; status: string; coverage: number; initialized: boolean }
export type ZoneEdges = { power: number[] | null; hr: number[] | null }
export type DashboardData = {
  today: string; method: string; profile: Dict; latest: LoadPoint; series: LoadPoint[];
  zone_edges: ZoneEdges;
  readiness: { score: number | null; coverage: number; signals: string[] };
  recommendation: { title: string; reasons: string[]; state: string | null };
  week: Metrics; weeks: (Metrics & { date: string })[]; months: (Metrics & { date: string })[];
  recent: (Metrics & { id: number; title: string; date: string })[]
}
export type Analysis = { id: number; engine: string; snapshot: {
  physical: Dict; geometry: Dict; athlete: Dict; sessions: Dict[]; events: Dict[]
}; quality: Dict; metrics: Metrics; zone_edges: ZoneEdges; created_at: string }
export type Records = { origin: number; temporal: Record<string, (number | null | boolean)[]>;
  spatial: Record<string, (number | null | boolean)[]> }
export type Bike = { id: number; name: string; bicycle_type: string }
export type Configuration = { id: number; name: string; bicycle: number; bicycle_name: string } & Dict

let tokenRequest: Promise<void> | undefined
function readToken() {
  return document.cookie.split('; ').find(value => value.startsWith('csrftoken='))?.split('=')[1]
}
function errorText(value: unknown): string {
  if (typeof value === 'string') return value
  if (Array.isArray(value)) return value.map(errorText).join(' ')
  if (value && typeof value === 'object') return Object.values(value).map(errorText).join(' ')
  return 'Ocurrió un error en el servidor local.'
}
export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (options.method && !['GET', 'HEAD'].includes(options.method.toUpperCase())) {
    if (!readToken()) {
      tokenRequest ??= fetch('/api/csrf/').then(response => {
        if (!response.ok) throw new Error('El servidor local todavía no está disponible.')
      }).finally(() => { tokenRequest = undefined })
      await tokenRequest
    }
    headers.set('X-CSRFToken', readToken() ?? '')
    if (!(options.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  }
  const response = await fetch('/api/' + path, { ...options, headers })
  if (response.status === 204) return undefined as T
  if (!(response.headers.get('content-type') ?? '').includes('json')) {
    throw new Error(response.status === 403 ? 'La sesión local no pudo verificarse. Recarga la página.' :
      'El servidor local todavía no está disponible.')
  }
  const value = await response.json()
  if (!response.ok) throw new Error(errorText(value))
  return value as T
}
export function send<T>(path: string, body: Dict | FormData, method = 'POST') {
  return api<T>(path, { method, body: body instanceof FormData ? body : JSON.stringify(body) })
}
export function numeric(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}
export function fmt(value: unknown, digits = 0, suffix = '') {
  const number = numeric(value)
  if (number === null) return '—'
  const shown = digits === 0 ? Math.trunc(number) || 0 : number
  return shown.toLocaleString('es-CR', { maximumFractionDigits: digits }) + (suffix ? ' ' + suffix : '')
}
export function scaled(value: unknown, divisor: number, digits = 0, suffix = '') {
  const number = numeric(value)
  return fmt(number === null ? null : number / divisor, digits, suffix)
}
export function duration(value: unknown) {
  const number = numeric(value)
  if (number === null) return '—'
  const m = Math.floor(number / 60)
  return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : m ? `${m} min` : `${Math.round(number)} s`
}
export function day(value: string | undefined | null, options: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short' }) {
  if (!value) return '—'
  const stamp = value.length === 10 ? new Date(value + 'T12:00:00') : new Date(value)
  return new Intl.DateTimeFormat('es-CR', options).format(stamp)
}
export function todayIso() {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}
export const sources: Record<string, string> = { measured: 'Medida', estimated: 'Estimada', mixed: 'Mixta' }
export const methods: Record<string, string> = {
  tss_estimated: 'TSS estimado', tss_measured: 'TSS medido', trimp: 'TRIMP', srpe: 'sRPE',
}
export function confidence(value: unknown) {
  const score = numeric(value)
  return score === null ? 'Sin datos' : score >= 3.75 ? 'Alta' : score >= 2.8 ? 'Relativamente alta' :
    score >= 2.3 ? 'Media' : score >= 1.6 ? 'Baja' : 'Muy baja'
}
