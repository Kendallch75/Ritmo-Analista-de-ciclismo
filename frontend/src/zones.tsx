import { ArrowUpRight, Gauge, HeartPulse } from 'lucide-react'
import { duration, fmt, numeric } from './api'
import { Card, Empty } from './ui'

const powerNames = ['Recuperación', 'Resistencia', 'Tempo', 'Umbral', 'VO₂ máx.', 'Anaeróbica', 'Neuromuscular']

function rangeLabel(edges: number[], index: number, unit: string) {
  const upper = fmt(edges[index], 0, unit)
  if (index === 0) return `≤ ${upper}`
  const lower = fmt(edges[index - 1], 0)
  return index === edges.length ? `> ${lower} ${unit}` : `> ${lower} a ${upper}`
}

export function ZoneCard({ kind, edges, times, weekly = false }: {
  kind: 'power' | 'hr'; edges?: number[] | null; times: unknown; weekly?: boolean
}) {
  const power = kind === 'power'
  const title = power ? 'potencia' : 'pulso'
  const values = Array.isArray(times) ? times.map(numeric) : []
  const peak = Math.max(0, ...values.map(value => value ?? 0))
  return <Card title={`${weekly ? 'Distribución' : 'Zonas'} de ${title}`}
    description={weekly ? 'Esta semana · Rangos vigentes' : 'Rangos del análisis'}
    action={<a className="text-link" href="#configuracion/zonas" aria-label={`Editar zonas de ${title}`}>
      Editar zonas <ArrowUpRight size={15}/>
    </a>}>
    {edges?.length ? <div className="zones">{Array.from({ length: edges.length + 1 }, (_, index) => <div key={index}>
      <b>Z{index + 1}</b><div className="zone-label"><span>{rangeLabel(edges, index, power ? 'W' : 'lpm')}</span>
        {power && <small>{powerNames[index]}</small>}</div>
      <i aria-hidden="true"><em style={{ width: `${peak ? (values[index] ?? 0) / peak * 100 : 0}%` }}/></i>
      <strong>{duration(peak ? values[index] : null)}</strong>
    </div>)}</div> : <Empty icon={power ? <Gauge size={21}/> : <HeartPulse size={21}/>}>
      {power ? 'Hace falta un FTP para calcular los rangos.' : 'Hace falta la frecuencia cardíaca de referencia para calcular los rangos.'}
    </Empty>}
    {!!edges?.length && !peak && <p className="footnote">Sin tiempo registrado en estas zonas.</p>}
  </Card>
}
