import { useMemo, useState, type ReactNode } from 'react'
import { Activity, ArrowUpRight, Bike, CalendarDays, ChartNoAxesCombined, Clock, Flag,
  Gauge, HeartPulse, Mountain, Scale, Sparkles, Target, Zap } from 'lucide-react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer,
  Tooltip, XAxis, YAxis } from 'recharts'
import { day, duration, fmt, methods, numeric, scaled, send, sources, type DashboardData, type Dict } from './api'
import { Card, Empty, ErrorBox, FormField, Loading, useData } from './ui'

import { chartAxis, chartColors, chartCursor, chartGrid, chartTooltip } from './chart-theme'
function Tile({ title, value, caption, icon, tone = 'green', explanation }: {
  title: string; value: string; caption: string; icon: ReactNode; tone?: string; explanation?: string
}) {
  return <Card title={title} className="metric-tile" explanation={explanation}
    action={<span className={`metric-icon tone-${tone}`}>{icon}</span>}>
    <strong>{value}</strong><small>{caption}</small>
  </Card>
}

function Definitions({ items }: { items: Record<string, string> }) {
  return <dl className="explanation-definitions">{Object.entries(items).map(([label, text]) =>
    <div key={label}><dt>{label}</dt><dd>{text}</dd></div>)}
  </dl>
}
export function Heading({ title, intro, action }: { title: string; intro: string; action?: ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1><p>{intro}</p></div>{action}</div>
}

export function FitnessChart({ data, days }: { data: DashboardData; days: number }) {
  const visible = data.series.slice(-days)
  const known = visible.some(row => row.ctl !== null)
  return <div className="chart-shell">
    <ResponsiveContainer width="100%" height={255}>
      <AreaChart data={visible} margin={{ left: -22, right: 10, top: 12, bottom: 2 }}>
        <defs><linearGradient id="ctlFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={chartColors[0]} stopOpacity={.25} /><stop offset="100%" stopColor={chartColors[0]} stopOpacity={.015} />
        </linearGradient></defs>
        <CartesianGrid stroke={chartGrid} vertical={false} strokeDasharray="3 4" />
        <XAxis dataKey="date" axisLine={false} tickLine={false} tick={chartAxis} tickFormatter={s => day(s)}
          minTickGap={28} />
        <YAxis axisLine={false} tickLine={false} tick={chartAxis} domain={known ? ['auto', 'auto'] : [0, 100]} />
        {known && <Tooltip labelFormatter={s => day(String(s))} contentStyle={chartTooltip} cursor={chartCursor}
          formatter={value => fmt(value, 1)} />}
        <Area dataKey="ctl" name="CTL · Forma física" stroke={chartColors[0]} fill="url(#ctlFill)" strokeWidth={2.5} isAnimationActive={false} />
        <Area dataKey="atl" name="ATL · Fatiga" stroke={chartColors[1]} fill="transparent" strokeWidth={2} isAnimationActive={false} />
        <Area dataKey="tsb" name="TSB · Balance" stroke={chartColors[2]} fill="transparent" strokeWidth={2} strokeDasharray="5 3" isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
    {!known && <div className="chart-overlay"><ChartNoAxesCombined size={25}/><strong>Tu historial empieza aquí</strong>
      <span>Registra sesiones con datos de carga para ver la evolución.</span></div>}
  </div>
}
export function Dashboard({ revision, importing, fitness = false }: {
  revision: number; importing: () => void; fitness?: boolean
}) {
  const state = useData<DashboardData>('training/dashboard/', revision)
  const [days, setDays] = useState(42)
  const [series, setSeries] = useState('load')
  const [period, setPeriod] = useState('weekly')
  const performance = useData<Curve>('performance/power-curve/', revision)
  const data = state.data
  const dateText = data?.today ? day(data.today, { weekday: 'long', day: 'numeric', month: 'long' }) : ''
  const profile = data?.profile
  const weight = numeric(profile?.body_kg), ftp = numeric(profile?.ftp)
  const labels: Record<string, string> = {load: 'Carga', distance_m: 'Distancia (km)', ascent_m: 'Desnivel (m)',
    moving_s: 'Tiempo (h)', work_kj: 'Trabajo (kJ)', kcal: 'Gasto (kcal)'}
  const history = data?.weeks.slice(-14).map(point => ({ ...point, distance_m: (numeric(point.distance_m) ?? 0) / 1000,
    moving_s: (numeric(point.moving_s) ?? 0) / 3600 }))
  return <>
    <Heading title={fitness ? 'Estado de forma' : 'Resumen de entrenamiento'}
      intro={fitness ? 'Forma física, fatiga y balance de tu carga de entrenamiento.' :
        'Tu rendimiento, tus rutas y la evolución de tu entrenamiento.'}
      action={dateText && <span className="date-chip"><CalendarDays size={17}/>{dateText}</span>} />
    <ErrorBox message={state.error}/>
    {!data && state.loading && <Loading/>}
    {data && <>
      <div className="metrics-grid">
        <Tile title="Forma física" value={fmt(data.latest.ctl, 1)} caption="Carga crónica · CTL" icon={<Activity size={19}/>}
          explanation="Promedio ponderado de tu carga a largo plazo. Resume cómo has entrenado en las últimas semanas."/>
        <Tile title="Fatiga" value={fmt(data.latest.atl, 1)} caption="Carga aguda · ATL" icon={<Zap size={19}/>} tone="blue"
          explanation="Promedio ponderado de tu carga a corto plazo. Reacciona con rapidez a las sesiones recientes y al descanso."/>
        <Tile title="Balance de carga" value={fmt(data.latest.tsb, 1)} caption="Al inicio del día · TSB" icon={<Target size={19}/>} tone="neutral"
          explanation="Forma física menos fatiga al inicio del día. Un valor negativo indica que la carga reciente supera tu nivel habitual."/>
        <Tile title="Disponibilidad" value={fmt(data.readiness.score, 0, '/ 100')} caption={data.readiness.score === null ?
          'Registro insuficiente' : 'Indicador experimental'} icon={<HeartPulse size={19}/>}
          explanation="Puntuación experimental de 0 a 100 basada en los datos disponibles de recuperación y carga de entrenamiento." />
      </div>
      <div className="dashboard-middle">
        <Card title="Evolución de la carga" description={`${methods[data.method]} · forma física, fatiga y balance`}
          explanation="Muestra cómo cambian la carga a largo plazo (CTL), la carga reciente (ATL) y su diferencia al comenzar el día (TSB). Los botones cambian el período visible."
          action={<div className="switches" aria-label="Período">
            {[28, 42, 90].map(period => <button className={days === period ? 'active' : ''} key={period} onClick={() => setDays(period)}>{period} d</button>)}
          </div>}>
          <FitnessChart data={data} days={days} />
          <div className="chart-legend">{[['Forma física', 0], ['Fatiga', 1], ['Balance', 2]].map(([label, shade]) =>
            <span key={label}><i style={{ background: chartColors[Number(shade)] }}/>{label}</span>)}</div>
          {!data.latest.initialized && <p className="footnote">Historial en inicialización. Los días sin datos se mantienen como desconocidos.</p>}
        </Card>
        <Card title="Recomendación de hoy" className="today-card" action={<span className="recommend-icon"><Flag size={20}/></span>}
          explanation="Sugerencia de entrenamiento basada en tu carga reciente y los datos de recuperación que registraste.">
          <h3>{data.recommendation.title}</h3>
          <ul>{data.recommendation.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
          {data.recommendation.state && <span className="tag">{data.recommendation.state}</span>}
          <a href="#entrenamiento" className="recommend-link">Registrar recuperación <ArrowUpRight size={16}/></a>
        </Card>
      </div>
      <Card title="Esta semana" action={<a className="text-link" href="#calendario">Ver calendario <ArrowUpRight size={15}/></a>}
        explanation={<Definitions items={{
          Carga: `Suma de la carga registrada desde el lunes mediante ${methods[data.method]}.`,
          Distancia: 'Kilómetros acumulados en las actividades de la semana.',
          'Tiempo en movimiento': 'Tiempo que estuviste en movimiento durante tus actividades.',
          'Desnivel positivo': 'Suma de los metros ganados en las subidas.',
          'Sesiones exigentes': 'Actividades con intensidad de 0,90 o más, o esfuerzo percibido de 7 sobre 10 o más.',
          'Descansos confirmados': 'Días que marcaste como descanso en el calendario.',
          Monotonía: 'Carga media diaria dividida por su desviación estándar. Sube cuando haces cargas parecidas cada día.',
          Strain: 'Carga total de la semana multiplicada por la monotonía.',
        }}/> }>
        <div className="week-strip">
          {[
            [<Zap size={18}/>, 'Carga', fmt(data.week.load, 0)],
            [<Bike size={18}/>, 'Distancia', scaled(data.week.distance_m, 1000, 1, 'km')],
            [<Clock size={18}/>, 'Tiempo en movimiento', duration(data.week.moving_s)],
            [<Mountain size={18}/>, 'Desnivel positivo', fmt(data.week.ascent_m, 0, 'm')],
          ].map(([icon, label, value]) => <div className="week-item" key={String(label)}>{icon}<div><span>{label}</span><strong>{value}</strong></div></div>)}
        </div>
        <div className="week-strip week-extra">
          {Object.entries({ hard: 'Sesiones exigentes', rest: 'Descansos confirmados', monotony: 'Monotonía', strain: 'Strain' }).map(([key, label]) =>
            <div className="week-item" key={key}><div><span>{label}</span><strong>{fmt(data.week[key], key === 'monotony' ? 2 : 0)}</strong></div></div>)}
        </div>
      </Card>
      <div className="dash-lower">
        <Card title="Actividades recientes" action={<a className="text-link" href="#actividades">Ver todas <ArrowUpRight size={15}/></a>}
          explanation="Cada salida muestra fecha, distancia, tiempo en movimiento y potencia media. La etiqueta indica el origen de la potencia.">
          {!data.recent.length ? <Empty><strong>Aún no hay actividades</strong><p>Importa tu primer FIT para analizar tu recorrido.</p>
            <button className="button secondary" onClick={importing}>Importar un archivo</button></Empty> :
            <div className="recent-list">{data.recent.map(activity => <a href={`#actividades/${activity.id}`} key={activity.id}>
              <span className="metric-icon tone-green"><Bike size={18}/></span>
              <div><strong>{activity.title}</strong><small>{day(activity.date)} · {scaled(activity.distance_m, 1000, 1, 'km')} · {duration(activity.moving_s)}</small></div>
              <strong>{fmt(activity.power_mean_w, 0, 'W')}</strong><span className="tag">{sources[String(activity.power_source)] ?? 'Sin potencia'}</span></a>)}</div>}
        </Card>
        <Card title="Perfil del ciclista" action={<a className="text-link" href="#configuracion">Editar <ArrowUpRight size={15}/></a>}
          explanation={<Definitions items={{
            'FTP actual': 'Potencia umbral funcional en vatios, usada como referencia para tus zonas y el TSS.',
            'Peso corporal': 'Tu último peso registrado con vigencia para hoy.',
            'FTP relativo': 'FTP dividido por el peso corporal, en vatios por kilogramo.',
          }}/> }>
          <div className="compact-values"><div><Zap size={17}/><span>FTP actual</span><b>{fmt(ftp, 0, 'W')}</b></div>
            <div><Scale size={17}/><span>Peso corporal</span><b>{fmt(weight, 1, 'kg')}</b></div>
            <div><Gauge size={17}/><span>FTP relativo</span><b>{fmt(ftp && weight ? ftp / weight : null, 2, 'W/kg')}</b></div></div>
        </Card>
      </div>
      <div className="dash-lower">
        <Card title="Curva de potencia" action={<a className="text-link" href="#rendimiento">Ver rendimiento <ArrowUpRight size={15}/></a>}
          explanation="Tu mejor potencia media para cada duración. Las curvas muestran por separado los esfuerzos medidos y los estimados.">
          <CurveChart data={performance.data} height={238}/>
        </Card>
        <Card title="Evolución de FTP, peso y W/kg"
          explanation="Historial de los valores que registraste. La línea de W/kg divide el FTP entre el peso vigente en cada fecha.">
          <HistoryChart history={performance.data?.history ?? []}/>
        </Card>
      </div>
      <div className="dash-lower">
        <Card title="Historial de carga y volumen" explanation={period === 'monthly' ?
          `Cada barra suma la carga del mes mediante ${methods[data.method]}.` :
          `Cada barra muestra el total semanal de ${labels[series].toLowerCase()}.`}
          action={<div className="inline-controls">
          <select aria-label="Período de historial" value={period} onChange={e => { setPeriod(e.target.value); setSeries('load') }}>
            <option value="weekly">Semanal</option><option value="monthly">Mensual</option></select>
          {period === 'weekly' && <select aria-label="Métrica semanal" value={series} onChange={e => setSeries(e.target.value)}>
            {Object.entries(labels).map(([key, text]) => <option key={key} value={key}>{text}</option>)}</select>}
        </div>}>
          {data.recent.length ? <ResponsiveContainer width="100%" height={205}><BarChart data={period === "monthly" ? data.months.map(row => ({ ...row, date: row.date + "-01" })) : history} margin={{ left: -12 }}>
            <CartesianGrid vertical={false} stroke={chartGrid}/><XAxis dataKey="date" tickFormatter={v => day(v)} tick={chartAxis} minTickGap={24}/>
            <YAxis tick={chartAxis}/><Tooltip labelFormatter={v => day(String(v))} contentStyle={chartTooltip} cursor={{ fill: 'var(--hover-surface)' }}/>
            <Bar dataKey={series} name={labels[series]} fill={chartColors[0]} activeBar={{ fill: 'var(--hover)' }} radius={[5, 5, 0, 0]} isAnimationActive={false}/>
          </BarChart></ResponsiveContainer> : <Empty icon={<ChartNoAxesCombined size={23}/>}>Sin historial semanal</Empty>}
        </Card>
        <Card title="Distribución de potencia" description="Tiempo por zona esta semana"
          explanation="Tiempo acumulado en cada rango de intensidad, de Z1 a Z7. Las zonas de cada salida se basan en el FTP que tenías en su fecha.">
          <ZoneChart values={Array.isArray(data.week.power_zones_s) && data.week.power_zones_s.some(v => Number(v) > 0) ?
            data.week.power_zones_s : undefined}/>
        </Card>
      </div>
    </>}
  </>
}

export function ZoneChart({ values }: { values?: unknown[] }) {
  if (!values?.length) return <Empty icon={<Gauge size={21}/>}>Zonas sin datos suficientes</Empty>
  const operational = ['Recuperación', 'Resistencia', 'Tempo', 'Umbral', 'VO₂ máx.', 'Anaeróbica', 'Neuromuscular']
  const peak = Math.max(1, ...values.map(Number))
  return <div className="zones">{values.map((value, index) => <div key={index}>
    <b>Z{index + 1}</b><span>{values.length === 7 ? operational[index] : ''}</span>
    <i><em style={{ width: (Number(value) / peak * 100) + '%' }}/></i><strong>{duration(value)}</strong>
  </div>)}</div>
}

type Curve = {
  measured: Record<string, { watts: number }>; estimated: Record<string, { watts: number }>;
  ftp: number | null; ftp_20min_w: number | null; ftp_20min_source: string | null; ftp_factor: number; ftp_curve_w: number | null; ftp_curve_source: string | null; history: Dict[]
}
function CurveChart({ data, height }: { data?: Curve; height: number }) {
  const points = useMemo(() => data ? Array.from(new Set([...Object.keys(data.measured), ...Object.keys(data.estimated)]))
    .map(Number).sort((a, b) => a - b).map(seconds => ({ seconds, measured: data.measured[seconds]?.watts,
      estimated: data.estimated[seconds]?.watts })) : [], [data])
  if (!points.length) return <Empty>Importa actividades con una señal de potencia suficiente.</Empty>
  return <ResponsiveContainer width="100%" height={height}><LineChart data={points}>
    <CartesianGrid vertical={false} stroke={chartGrid}/><XAxis dataKey="seconds" tickFormatter={s => duration(s)} tick={chartAxis}/>
    <YAxis width={42} tick={chartAxis}/><Tooltip labelFormatter={s => duration(s)} contentStyle={chartTooltip} cursor={chartCursor}/><Legend/>
    <Line dataKey="measured" name="Medida (W)" stroke={chartColors[0]} strokeWidth={2.5} connectNulls isAnimationActive={false}/>
    <Line dataKey="estimated" name="Estimada (W)" stroke={chartColors[1]} strokeWidth={2.5} connectNulls isAnimationActive={false}/>
  </LineChart></ResponsiveContainer>
}
function HistoryChart({ history }: { history: Dict[] }) {
  if (history.length < 2) return <Empty>Registra valores fechados en tu perfil.</Empty>
  const data = [...history].reverse().map(row => ({ ...row, ratio: row.ftp && row.body_kg ?
    Number(row.ftp) / Number(row.body_kg) : null }))
  return <ResponsiveContainer width="100%" height={235}><LineChart data={data}>
    <CartesianGrid vertical={false} stroke={chartGrid}/><XAxis dataKey="effective_on" tickFormatter={s => s === '1900-01-01' ? 'Inicial' : day(s)} tick={chartAxis}/>
    <YAxis yAxisId="ftp" width={39} tick={chartAxis}/><YAxis yAxisId="kg" orientation="right" width={32} tick={chartAxis}/>
    <YAxis yAxisId="ratio" orientation="right" width={29} tick={chartAxis}/>
    <Tooltip contentStyle={chartTooltip} cursor={chartCursor} labelFormatter={s => s === '1900-01-01' ? 'Inicial' : day(String(s))} formatter={v => fmt(v, 2)}/><Legend/>
    <Line yAxisId="ftp" dataKey="ftp" name="FTP (W)" stroke={chartColors[0]} strokeWidth={2}/>
    <Line yAxisId="kg" dataKey="body_kg" name="Peso (kg)" stroke={chartColors[2]} strokeWidth={2}/>
    <Line yAxisId="ratio" dataKey="ratio" name="FTP (W/kg)" stroke={chartColors[1]} strokeWidth={2}/>
  </LineChart></ResponsiveContainer>
}

export function Performance({ revision }: { revision: number }) {
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [error, setError] = useState('')
  const [result, setResult] = useState<Dict>()
  const [efforts, setEfforts] = useState([{ duration_s: '180', watts: '' }, { duration_s: '420', watts: '' }, { duration_s: '720', watts: '' }])
  const state = useData<Curve>(`performance/power-curve/?start=${start}&end=${end}`, revision)
  const data = state.data
  return <>
    <Heading title="Rendimiento" intro="Potencia por duración, historial del ciclista y pruebas de umbral." />
    <ErrorBox message={state.error}/>
    <div className="metrics-grid">
      <Tile title="FTP configurado" value={fmt(data?.ftp, 0, 'W')} caption="Perfil vigente" icon={<Zap size={18}/>}/>
      <Tile title="FTP orientativo" value={fmt(data?.ftp_20min_w, 0, 'W')} caption={data?.ftp_20min_source ?
        `20 min · ${sources[data.ftp_20min_source]} × ${data.ftp_factor}` : 'Mejor esfuerzo de 20 min'} icon={<Target size={18}/>} tone="blue"/>
      <Tile title="Potencia crítica" value={fmt(result?.cp_w, 0, 'W')} caption="Prueba de esfuerzos máximos" icon={<Gauge size={18}/>} tone="neutral"/>
      <Tile title="Trabajo sobre CP" value={scaled(result?.w_prime_j, 1000, 1, 'kJ')} caption="Capacidad de trabajo · W′" icon={<Sparkles size={18}/>}/>
    </div>
    <Card title="Curva de potencia" action={<div className="inline-controls"><FormField label="Desde"><input type="date" value={start}
      onChange={e => setStart(e.target.value)}/></FormField><FormField label="Hasta"><input type="date" value={end}
      onChange={e => setEnd(e.target.value)}/></FormField></div>}>
      {state.loading && !data ? <Loading/> : <CurveChart data={data} height={320}/>}
      {data?.ftp_curve_w != null && <p className="footnote">Referencia experimental de 40 min según la curva {sources[String(data.ftp_curve_source)]?.toLowerCase()} · {fmt(data.ftp_curve_w, 0, 'W')}</p>}
      <p className="footnote">Los esfuerzos explosivos estimados tienen mayor incertidumbre.</p>
    </Card>
    <div className="dash-lower">
      <Card title="Historial de FTP y peso" action={<a className="text-link" href="#configuracion">Registrar prueba <ArrowUpRight size={15}/></a>}>
        <HistoryChart history={data?.history ?? []}/>
      </Card>
      <Card title="Ajuste de potencia crítica" description="Introduce al menos tres esfuerzos máximos de 2 a 20 minutos.">
        <form onSubmit={async event => { event.preventDefault(); setError('')
          try { setResult(await send<Dict>('performance/critical-power/', { efforts: efforts.map(item =>
            ({ duration_s: Number(item.duration_s), watts: Number(item.watts) })) })) }
          catch (failure) { setError((failure as Error).message) }
        }}>
          {efforts.map((item, index) => <div key={index} className="inline-controls">
            <FormField label="Duración (s)"><input type="number" required min="120" max="1200" value={item.duration_s}
              onChange={e => setEfforts(rows => rows.map((row, i) => i === index ? { ...row, duration_s: e.target.value } : row))}/></FormField>
            <FormField label="Potencia (W)"><input type="number" required min="1" value={item.watts}
              onChange={e => setEfforts(rows => rows.map((row, i) => i === index ? { ...row, watts: e.target.value } : row))}/></FormField>
          </div>)}
          <ErrorBox message={error}/><div className="form-actions"><button className="button secondary" type="button"
            onClick={() => setEfforts([...efforts, { duration_s: '', watts: '' }])}>Añadir esfuerzo</button>
            <button className="button primary">Calcular</button></div>
          {result && <p className="footnote">RMSE del ajuste {fmt(result.rmse_w, 1, 'W')}</p>}
        </form>
      </Card>
    </div>
  </>
}
