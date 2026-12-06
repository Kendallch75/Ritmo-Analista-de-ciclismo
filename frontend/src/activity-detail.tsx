import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { Download, Mountain, RefreshCw, Settings2 } from 'lucide-react'
import { Area, AreaChart, Brush, CartesianGrid, Legend, Line, LineChart, ReferenceArea,
  ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, climbLabels, confidence, day, duration, fmt, numeric, scaled, send, sources,
  type Activity, type Analysis, type Climb, type Metrics, type Records } from './api'
import { ClimbTable } from './climbs'
import { Heading } from './dashboard'
import { chartAxis, chartColors, chartCursor, chartGrid, chartTooltip } from './chart-theme'
import { Reanalysis, rideContext, rideContextLabels } from './reanalysis'
import { Card, Empty, ErrorBox, FormField, Loading, useData } from './ui'
import { ZoneCard } from './zones'

const RouteMap = lazy(() => import('./route-map').then(module => ({ default: module.RouteMap })))

const noClimbs: Climb[] = []
const summaryFields: [string, string, (input: unknown) => string][] = [
  ['distance_m', 'Distancia', v => scaled(v, 1000, 0, 'km')], ['duration_s', 'Duración', duration],
  ['moving_s', 'En movimiento', duration], ['ascent_m', 'Desnivel positivo', v => fmt(v, 0, 'm')],
  ['descent_m', 'Desnivel negativo', v => fmt(v, 0, 'm')], ['mean_speed_mps', 'Velocidad media', v => scaled(v, 1 / 3.6, 0, 'km/h')],
  ['max_speed_mps', 'Velocidad máxima', v => scaled(v, 1 / 3.6, 0, 'km/h')], ['hr_mean', 'Pulso medio', v => fmt(v, 0, 'lpm')],
  ['hr_max', 'Pulso máximo', v => fmt(v, 0, 'lpm')], ['power_mean_w', 'Potencia media', v => fmt(v, 0, 'W')],
  ['power_moving_w', 'Potencia en movimiento', v => fmt(v, 0, 'W')], ['power_max_w', 'Potencia máxima', v => fmt(v, 0, 'W')],
  ['power_wkg', 'Potencia relativa', v => fmt(v, 2, 'W/kg')], ['np_w', 'Potencia normalizada', v => fmt(v, 0, 'W')],
  ['if', 'Factor de intensidad', v => fmt(v, 0)], ['tss', 'TSS', v => fmt(v, 0)],
  ['vi', 'Variabilidad', v => fmt(v, 0)], ['ef', 'Eficiencia aeróbica', v => fmt(v, 0)],
  ['decoupling_pct', 'Desacoplamiento', v => fmt(v, 0, '%')], ['trimp', 'TRIMP', v => fmt(v, 0)],
  ['work_kj', 'Trabajo mecánico', v => fmt(v, 0, 'kJ')], ['kcal', 'Gasto metabólico estimado', v => fmt(v, 0, 'kcal')],
  ['active_kcal', 'Gasto activo estimado', v => fmt(v, 0, 'kcal')], ['kcal_per_hour', 'Gasto por hora', v => fmt(v, 0, 'kcal/h')],
  ['confidence', 'Confianza de potencia', confidence],
]
function Summary({ metrics, compact = false }: { metrics: Metrics; compact?: boolean }) {
  return <div className="stats-grid">{summaryFields.filter(item => !compact || metrics[item[0]] != null)
    .map(([key, label, format]) => <div key={key}><span>{key === 'tss' && metrics.power_source !== 'measured' ? 'TSS estimado' : label}</span>
      <strong>{format(metrics[key])}</strong></div>)}</div>
}

function Efforts({ metrics }: { metrics: Metrics }) {
  const curve = metrics.power_curve
  if (!curve || typeof curve !== 'object') return <p className="footnote">Sin ventanas de potencia disponibles.</p>
  const values = Object.entries(curve).sort(([a], [b]) => Number(a) - Number(b))
  if (!values.length) return <p className="footnote">Sin ventanas de potencia disponibles.</p>
  return <div className="stats-grid">{values.map(([seconds, watts]) => <div key={seconds}>
    <span>{duration(Number(seconds))}</span><strong>{fmt(watts, 0, 'W')}</strong></div>)}</div>
}

export function ActivityDetail({ id, initialClimb, revision, changed }: {
  id: number; initialClimb?: number; revision: number; changed: () => void
}) {
  const item = useData<Activity>(`activities/${id}/`, revision)
  const [version, setVersion] = useState('')
  const query = version ? `version=${version}` : ''
  const loaded = item.data?.analysis_id
  const analysis = useData<Analysis>(loaded ? `activities/${id}/metrics/?${query}` : null, revision)
  const analyses = useData<Analysis[]>(loaded ? `activities/${id}/versions/` : null, revision)
  const climbs = useData<Climb[]>(loaded ? `activities/${id}/climbs/?${query}` : null, revision)
  const laps = useData<{ number: number; data: Record<string, unknown> }[]>(loaded ? `activities/${id}/laps/?${query}` : null, revision)
  const options = useData<{ map_tiles: boolean }>('settings/', revision)
  const [bounds, setBounds] = useState<[number, number] | null>(null)
  const records = useData<Records>(loaded ? `activities/${id}/records/?limit=2600&${query}` : null, revision)
  const zoom = useData<Records>(bounds ? `activities/${id}/records/?limit=2600&start=${bounds[0]}&end=${bounds[1]}&${query}` : null, revision)
  const [selectedId, select] = useState(initialClimb)
  const selected = climbs.data?.find(climb => climb.id === selectedId)
  const [cursor, setCursor] = useState<number | null>(null)
  const [signal, setSignal] = useState('power')
  const [reanalyze, setReanalyze] = useState(false)
  const [error, setError] = useState('')
  const [interval, setIntervalResult] = useState<Metrics>()
  const [intervalMode, setIntervalMode] = useState('distance')
  const [start, setStart] = useState('')
  const [stop, setStop] = useState('')
  const [rpe, setRpe] = useState('')
  useEffect(() => { if (item.data) setRpe(item.data.rpe?.toString() ?? '') }, [item.data])
  useEffect(() => {
    if (item.data?.job?.state !== 'pending' && item.data?.job?.state !== 'running') return
    const timer = window.setTimeout(changed, 1400)
    return () => window.clearTimeout(timer)
  }, [item.data, changed])
  const rides = records.data
  const plot = bounds ? zoom.data ?? rides : rides
  const earliest = rides?.origin ?? 0
  const finalTime = numeric(rides?.temporal.t.at(-1)) ?? earliest
  function shiftBounds(direction: number) {
    if (!bounds) return
    const width = bounds[1] - bounds[0]
    const begin = Math.max(earliest, Math.min(finalTime - width, bounds[0] + direction * width / 2))
    setBounds([begin, Math.min(finalTime, begin + width)])
  }
  const points = useMemo(() => (rides?.temporal.t ?? []).flatMap((time, index) => {
    const lat = numeric(rides?.temporal.latitude[index]), lon = numeric(rides?.temporal.longitude[index])
    return lat === null || lon === null || typeof time !== 'number' ? [] : [{
      lat, lon, t: time, broken: Boolean(rides?.temporal.route_break[index]),
    }]
  }), [rides])
  const spatial = useMemo(() => (rides?.spatial.t ?? []).flatMap((time, index) => {
    const distance = numeric(rides?.spatial.m[index])
    return distance === null || typeof time !== 'number' ? [] : [{
      at: Number((distance / 1000).toFixed(3)), t: time,
      elevation: rides?.spatial.break[index] ? null : numeric(rides?.spatial.alt[index]),
      grade: rides?.spatial.break[index] ? null : numeric(rides?.spatial.gradient[index]),
    }]
  }), [rides])
  const temporal = useMemo(() => (plot?.temporal.t ?? []).flatMap((stamp, index, stamps) => {
    const row: Record<string, number | null> = { at: Number(stamp) - earliest, t: Number(stamp) }
    for (const key of ['power', 'measured', 'estimated', 'gravity', 'rolling', 'aero', 'acceleration',
      'speed', 'heart_rate', 'cadence', 'cumulative_kcal']) {
      const value = numeric(plot?.temporal[key][index])
      row[key] = key === 'speed' && value !== null ? value * 3.6 : value
    }
    if (index && plot?.temporal.signal_break?.[index]) {
      const middle = (Number(stamp) + Number(stamps[index - 1])) / 2
      return [{ at: middle - earliest, t: middle }, row]
    }
    return [row]
  }), [plot, earliest])
  function choose(climb: Climb) {
    select(climb.id); setCursor(climb.start_t); setStart(String(climb.start_m / 1000))
    setStop(String(climb.end_m / 1000)); setIntervalMode('distance'); setIntervalResult(undefined)
  }
  const activity = item.data, metrics = analysis.data?.metrics
  const context = rideContext(analysis.data?.snapshot.physical.context)
  const drafting = context === 'group' || context === 'drafting'
  const reduction = numeric(analysis.data?.snapshot.physical.drafting_reduction) ?? 0
  const reanalysisBaseline = analyses.data?.find(entry => entry.id === activity?.analysis_id) ??
    (analysis.data?.id === activity?.analysis_id ? analysis.data : undefined)
  const lines: [string, string, string][] = signal === 'physics' ? [['gravity', 'Gravedad', chartColors[0]],
    ['rolling', 'Rodadura', chartColors[2]], ['aero', 'Aerodinámica', chartColors[1]], ['acceleration', 'Aceleración', chartColors[3]]] :
    signal === 'power' ? [['power', 'Potencia utilizada (W)', chartColors[0]], ['measured', 'Medida (W)', chartColors[1]],
      ['estimated', 'Modelo (W)', chartColors[3]]] :
      [[signal, { speed: 'Velocidad (km/h)', heart_rate: 'Frecuencia (lpm)', cadence: 'Cadencia (rpm)',
        cumulative_kcal: 'Gasto estimado (kcal)' }[signal] ?? signal, chartColors[0]]]
  const available = lines.some(([key]) => temporal.some(row => row[key] != null))
  if (!activity) return <><Heading title="Actividad" intro="Análisis del recorrido y del entrenamiento."/>
    <ErrorBox message={item.error}/>{item.loading && <Loading/>}</>
  return <>
    <Heading title={activity.title} intro={activity.started_at ? day(activity.started_at, { day: 'numeric', month: 'long', year: 'numeric' }) : activity.filename}
      action={<div className="inline-controls"><a className="button secondary" href={`/api/activities/${id}/file/`}><Download size={17}/> FIT</a>
        <button className="button secondary" onClick={() => setReanalyze(true)}><Settings2 size={17}/> Recalcular</button></div>}/>
    <ErrorBox message={activity.job?.error || error || analysis.error || records.error || climbs.error}/>
    {activity.job && (activity.job.state === 'pending' || activity.job.state === 'running') &&
      <div className="processing"><RefreshCw size={17}/> Análisis en curso · {activity.job.progress}%</div>}
    {metrics && <>
      <Card title="Resumen" description={`Potencia ${sources[String(metrics.power_source)]?.toLowerCase() ?? 'sin datos'} · Cobertura ${fmt(Number(metrics.power_coverage) * 100, 0, '%')}`}
        action={<select aria-label="Versión de análisis" value={version} onChange={e => { setVersion(e.target.value); setBounds(null); select(undefined) }}>
          <option value="">Última versión</option>{analyses.data?.map(row => <option key={row.id} value={row.id}>#{row.id} · {day(row.created_at)}</option>)}
        </select>}>
        {context !== 'solo' && <p className="footnote">{rideContextLabels[context]}
          {drafting && ` · Reducción aerodinámica media ${fmt(reduction * 100, 0, '%')}`}</p>}
        <Summary metrics={metrics}/></Card>
      <div className="route-layout">
        <Card title="Recorrido"><Suspense fallback={<Loading/>}><RouteMap points={points} climbs={climbs.data ?? noClimbs} selected={selected} cursor={cursor}
          tile={options.data?.map_tiles ?? false} choose={choose}/></Suspense></Card>
        <Card title="Perfil de elevación" action={<span className="tag">Distancia · km</span>}>
          {spatial.length ? <ResponsiveContainer width="100%" height={289}><AreaChart data={spatial}
            onMouseMove={event => { const point = spatial[Number(event.activeTooltipIndex)]; if (point) setCursor(point.t) }}
            onMouseLeave={() => setCursor(null)}
            onClick={event => { const point = spatial[Number(event.activeTooltipIndex)]
              const row = climbs.data?.find(climb => point && climb.start_t <= point.t && climb.end_t >= point.t)
              if (row) choose(row)
            }}>
            <CartesianGrid stroke={chartGrid} vertical={false}/><XAxis tick={chartAxis} dataKey="at" type="number" domain={['dataMin', 'dataMax']} allowDecimals={false} tickFormatter={v => fmt(v)}/>
            <YAxis tick={chartAxis} yAxisId="alt" domain={['auto', 'auto']} allowDecimals={false} tickFormatter={v => fmt(v)}/><YAxis tick={chartAxis} yAxisId="grade" orientation="right" width={42} allowDecimals={false} tickFormatter={v => fmt(v)}/>
            <Tooltip contentStyle={chartTooltip} cursor={chartCursor} labelFormatter={at => fmt(Number(at), 0, 'km')} formatter={(value, key) => [fmt(value, 0, key === 'Pendiente' ? '%' : 'm'), key]}/>
            <Area yAxisId="alt" dataKey="elevation" name="Altitud" stroke={chartColors[0]} fill={chartColors[0]} fillOpacity={.18} isAnimationActive={false}/>
            <Area yAxisId="grade" dataKey="grade" name="Pendiente" stroke={chartColors[1]} fill="transparent" isAnimationActive={false}/>
            {climbs.data?.map(climb => <ReferenceArea key={climb.id} yAxisId="alt"
              x1={climb.start_m / 1000} x2={climb.end_m / 1000}
              fill={climb.id === selected?.id ? chartColors[0] : chartColors[1]}
              fillOpacity={climb.id === selected?.id ? .25 : .12} pointerEvents="none"/>)}
            <Legend/><Brush dataKey="at" height={23} stroke={chartColors[1]} fill="var(--canvas)" travellerWidth={9} tickFormatter={v => fmt(Number(v), 0)}/>
          </AreaChart></ResponsiveContainer> : <Empty icon={<Mountain size={21}/>}>No hay elevación utilizable.</Empty>}
        </Card>
      </div>
      <Card title="Subidas de la actividad" className="activity-climbs"
        description={climbs.data?.length ? 'Selecciona una subida para resaltarla en el mapa y el perfil.' : undefined}>
        {climbs.data?.length ? <ClimbTable rows={climbs.data} selected={selected?.id} choose={choose}/> : climbs.loading ? <Loading/> :
          <Empty icon={<Mountain size={22}/>}>No se detectaron subidas de al menos 500 m y 3 % de pendiente media.</Empty>}
        {selected && <div className="climb-details">
          <h3>Subida {selected.number} <span className={`tag climb-category cat-${selected.category}`}>{climbLabels[selected.category]}</span></h3>
          <div className="stats-grid">
            <div><span>Inicio y fin</span><strong>{scaled(selected.start_m, 1000, 0, 'km')} · {scaled(selected.end_m, 1000, 0, 'km')}</strong></div>
            <div><span>Altitud inicial y final</span><strong>{fmt(selected.alt_start_m, 0, 'm')} · {fmt(selected.alt_end_m, 0, 'm')}</strong></div>
            <div><span>Pendiente máxima</span><strong>{fmt(selected.max_grade_pct, 0, '%')}</strong></div>
            <div><span>Potencia media</span><strong>{fmt(selected.power_mean_w, 0, 'W')}</strong></div>
            <div><span>VAM</span><strong>{fmt(selected.vam_mh, 0, 'm/h')}</strong></div>
            <div><span>Gasto estimado</span><strong>{fmt(selected.kcal, 0, 'kcal')}</strong></div>
          </div>
        </div>}
      </Card>
      <Card title="Series temporales" description="Acerca un tramo con el selector inferior. El marcador se refleja en el mapa."
        action={<select aria-label="Señal" value={signal} onChange={e => setSignal(e.target.value)}>
          <option value="power">Potencia</option><option value="physics">Componentes físicas</option>
          <option value="speed">Velocidad</option><option value="heart_rate">Frecuencia cardíaca</option>
          <option value="cadence">Cadencia</option><option value="cumulative_kcal">Gasto acumulado</option></select>}>
        {available ? <ResponsiveContainer width="100%" height={278}><LineChart data={temporal}
          onMouseMove={event => { const value = temporal[Number(event.activeTooltipIndex)]; if (value) setCursor(value.t) }}
          onMouseLeave={() => setCursor(null)}>
          <CartesianGrid vertical={false} stroke={chartGrid}/><XAxis tick={chartAxis} dataKey="at" type="number" domain={['dataMin', 'dataMax']} tickFormatter={value => duration(Number(value))}/>
          <YAxis tick={chartAxis} allowDecimals={false} tickFormatter={v => fmt(v)}/><Tooltip contentStyle={chartTooltip} cursor={chartCursor} labelFormatter={value => duration(Number(value))} formatter={value => fmt(value)}/><Legend/>
          {lines.map(([key, label, color]) => <Line key={key} dataKey={key} name={label} stroke={color} dot={false}
            strokeWidth={2} isAnimationActive={false}/>)}
          {selected && <ReferenceArea x1={selected.start_t - earliest} x2={selected.end_t - earliest} fill={chartColors[1]} fillOpacity={.16}/>}
          {!bounds && <Brush dataKey="at" height={25} stroke={chartColors[1]} fill="var(--canvas)" travellerWidth={9} tickFormatter={v => duration(Number(v))}
            onDragEnd={e => { if (e.startIndex !== undefined && e.endIndex !== undefined && e.startIndex < e.endIndex &&
              (e.startIndex > 0 || e.endIndex < temporal.length - 1)) setBounds([Number(temporal[e.startIndex].t), Number(temporal[e.endIndex].t)])
            }}/>}
        </LineChart></ResponsiveContainer> : <Empty>Esta señal no está disponible.</Empty>}
        {bounds && <div className="inline-controls">
          <button className="button secondary" disabled={bounds[0] <= earliest} onClick={() => shiftBounds(-1)}>Tramo anterior</button>
          <button className="button secondary" disabled={bounds[1] >= finalTime} onClick={() => shiftBounds(1)}>Tramo siguiente</button>
          <button className="button secondary" onClick={() => setBounds(null)}>Restablecer vista completa</button>
        </div>}
      </Card>
      <div className="dash-lower">
        <Card title="Estadísticas de un intervalo">
          <form onSubmit={async event => {
            event.preventDefault(); setError('')
            try {
              const multiplier = intervalMode === 'distance' ? 1000 : 60
              const offset = intervalMode === 'distance' ? 0 : earliest
              const result = await api<{ start_t: number; end_t: number; metrics: Metrics }>(`activities/${id}/interval/?domain=${intervalMode}&start=${offset + Number(start) * multiplier}&end=${offset + Number(stop) * multiplier}&${query}`)
              setIntervalResult(result.metrics); setBounds([result.start_t, result.end_t]); setCursor(result.start_t)
            } catch (failure) { setError((failure as Error).message) }
          }}>
            <div className="inline-controls"><FormField label="Dominio"><select value={intervalMode} onChange={e => {
              setIntervalMode(e.target.value); setStart(''); setStop('')
            }}><option value="distance">Distancia (km)</option><option value="time">Tiempo (min)</option></select></FormField>
              <FormField label="Desde"><input type="number" min="0" step="any" required value={start} onChange={e => setStart(e.target.value)}/></FormField>
              <FormField label="Hasta"><input type="number" min="0" step="any" required value={stop} onChange={e => setStop(e.target.value)}/></FormField></div>
            <div className="form-actions"><button className="button primary">Calcular intervalo</button></div>
          </form>
          {interval && <Summary metrics={interval} compact/>}
        </Card>
        <Card title="Dificultad percibida" description="Esfuerzo global de la sesión, en una escala de 0 a 10.">
          <form onSubmit={async event => { event.preventDefault(); try {
            await send(`activities/${id}/`, { rpe: rpe === '' ? null : Number(rpe) }, 'PATCH'); changed()
          } catch (failure) { setError((failure as Error).message) } }}>
            <FormField label="RPE"><input type="number" min="0" max="10" step=".5" value={rpe} onChange={e => setRpe(e.target.value)}/></FormField>
            <div className="form-actions"><button className="button primary">Guardar RPE</button></div>
          </form>
          {activity.rpe != null && <p className="footnote">sRPE · {fmt(activity.rpe * Number(metrics.timer_s) / 60, 0)}</p>}
        </Card>
      </div>
      <Card title="Mejores potencias por duraci\u00f3n"><Efforts metrics={metrics}/></Card>
      <div className="dash-lower">
        <ZoneCard kind="power" edges={analysis.data?.zone_edges.power} times={metrics.power_zones_s}/>
        <ZoneCard kind="hr" edges={analysis.data?.zone_edges.hr} times={metrics.hr_zones_s}/>
      </div>
      <Card title="Calidad e incertidumbre">
        <div className="stats-grid">{Object.entries({ 'Muestras': 'samples', 'Duplicados temporales': 'duplicates',
          'Huecos grandes': 'large_gaps', 'Saltos de GPS': 'gps_jumps', 'Saltos de altitud': 'altitude_spikes',
          'Distancias discontinuas': 'distance_discontinuities' }).map(([label, key]) =>
            <div key={key}><span>{label}</span><strong>{fmt(analysis.data?.quality[key])}</strong></div>)}
          <div><span>Cadencia disponible</span><strong>{numeric(analysis.data?.quality.cadence_coverage) ?
            fmt(Number(analysis.data?.quality.cadence_coverage) * 100, 0, '%') : 'Ausente'}</strong></div>
          <div><span>Rueda libre inferida</span><strong>{duration(metrics.coasting_inferred_s)}</strong></div></div>
        {Boolean(analysis.data?.quality.wind_assumed_zero) && <p className="footnote">El modelo físico utiliza viento longitudinal de 0 m/s cuando no se registra viento.</p>}
        {metrics.uncertainty && Object.keys(metrics.uncertainty).length > 0 && <details><summary>Escenarios de sensibilidad</summary>
          <div className="compact-values">{Object.entries(metrics.uncertainty).map(([key, value]) => <div key={key}>
            <span>{key === 'work_kj' ? 'Escenarios de trabajo (kJ)' : key === 'kcal' ? 'Escenarios de gasto (kcal)' : key === 'active_kcal' ? 'Escenarios de gasto activo (kcal)' : 'Impacto en trabajo (kJ)'}</span>
            <b>{Array.isArray(value) ? value.map(v => fmt(v, 0)).join(' / ') :
              Object.entries(value).map(([name, n]) => `${name} ${fmt(n, 0)}`).join(' · ')}</b></div>)}</div></details>}
      </Card>
      {!!laps.data?.length && <Card title="Vueltas FIT"><div className="table-wrap"><table><thead><tr>
        <th>Vuelta</th><th>Tiempo</th><th>Distancia</th><th>Potencia media FIT</th></tr></thead><tbody>
        {laps.data.map(lap => <tr key={lap.number}><td>{lap.number}</td><td>{duration(lap.data.total_timer_time)}</td>
          <td>{scaled(lap.data.total_distance, 1000, 0, 'km')}</td><td>{fmt(lap.data.avg_power, 0, 'W')}</td></tr>)}
      </tbody></table></div></Card>}
    </>}
    {reanalyze && <Reanalysis activity={activity} baseline={reanalysisBaseline} close={() => setReanalyze(false)} changed={() => {
      setVersion(''); setBounds(null); select(undefined); changed()
    }}/>}
  </>
}
