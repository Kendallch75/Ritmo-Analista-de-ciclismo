import { useMemo, useState } from 'react'
import { Bike, CalendarDays, ChevronLeft, ChevronRight, HeartPulse, Plus, Trash2 } from 'lucide-react'
import { api, day, duration, fmt, methods, scaled, send, todayIso,
  type Dict, type LoadPoint } from './api'
import { Heading } from './dashboard'
import { Card, Dialog, Empty, ErrorBox, FormField, useData } from './ui'

export function Training({ revision, changed }: { revision: number; changed: () => void }) {
  const [selected, setSelected] = useState(todayIso)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const records = useData<Dict[]>('training/recovery/', revision)
  const record = records.data?.find(row => row.day === selected)
  const inputFields = [
    ['sleep_hours', 'Sueño (h)', 0, 24], ['hrv', 'HRV (ms)', 1, 300], ['resting_hr', 'Pulso en reposo (lpm)', 25, 200],
    ['fatigue', 'Fatiga general (0–10)', 0, 10], ['soreness', 'Molestia muscular (0–10)', 0, 10],
  ] as const
  const flags = { illness: 'Enfermedad', pain: 'Dolor anormal', symptoms: 'Síntomas preocupantes' }
  return <>
    <Heading title="Entrenamiento y recuperación" intro="Registra tus sensaciones y consulta tu historial de recuperación." />
    <Card title="Registro de recuperación" action={<span className="metric-icon tone-green"><HeartPulse size={18}/></span>}>
      <FormField label="Fecha"><input type="date" value={selected} max={todayIso()} onChange={e => {
        if (e.target.value) { setSelected(e.target.value); setSaved(false) }
      }}/></FormField>
      <form key={selected + (records.loading ? '-loading' : '-ready')} onSubmit={async event => {
        event.preventDefault(); setError(''); setSaved(false)
        const fields = new FormData(event.currentTarget)
        const payload: Dict = { day: selected, notes: fields.get('notes') ?? '' }
        for (const [key] of inputFields) payload[key] = fields.get(key) === '' ? null : Number(fields.get(key))
        for (const key of Object.keys(flags)) payload[key] = fields.has(key)
        try { await send('training/recovery/', payload); setSaved(true); changed() }
        catch (failure) { setError((failure as Error).message) }
      }}>
        <div className="form-grid">{inputFields.map(([key, title, min, max]) => <FormField key={key} label={title}>
          <input name={key} type="number" min={min} max={max} step={key === 'resting_hr' ? '1' : '.1'} defaultValue={String(record?.[key] ?? '')}/>
        </FormField>)}</div>
        <div className="checkboxes">{Object.entries(flags).map(([key, label]) =>
          <label className="check" key={key}><input type="checkbox" name={key} defaultChecked={Boolean(record?.[key])}/>{label}</label>)}</div>
        <FormField label="Notas"><textarea name="notes" rows={3} defaultValue={String(record?.notes ?? '')}/></FormField>
        <ErrorBox message={error || records.error}/>
        <div className="form-actions">{saved && <span role="status" className="tag">Registro guardado</span>}
          <button className="button primary">Guardar registro</button></div>
      </form>
    </Card>
    <LoadConversion/>
    <Card title="Historial de recuperación">
      {records.data?.length ? <div className="table-wrap"><table><thead><tr><th>Fecha</th><th>Sueño</th><th>HRV</th>
        <th>Pulso</th><th>Fatiga</th><th>Molestia</th></tr></thead><tbody>
        {records.data.map(row => <tr key={String(row.day)}><td><button className="text-link" onClick={() => setSelected(String(row.day))}>{day(String(row.day))}</button></td>
          <td>{fmt(row.sleep_hours, 0, 'h')}</td><td>{fmt(row.hrv, 0, 'ms')}</td><td>{fmt(row.resting_hr, 0, 'lpm')}</td>
          <td>{fmt(row.fatigue, 0)}</td><td>{fmt(row.soreness, 0)}</td></tr>)}
      </tbody></table></div> : <Empty icon={<HeartPulse size={22}/>}>Aún no hay registros.</Empty>}
    </Card>
  </>
}

function LoadConversion() {
  const [source, setSource] = useState('trimp')
  const [target, setTarget] = useState('srpe')
  const [query, setQuery] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const conversion = useData<Dict>(query, attempt)
  return <Card title="Conversión experimental de carga" description="Ajuste individual con sesiones que tienen valores en ambos métodos.">
    <form onSubmit={event => { event.preventDefault(); setQuery('training/load-conversion/?source=' + source + '&target=' + target); setAttempt(value => value + 1) }}>
      <div className="form-grid">
        <FormField label="Método de origen"><select value={source} onChange={e => setSource(e.target.value)}>
          {Object.entries(methods).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></FormField>
        <FormField label="Método de destino"><select value={target} onChange={e => setTarget(e.target.value)}>
          {Object.entries(methods).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></FormField>
      </div><ErrorBox message={conversion.error}/><div className="form-actions">
        <button className="button secondary" disabled={source === target || Boolean(query && conversion.loading)}>Ajustar conversión</button></div>
    </form>
    {conversion.data && <div className="compact-values">
      <div><span>Factor estimado</span><b>{fmt(conversion.data.factor, 0)}</b></div>
      <div><span>RMSE de validación</span><b>{fmt(conversion.data.validation_rmse, 0)}</b></div>
      <div><span>Sesiones de validación</span><b>{fmt(conversion.data.validation_count, 0)}</b></div>
    </div>}
  </Card>
}

function iso(date: Date) {
  return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, '0'), String(date.getDate()).padStart(2, '0')].join('-')
}
function offset(date: Date, days: number) {
  const newDate = new Date(date)
  newDate.setDate(newDate.getDate() + days)
  return newDate
}
type CalendarData = { method: string; planned: (Dict & { id: number; day: string; title: string; kind: string })[];
  actual: (Dict & { id: number; date: string; title: string })[]; daily: LoadPoint[]; projected: LoadPoint[] }

export function Calendar({ revision, changed }: { revision: number; changed: () => void }) {
  const [focus, setFocus] = useState(() => new Date(todayIso() + 'T12:00:00'))
  const [scope, setScope] = useState('month')
  const [selected, setSelected] = useState<string>()
  const [kind, setKind] = useState('workout')
  const [error, setError] = useState('')
  const today = todayIso()
  const dates = useMemo(() => {
    const anchor = scope === 'month' ? new Date(focus.getFullYear(), focus.getMonth(), 1, 12) : focus
    const start = offset(anchor, -((anchor.getDay() + 6) % 7))
    return Array.from({ length: scope === 'month' ? 42 : 7 }, (_, index) => offset(start, index))
  }, [focus, scope])
  const state = useData<CalendarData>(`training/calendar/?start=${iso(dates[0])}&end=${iso(dates[dates.length - 1])}`, revision)
  function move(amount: number) {
    setFocus(scope === 'month' ? new Date(focus.getFullYear(), focus.getMonth() + amount, 1, 12) : offset(focus, amount * 7))
  }
  function open(value: string) { setSelected(value); setKind('workout'); setError('') }
  return <>
    <Heading title="Calendario" intro="Entrenamientos realizados, sesiones planificadas y días de descanso."
      action={<button className="button primary" onClick={() => open(today)}><Plus size={18}/>Planificar</button>}/>
    <ErrorBox message={state.error}/>
    <Card title={day(iso(focus), { month: 'long', year: 'numeric' })} description={state.data ? methods[state.data.method] : undefined}
      action={<div className="inline-controls"><div className="switches"><button className={scope === 'month' ? 'active' : ''}
        onClick={() => setScope('month')}>Mes</button><button className={scope === 'week' ? 'active' : ''}
        onClick={() => setScope('week')}>Semana</button></div><button className="icon-btn" aria-label="Período anterior" onClick={() => move(-1)}><ChevronLeft size={19}/></button>
        <button className="icon-btn" aria-label="Período siguiente" onClick={() => move(1)}><ChevronRight size={19}/></button></div>}>
      <div className="calendar-wrap"><div className="calendar-grid">
        {['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'].map(label => <strong className="calendar-header" key={label}>{label}</strong>)}
        {dates.map(stamp => {
          const dateKey = iso(stamp)
          const workouts = state.data?.actual.filter(item => item.date === dateKey) ?? []
          const plans = state.data?.planned.filter(item => item.day === dateKey) ?? []
          const daily = state.data?.daily.find(item => item.date === dateKey)
          const projected = state.data?.projected.find(item => item.date === dateKey)
          return <div key={dateKey} className={`calendar-cell ${dateKey === today ? 'current-day' : ''} ${scope === 'month' && stamp.getMonth() !== focus.getMonth() ? 'outside' : ''}`}>
            <button className="calendar-day" onClick={() => open(dateKey)} aria-label={`Planificar ${dateKey}`}>{stamp.getDate()}<Plus size={14}/></button>
            {workouts.map(item => <a className="calendar-event" href={`#actividades/${item.id}`} key={item.id}><Bike size={13}/>
              <span>{item.title}<small>{duration(item.duration_s)} · {scaled(item.distance_m, 1000, 0, 'km')}
                {item.if != null && ` · IF ${fmt(item.if, 0)}`}</small></span></a>)}
            {plans.map(item => <button className={`calendar-event plan ${item.kind}`} key={item.id} onClick={() => open(dateKey)}>
              {item.title || (item.kind === 'rest' ? 'Descanso' : 'Sin información')}</button>)}
            {daily?.load != null && <small className="calendar-note">Carga {fmt(daily.load, 0)}</small>}
            {daily?.tsb != null && <small className="calendar-note">TSB {fmt(daily.tsb, 1)}</small>}
            {projected?.tsb != null && <small className="calendar-note">TSB proyectado {fmt(projected.tsb, 1)}</small>}
          </div>
        })}
      </div></div>
    </Card>
    {selected && <Dialog title={`Planificar · ${day(selected, { day: 'numeric', month: 'long' })}`} close={() => setSelected(undefined)}>
      {state.data?.planned.filter(item => item.day === selected).map(item => <div className="saved-plan" key={item.id}>
        <span>{item.title}</span><button className="icon-btn" aria-label={`Eliminar ${item.title}`} onClick={async () => {
          try { await api(`training/calendar/${item.id}/`, { method: 'DELETE' }); changed() }
          catch (failure) { setError((failure as Error).message) }
        }}><Trash2 size={17}/></button></div>)}
      <form onSubmit={async event => {
        event.preventDefault(); setError('')
        const fields = new FormData(event.currentTarget)
        const number = (key: string) => fields.get(key) ? Number(fields.get(key)) : null
        try {
          await send('training/calendar/', { day: selected, kind,
            title: fields.get('title') || (kind === 'rest' ? 'Descanso' : 'Sin información'),
            duration_s: number('minutes') === null ? null : Number(number('minutes')) * 60,
            np_w: number('np'), intensity: number('if'), load: number('tss') })
          changed(); setSelected(undefined)
        } catch (failure) { setError((failure as Error).message) }
      }}>
        <FormField label="Tipo"><select value={kind} onChange={e => setKind(e.target.value)}><option value="workout">Entrenamiento planificado</option>
          <option value="rest">Descanso confirmado</option><option value="missing">Día sin información</option></select></FormField>
        {kind === 'workout' && <><FormField label="Nombre"><input name="title" required maxLength={160}/></FormField>
          <div className="form-grid"><FormField label="Duración (min)"><input name="minutes" type="number" min="1" max="1440"/></FormField>
            <FormField label="Potencia normalizada (W)"><input name="np" type="number" min="0" max="1500"/></FormField>
            <FormField label="Factor de intensidad"><input name="if" type="number" min="0" max="3" step=".01"/></FormField>
            <FormField label="TSS previsto"><input name="tss" type="number" min="0" max="2000" step=".1"/></FormField></div></>}
        <ErrorBox message={error}/><div className="form-actions"><button className="button primary"><CalendarDays size={17}/>Guardar</button></div>
      </form>
    </Dialog>}
  </>
}
