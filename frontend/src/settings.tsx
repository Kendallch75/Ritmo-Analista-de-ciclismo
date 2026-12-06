import { useEffect, useState, type FormEvent } from 'react'
import { Bike, CircleGauge, Plus, Settings2 } from 'lucide-react'
import { day, fmt, methods, send, todayIso, type Activity, type Bike as BikeData, type Configuration, type Dict } from './api'
import { Heading } from './dashboard'
import { Card, Dialog, Empty, ErrorBox, FormField, useAll, useData } from './ui'

type Props = { revision: number; changed: () => void }
const heart = { ftp: 'FTP (W)', body_kg: 'Peso corporal (kg)', efficiency: 'Eficiencia metabólica', hr_max: 'FC máxima (lpm)',
  hr_rest: 'FC en reposo (lpm)', hr_threshold: 'FC de umbral (lpm)' }
const geometry: Record<string, [string, number]> = { step_m: ['Paso (m)', 10], before_m: ['Ventana anterior (m)', 50],
  after_m: ['Ventana posterior (m)', 50], change_pp: ['Cambio importante (pp)', 3], flat_pct: ['Umbral de llano (%)', 1.5],
  persistence_m: ['Persistencia (m)', 50], min_segment_m: ['Segmento mínimo (m)', 100],
  max_interpolation_m: ['Hueco máximo (m)', 150], hysteresis_pp: ['Histéresis (pp)', .4] }
const ruleLabels = { short_sleep_hours: 'Umbral de sueño (h)', high_fatigue: 'Fatiga elevada (0–10)', hard_if: 'IF exigente',
  hard_sessions: 'Sesiones exigentes en tres días', streak_days: 'Días consecutivos de alerta',
  known_days: 'Días mínimos con carga en una semana', readiness_min: 'Disponibilidad mínima para calidad' }
const qualityFocus = { endurance: 'Resistencia en Z2', tempo: 'Tempo', sweetspot: 'Sweet Spot',
  threshold: 'Umbral', vo2max: 'VO₂ máx.', race: 'Preparación para competición' }
const readinessLabels: Record<string, string> = { sleep_hours: 'Sueño', hrv: 'HRV', resting_hr: 'FC en reposo',
  soreness: 'Molestia muscular', fatigue: 'Fatiga subjetiva', rpe: 'RPE reciente', balance: 'Balance de carga', recent_load: 'Carga reciente' }

export function Profile({ revision, changed, showZones = false }: Props & { showZones?: boolean }) {
  const athlete = useData<Dict & { current: Dict }>('athletes/', revision)
  const history = useData<Dict[]>('athletes/metrics/', revision)
  const settings = useData<Dict>('settings/', revision)
  const [error, setError] = useState('')
  const [zoneError, setZoneError] = useState('')
  const [saved, setSaved] = useState('')
  const zoneSettingsReady = !settings.loading && !athlete.loading
  useEffect(() => {
    if (showZones && zoneSettingsReady) document.getElementById('zonas-entrenamiento')?.scrollIntoView()
  }, [showZones, zoneSettingsReady])
  async function update(event: FormEvent<HTMLFormElement>, section: string) {
    event.preventDefault()
    const reportError = section === 'zones' ? setZoneError : setError
    reportError(''); setSaved('')
    const entries: Dict = Object.fromEntries(new FormData(event.currentTarget))
    try {
      if (section === 'profile') {
        for (const key of ['age', 'height_cm', 'weekly_hours']) entries[key] = entries[key] === '' ? null : Number(entries[key])
        await send('athletes/', entries, 'PATCH')
      } else if (section === 'metrics') {
        for (const key of Object.keys(heart)) entries[key] = entries[key] === '' ? null : Number(entries[key])
        await send('athletes/metrics/', entries)
      } else if (section === 'zones') {
        for (const key of ['power_zone_edges', 'hr_zone_edges']) {
          entries[key] = String(entries[key]).trim().split(/\s+/).map(value => Number(value.replace(',', '.')) / 100)
        }
        entries.ftp_factor = Number(entries.ftp_factor)
        await send('settings/', entries, 'PATCH')
      } else {
        const options = { ...entries }
        for (const key of ['ctl_days', 'atl_days', 'trimp_a', 'trimp_b']) options[key] = Number(entries[key])
        options.map_tiles = entries.map_tiles === 'on'
        options.tsb_thresholds = String(entries.tsb_thresholds).split(',').map(value => Number(value.trim()))
        options.geometry = Object.fromEntries(Object.keys(geometry).map(key => [key, Number(entries[key])]))
        options.readiness_weights = Object.fromEntries(Object.keys(readinessLabels).map(key => [key, Number(entries[key])]))
        options.recommendation_rules = { quality_focus: entries.quality_focus,
          ...Object.fromEntries(Object.keys(ruleLabels).map(key => [key, Number(entries[key])])) }
        for (const key of [...Object.keys(geometry), ...Object.keys(readinessLabels), ...Object.keys(ruleLabels), 'quality_focus']) delete options[key]
        await send('settings/', options, 'PATCH')
      }
      setSaved(section); changed()
    } catch (failure) { reportError((failure as Error).message) }
  }
  function footer(section: string, label: string) {
    return <footer className="form-actions">{saved === section && <span className="tag" role="status">Cambios guardados</span>}
      <button className="button primary">{label}</button></footer>
  }
  return <>
    <Heading title="Configuración" intro="Perfil del ciclista, parámetros históricos y preferencias del análisis."/>
    <ErrorBox message={error || athlete.error || history.error || settings.error}/>
    <div className="dash-lower">
      <Card title="Perfil del ciclista">
        {athlete.data && <form key={revision} onSubmit={e => update(e, 'profile')}>
          <div className="form-grid">
            <FormField label="Nombre"><input required name="name" defaultValue={String(athlete.data.name)}/></FormField>
            <FormField label="Edad"><input name="age" type="number" min="5" max="120" defaultValue={String(athlete.data.age ?? '')}/></FormField>
            <FormField label="Altura (cm)"><input name="height_cm" type="number" min="80" max="250" step=".1" defaultValue={String(athlete.data.height_cm ?? '')}/></FormField>
            <FormField label="Horas disponibles por semana"><input name="weekly_hours" type="number" min="0" max="168" step=".5" defaultValue={String(athlete.data.weekly_hours ?? '')}/></FormField>
            <FormField label="Experiencia"><input name="experience" maxLength={80} defaultValue={String(athlete.data.experience ?? '')}/></FormField>
          </div>
          <FormField label="Objetivos deportivos"><textarea name="goals" rows={2} defaultValue={String(athlete.data.goals ?? '')}/></FormField>
          {footer('profile', 'Guardar perfil')}
        </form>}
      </Card>
      <Card title="Registrar valores con fecha" description="Al analizar una actividad se usan los valores vigentes en la fecha del FIT.">
        {athlete.data && <form key={revision} onSubmit={e => update(e, 'metrics')}>
          <div className="form-grid"><FormField label="Vigente desde"><input name="effective_on" required type="date" defaultValue={todayIso()}/></FormField>
            {Object.entries(heart).map(([key, label]) => <FormField key={key} label={label}>
              <input name={key} type="number" step={key.startsWith('hr_') ? '1' : 'any'}
                defaultValue={String(athlete.data?.current[key] ?? '')} required={key === 'body_kg' || key === 'efficiency'}/></FormField>)}
          </div><FormField label="Tipo de prueba o nota"><input name="note" maxLength={120} placeholder="Prueba FTP, cambio de peso…"/></FormField>
          {footer('metrics', 'Guardar valores')}
        </form>}
      </Card>
    </div>
    <div id="zonas-entrenamiento">
      <Card title="Zonas de entrenamiento" description="Escribe los límites superiores en orden ascendente, separados por espacios.">
        <ErrorBox message={zoneError}/>
        {settings.data && <form key={JSON.stringify([settings.data.power_zone_edges, settings.data.hr_zone_edges,
          settings.data.hr_zone_mode, settings.data.ftp_factor])} onSubmit={e => update(e, 'zones')}>
          <div className="form-grid">
            <FormField label="Límites de potencia (% del FTP)"><input name="power_zone_edges" required
              defaultValue={(settings.data.power_zone_edges as number[]).map(value => fmt(value * 100, 6)).join(' ')}/></FormField>
            <FormField label="Referencia de pulso"><select name="hr_zone_mode" defaultValue={String(settings.data.hr_zone_mode)}>
              <option value="max">Frecuencia máxima</option><option value="reserve">Frecuencia de reserva</option>
              <option value="threshold">Frecuencia de umbral</option></select></FormField>
            <FormField label="Límites de pulso (% de la referencia)"><input name="hr_zone_edges" required
              defaultValue={(settings.data.hr_zone_edges as number[]).map(value => fmt(value * 100, 6)).join(' ')}/></FormField>
            <FormField label="Factor FTP de 20 min"><input name="ftp_factor" required type="number" min=".65" max="1.15"
              step="any" defaultValue={String(settings.data.ftp_factor)}/></FormField>
          </div>
          <p className="footnote">Al importar un FIT, el mejor esfuerzo continuo de 20 min multiplicado por este factor actualiza el FTP si supera el valor vigente.</p>
          {footer('zones', 'Guardar zonas')}
        </form>}
      </Card>
    </div>
    <Card title="Historial del ciclista">
      {history.data?.length ? <div className="table-wrap"><table><thead><tr><th>Fecha efectiva</th><th>Peso</th><th>FTP</th>
        <th>FC umbral</th><th>Eficiencia</th><th>Nota</th></tr></thead><tbody>
        {history.data.map(row => <tr key={String(row.id)}><td>{row.effective_on === '1900-01-01' ? 'Inicial' :
          day(String(row.effective_on), { day: 'numeric', month: 'short', year: 'numeric' })}</td>
          <td>{fmt(row.body_kg, 0, 'kg')}</td><td>{fmt(row.ftp, 0, 'W')}</td><td>{fmt(row.hr_threshold, 0, 'lpm')}</td>
          <td>{fmt(Number(row.efficiency) * 100, 0, '%')}</td><td>{String(row.note || '—')}</td></tr>)}
      </tbody></table></div> : <Empty>Sin valores registrados.</Empty>}
    </Card>
    <Card title="Preferencias de análisis" action={<span className="metric-icon tone-green"><Settings2 size={18}/></span>}>
      {settings.data && <form key={revision} onSubmit={e => update(e, 'options')}>
        <div className="form-grid">
          <FormField label="Serie principal de carga"><select name="load_method" defaultValue={String(settings.data.load_method)}>
            {Object.entries(methods).map(([key, label]) => <option value={key} key={key}>{label}</option>)}</select></FormField>
          {Object.entries({ ctl_days: 'Constante CTL (días)', atl_days: 'Constante ATL (días)', trimp_a: 'Coeficiente TRIMP a',
            trimp_b: 'Coeficiente TRIMP b' }).map(([key, label]) =>
            <FormField label={label} key={key}><input name={key} required type="number" step="any" defaultValue={String(settings.data?.[key] ?? '')}/></FormField>)}
          <FormField label="Umbrales TSB de la serie TSS"><input name="tsb_thresholds" required defaultValue={String(settings.data.tsb_thresholds)}/></FormField>
        </div>
        <label className="check"><input type="checkbox" name="map_tiles" defaultChecked={Boolean(settings.data.map_tiles)}/>
          Activar teselas de OpenStreetMap al consultar rutas</label>
        <details><summary>Geometría predeterminada</summary><div className="form-grid">
          {Object.entries(geometry).map(([key, [label, fallback]]) => <FormField label={label} key={key}>
            <input required type="number" name={key} step="any" defaultValue={String((settings.data?.geometry as Dict)?.[key] ?? fallback)}/></FormField>)}
        </div></details>
        <details><summary>Pesos de disponibilidad experimental</summary><div className="form-grid">
          {Object.entries(readinessLabels).map(([key, label]) => <FormField label={label} key={key}>
            <input required type="number" min="0" max="10" name={key} step=".1" defaultValue={String((settings.data?.readiness_weights as Dict)?.[key] ?? 1)}/></FormField>)}
        </div></details>
        <details><summary>Reglas de recomendación</summary><div className="form-grid">
          {Object.entries(ruleLabels).map(([key, label]) => <FormField label={label} key={key}>
            <input required type="number" name={key} step="any" defaultValue={String((settings.data?.recommendation_rules as Dict)?.[key] ?? '')}/></FormField>)}
          <FormField label="Sesión preferida con recuperación suficiente"><select name="quality_focus" defaultValue={String((settings.data.recommendation_rules as Dict)?.quality_focus ?? 'endurance')}>
            {Object.entries(qualityFocus).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></FormField>
        </div></details>
        {footer('options', 'Guardar preferencias')}
      </form>}
    </Card>
  </>
}

const configurationFields: [string, string, string | number][] = [
  ['name', 'Nombre', 'Habitual'], ['bicycle_kg', 'Peso de bicicleta (kg)', 9], ['extra_kg', 'Peso del equipo (kg)', 1],
  ['tires', 'Neumáticos', ''], ['surface', 'Superficie habitual', 'Asfalto normal'], ['position', 'Posición', 'Habitual'],
  ['cda', 'CdA (m²)', .32], ['crr', 'Crr', .004], ['drivetrain', 'Eficiencia de transmisión', .97],
  ['inertia_kg', 'Masa inercial equivalente (kg)', 0],
]

export function Bicycles({ revision, changed }: Props) {
  const bicycles = useAll<BikeData>('bicycles/', revision)
  const configs = useAll<Configuration>('bicycle-configurations/', revision)
  const [edit, setEdit] = useState<{ bike?: BikeData; config?: Configuration; newBike?: boolean }>()
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  return <>
    <Heading title="Bicicletas" intro="Administra configuraciones físicas para tus recorridos."
      action={<button className="button primary" onClick={() => { setEdit({ newBike: true }); setError('') }}><Plus size={17}/>Nueva bicicleta</button>}/>
    <ErrorBox message={bicycles.error || configs.error}/>
    <div className="bike-grid">
      {bicycles.data?.map(bike => <Card key={bike.id} title={bike.name} description={bike.bicycle_type}
        action={<span className="metric-icon tone-green"><Bike size={19}/></span>}>
        <div className="compact-values">{configs.data?.filter(config => config.bicycle === bike.id).map(config => <div key={config.id}>
          <span>{config.name} <small>{fmt(Number(config.bicycle_kg) + Number(config.extra_kg), 0, 'kg')} · CdA {fmt(config.cda, 0)}</small></span>
          <button className="text-link" onClick={() => { setEdit({ bike, config }); setError('') }}>Editar configuración</button>
        </div>)}</div>
        <footer className="form-actions">
          <button className="button secondary" onClick={() => { setEdit({ bike, newBike: true }); setError('') }}>Editar bicicleta</button>
          <button className="button secondary" onClick={() => { setEdit({ bike }); setError('') }}><Plus size={16}/>Configuración</button>
        </footer>
      </Card>)}
    </div>
    <Calibration revision={revision} changed={changed}/>
    {edit && <Dialog title={edit.newBike ? (edit.bike ? 'Editar bicicleta' : 'Nueva bicicleta') :
      (edit.config ? 'Editar configuración' : 'Nueva configuración')} close={() => { setEdit(undefined); setSaved(false) }}>
      <form onSubmit={async event => {
        event.preventDefault(); setSaved(false); setError('')
        const entries: Dict = Object.fromEntries(new FormData(event.currentTarget))
        try {
          if (edit.newBike) {
            const bike = await send<BikeData>(edit.bike ? `bicycles/${edit.bike.id}/` : 'bicycles/', entries, edit.bike ? 'PATCH' : 'POST')
            if (!edit.bike) setEdit({ bike })
            else setEdit(undefined)
          } else {
            for (const [key, , value] of configurationFields) if (typeof value === 'number') entries[key] = Number(entries[key])
            await send(edit.config ? `bicycle-configurations/${edit.config.id}/` : 'bicycle-configurations/',
              { ...entries, bicycle: edit.bike?.id }, edit.config ? 'PATCH' : 'POST')
            setEdit(undefined)
          }
          setSaved(true); changed()
        } catch (failure) { setError((failure as Error).message) }
      }}>
        <div className="form-grid">{edit.newBike ? <>
          <FormField label="Nombre"><input name="name" required maxLength={100} defaultValue={edit.bike?.name}/></FormField>
          <FormField label="Tipo de bicicleta"><input name="bicycle_type" required maxLength={80} defaultValue={edit.bike?.bicycle_type ?? 'Ruta'}/></FormField>
        </> : configurationFields.map(([key, label, fallback]) => <FormField label={label} key={key}>
          <input name={key} type={typeof fallback === 'number' ? 'number' : 'text'} step="any"
            defaultValue={String(edit.config?.[key] ?? fallback)} required={key === 'name' || typeof fallback === 'number'}/></FormField>)}
        </div><ErrorBox message={error}/><div className="form-actions"><button className="button primary">Guardar</button></div>
      </form>
    </Dialog>}
    {saved && !edit && <span className="sr-only" role="status">Cambios guardados</span>}
  </>
}

type CalibrationResult = { id: number; result: { parameters: Dict; validation: Dict; calibration: Dict } }
function Calibration({ revision, changed }: Props) {
  const activities = useAll<Activity>('activities/', revision)
  const history = useData<CalibrationResult[]>('calibration/', revision)
  const measured = activities.data?.filter(ride => Number(ride.metrics?.measured_s) > 0) ?? []
  const [error, setError] = useState('')
  const [result, setResult] = useState<CalibrationResult>()
  const [busy, setBusy] = useState(false)
  const [applied, setApplied] = useState(false)
  const [config, setConfig] = useState<number>()
  return <Card title="Calibración individual" description="Ajusta CdA y Crr con archivos de potenciómetro y una prueba independiente."
    action={<span className="metric-icon tone-blue"><CircleGauge size={18}/></span>}>
    {measured.length >= 2 ? <form onSubmit={async event => {
      event.preventDefault(); setBusy(true); setError(''); setApplied(false)
      const data = new FormData(event.currentTarget)
      const calibration = data.getAll('calibration').map(Number)
      try {
        setResult(await send<CalibrationResult>('calibration/', { calibration, validation: data.getAll('validation').map(Number),
          parameters: data.getAll('parameters'), robust: data.has('robust') }))
        setConfig(measured.find(item => item.id === calibration[0])?.configuration)
      } catch (failure) { setError((failure as Error).message) }
      finally { setBusy(false) }
    }}>
      <div className="form-grid">{[['calibration', 'Actividades para el ajuste'], ['validation', 'Actividades de validación']]
        .map(([key, label]) => <FormField key={key} label={label}><select multiple name={key} required>
          {measured.map(ride => <option key={ride.id} value={ride.id}>{ride.title}</option>)}</select></FormField>)}</div>
      <div className="checkboxes">{[['cda', 'CdA'], ['crr', 'Crr']].map(([key, label]) => <label className="check" key={key}>
        <input type="checkbox" name="parameters" value={key} defaultChecked={key === 'cda'}/>{label}</label>)}
        <label className="check"><input type="checkbox" name="robust" defaultChecked/>Ajuste robusto</label></div>
      <div className="form-actions"><button className="button primary" disabled={busy}>{busy ? 'Ajustando…' : 'Calibrar'}</button></div>
    </form> : <Empty icon={<CircleGauge size={22}/>}>Se requieren al menos dos actividades independientes con potencia medida.</Empty>}
    <ErrorBox message={error || activities.error || history.error}/>
    {(result ?? history.data?.[0]) && <div className="compact-values">
      {Object.entries((result ?? history.data![0]).result.parameters).map(([key, value]) => <div key={key}><span>{key}</span><b>{fmt(value, 0)}</b></div>)}
      {Object.entries({ mae_w: 'MAE de validación', rmse_w: 'RMSE de validación', bias_w: 'Sesgo medio de validación',
        work_error_kj: 'Error de trabajo (kJ)' }).map(([key, label]) => <div key={key}><span>{label}</span>
          <b>{fmt((result ?? history.data![0]).result.validation[key], 0)}</b></div>)}
    </div>}
    {config && result && <div className="form-actions"><button className="button secondary" disabled={applied}
      onClick={async () => { try { await send(`bicycle-configurations/${config}/`, result.result.parameters, 'PATCH'); setApplied(true); changed() }
        catch (failure) { setError((failure as Error).message) } }}>{applied ? 'Ajuste guardado' : 'Aplicar a la bicicleta'}</button></div>}
  </Card>
}
