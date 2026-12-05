import { useEffect, useState } from 'react'
import { api, send, type Activity, type Analysis, type Configuration, type Dict, type Job } from './api'
import { Dialog, ErrorBox, FormField, useAll } from './ui'

export function Reanalysis({ activity, baseline, close, changed }: {
  activity: Activity; baseline?: Analysis; close: () => void; changed: () => void
}) {
  const bikes = useAll<Configuration>('bicycle-configurations/')
  const [bike, setBike] = useState('')
  const [refresh, setRefresh] = useState(false)
  const [error, setError] = useState('')
  const [job, setJob] = useState<Job>()
  const busy = job?.state === 'pending' || job?.state === 'running'
  useEffect(() => {
    if (!busy || !job) return
    const timer = window.setTimeout(async () => {
      try { const next = await api<Job>(`jobs/${job.id}/`); setJob(next); if (next.state === 'completed') changed() }
      catch (failure) { setError((failure as Error).message) }
    }, 950)
    return () => window.clearTimeout(timer)
  }, [job, changed, busy])
  const physicalLabels: Record<string, string> = { body_kg: 'Ciclista (kg)', equipment_kg: 'Bicicleta y equipo (kg)',
    cda: 'CdA (m²)', crr: 'Crr', drivetrain: 'Eficiencia de la transmisión', efficiency: 'Eficiencia bruta',
    inertia_kg: 'Masa inercial equivalente (kg)', headwind_mps: 'Viento frontal (m/s)', ambient_c: 'Ambiente (°C)',
    pressure_pa: 'Presión absoluta (Pa)', resting_w: 'Potencia metabólica de reposo (W)',
    coasting_w: 'Coste adicional en rueda libre (W)', incremental_efficiency: 'Eficiencia incremental' }
  return <Dialog title="Recalcular análisis" close={close}>
    <p className="muted">Cada cálculo crea una versión y conserva los resultados anteriores.</p>
    <form onSubmit={async event => {
      event.preventDefault(); setError('')
      const entries = new FormData(event.currentTarget)
      const physical: Dict = {}, geometry: Dict = {}
      for (const [key, value] of entries) {
        if (value === '') continue
        if (key.startsWith('g_')) geometry[key.slice(2)] = Number(value)
        else if (key in physicalLabels) physical[key] = Number(value)
        else physical[key] = value
      }
      try { setJob(await send<Job>(`activities/${activity.id}/reanalyze/`,
        { refresh_athlete: refresh, ...(bike ? { configuration_id: Number(bike) } : {}), physical, geometry })) }
      catch (failure) { setError((failure as Error).message) }
    }}>
      <FormField label="Configuración de bicicleta"><select value={bike} onChange={e => setBike(e.target.value)}>
        <option value="">Conservar parámetros de bicicleta guardados</option>
        {bikes.data?.map(option => <option key={option.id} value={option.id}>{option.bicycle_name} · {option.name}</option>)}
      </select></FormField>
      <label className="check"><input type="checkbox" checked={refresh} onChange={e => setRefresh(e.target.checked)}/>
        Aplicar historial del ciclista para la fecha de la actividad</label>
      <details><summary>Parámetros físicos y ambientales</summary><div className="form-grid">
        {Object.entries(physicalLabels).map(([key, label]) => <FormField key={key} label={label}><input
          name={key} type="number" step="any" placeholder={String(baseline?.snapshot.physical[key] ?? '')}/></FormField>)}
        <FormField label="Condiciones"><select name="context" defaultValue=""><option value="">Conservar</option>
          <option value="solo">En solitario</option><option value="group">En grupo</option><option value="drafting">Rebufo frecuente</option><option value="aero">Posición aerodinámica</option>
        </select></FormField><FormField label="Modelo metabólico"><select name="energy_model" defaultValue="">
          <option value="">Conservar</option><option value="gross">Eficiencia bruta</option><option value="incremental">Incremental experimental</option>
        </select></FormField></div></details>
      <details><summary>Geometría de la ruta</summary><div className="form-grid">
        {Object.entries({ step_m: 'Paso (m)', before_m: 'Ventana anterior (m)', after_m: 'Ventana posterior (m)',
          change_pp: 'Cambio de pendiente (pp)', flat_pct: 'Zona suave (%)', persistence_m: 'Persistencia (m)',
          min_segment_m: 'Longitud mínima (m)', hysteresis_pp: 'Histéresis (pp)', max_interpolation_m: 'Hueco máximo (m)' })
          .map(([key, label]) => <FormField key={key} label={label}><input name={`g_${key}`} type="number"
            step="any" placeholder={String(baseline?.snapshot.geometry[key] ?? '')}/></FormField>)}</div></details>
      <ErrorBox message={error || job?.error}/>
      <div className="form-actions">
        {job?.state === 'completed' && <span className="tag">Versión guardada</span>}
        <button className="button primary" disabled={busy}>{busy ? `Procesando ${job?.progress}%` : 'Ejecutar análisis'}</button>
      </div>
    </form>
  </Dialog>
}
