import { useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { day, fmt, methods, send, todayIso, type Dict, type LoadPoint } from './api'
import { Heading } from './dashboard'
import { chartAxis, chartColors, chartCursor, chartGrid, chartTooltip } from './chart-theme'
import { Card, Empty, ErrorBox, FormField } from './ui'

const scenarios: Record<string, string> = { rest: 'Descanso completo', recovery: 'Recuperación activa',
  endurance: 'Resistencia', intense: 'Entrenamiento intenso', deload: 'Semana de descarga',
  race: 'Preparación para competir', custom: 'Personalizado' }
const scenarioDashes = [undefined, '5 3', undefined, '3 3', '8 4', '6 3 2 3', '2 3']
type Projection = { assumed_initial: boolean; method: string; scenarios: Record<string, LoadPoint[]> }

export function Simulator() {
  const [error, setError] = useState('')
  const [projection, setProjection] = useState<Projection>()
  const [field, setField] = useState<'ctl' | 'atl' | 'tsb'>('tsb')
  const [focus, setFocus] = useState(todayIso)
  const [workouts, setWorkouts] = useState<Dict[]>([])
  function edit(index: number, key: string, value: string) {
    setWorkouts(rows => rows.map((item, i) => i === index ? { ...item, [key]: value } : item))
  }
  const plotted = projection && Object.values(projection.scenarios)[0]?.map((row, index) => ({
    date: row.date, ...Object.fromEntries(Object.entries(projection.scenarios).map(([key, points]) => [key, points[index][field]])),
  }))
  return <>
    <Heading title="Simulador de carga" intro="Compara proyecciones de forma física, fatiga y balance para distintas sesiones."/>
    <Card title="Escenarios de entrenamiento">
      <form onSubmit={async event => {
        event.preventDefault(); setError('')
        const data = new FormData(event.currentTarget)
        try {
          setProjection(await send<Projection>('training/simulation/?method=' + data.get('method'), {
            start: focus, days: Number(data.get('days')), scenarios: data.getAll('scenario'),
            workouts: workouts.map(item => ({ day: item.day, title: 'Sesión simulada', kind: item.kind,
              duration_s: item.duration ? Number(item.duration) * 60 : null, np_w: item.np ? Number(item.np) : null,
              intensity: item.intensity ? Number(item.intensity) : null, load: item.load ? Number(item.load) : null })),
          }))
        } catch (failure) { setError((failure as Error).message) }
      }}>
        <div className="form-grid">
          <FormField label="Fecha inicial"><input type="date" required min={todayIso()} value={focus} onChange={e => setFocus(e.target.value)}/></FormField>
          <FormField label="Horizonte"><select name="days" defaultValue="14">{[3, 7, 14, 30, 42].map(value =>
            <option key={value} value={value}>{value} días</option>)}</select></FormField>
          <FormField label="Serie inicial"><select name="method"><option value="tss_estimated">{methods.tss_estimated}</option>
            <option value="tss_measured">{methods.tss_measured}</option></select></FormField>
        </div>
        <div className="checkboxes">{Object.entries(scenarios).map(([key, label]) => <label className="check" key={key}>
          <input type="checkbox" name="scenario" value={key} defaultChecked={['rest', 'endurance', 'intense', 'custom'].includes(key)}/>{label}</label>)}</div>
        {workouts.map((row, index) => <div className="scenario-row form-grid" key={index}>
          <FormField label="Día"><input type="date" required value={String(row.day)} onChange={e => edit(index, 'day', e.target.value)}/></FormField>
          <FormField label="Tipo"><select value={String(row.kind)} onChange={e => edit(index, 'kind', e.target.value)}>
            <option value="workout">Sesión</option><option value="rest">Descanso</option></select></FormField>
          {row.kind !== 'rest' && [['duration', 'Duración (min)'], ['np', 'NP (W)'], ['intensity', 'IF'], ['load', 'TSS']]
            .map(([key, label]) => <FormField key={key} label={label}><input type="number" min="0" step="any"
              value={String(row[key] ?? '')} onChange={e => edit(index, key, e.target.value)}/></FormField>)}
          <button className="button secondary" type="button" onClick={() => setWorkouts(items => items.filter((_, i) => i !== index))}>Quitar sesión</button>
        </div>)}
        <ErrorBox message={error}/><div className="form-actions">
          <button className="button secondary" type="button" onClick={() => setWorkouts([...workouts, { day: focus, kind: 'workout' }])}>Añadir sesión personalizada</button>
          <button className="button primary">Simular</button>
        </div>
      </form>
    </Card>
    <Card title="Evolución proyectada" description={projection?.assumed_initial ?
      'Punto de partida teórico en cero. La serie seleccionada todavía no tiene carga registrada.' : 'Proyección matemática a partir de la serie de carga elegida.'}
      action={<div className="switches">{(['ctl', 'atl', 'tsb'] as const).map(key => <button className={field === key ? 'active' : ''}
        onClick={() => setField(key)} key={key}>{key.toUpperCase()}</button>)}</div>}>
      {plotted?.length ? <ResponsiveContainer width="100%" height={335}><LineChart data={plotted}>
        <CartesianGrid vertical={false} stroke={chartGrid}/><XAxis tick={chartAxis} dataKey="date" tickFormatter={v => day(v)} minTickGap={25}/>
        <YAxis tick={chartAxis}/><Tooltip contentStyle={chartTooltip} cursor={chartCursor} labelFormatter={v => day(String(v))} formatter={v => fmt(v, 1)}/><Legend/>
        {Object.keys(projection?.scenarios ?? {}).map((key, index) => <Line key={key} dataKey={key} name={scenarios[key]}
          stroke={chartColors[index]} strokeDasharray={scenarioDashes[index]} strokeWidth={2.5} dot={false} isAnimationActive={false}/>)}
      </LineChart></ResponsiveContainer> : <Empty>Selecciona los escenarios y ejecuta la simulación.</Empty>}
    </Card>
  </>
}
