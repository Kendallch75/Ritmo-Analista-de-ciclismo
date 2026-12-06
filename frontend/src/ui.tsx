import { useEffect, useId, useState, type ReactNode } from 'react'
import { AlertCircle, Bike, ChevronLeft, ChevronRight, CircleHelp, Upload, X } from 'lucide-react'
import { api, send, type Configuration, type Job, type Page } from './api'

export function useData<T>(path: string | null, revision = 0) {
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true })
  useEffect(() => {
    if (!path) {
      setState({ loading: false })
      return
    }
    let canceled = false
    setState(previous => ({ data: previous.data, loading: true }))
    api<T>(path).then(data => { if (!canceled) setState({ data, loading: false }) })
      .catch(error => { if (!canceled) setState({ error: error.message, loading: false }) })
    return () => { canceled = true }
  }, [path, revision])
  return state
}
export function useAll<T>(path: string, revision = 0) {
  const [state, setState] = useState<{ data?: T[]; error?: string; loading: boolean }>({ loading: true })
  useEffect(() => {
    let canceled = false
    async function fetchAll() {
      const results: T[] = []
      let next: string | null = path
      while (next && !canceled) {
        const response: Page<T> = await api<Page<T>>(next)
        results.push(...response.results)
        next = response.next ? new URL(response.next).pathname.slice(5) + new URL(response.next).search : null
      }
      if (!canceled) setState({ data: results, loading: false })
    }
    setState({ loading: true })
    fetchAll().catch(error => { if (!canceled) setState({ error: error.message, loading: false }) })
    return () => { canceled = true }
  }, [path, revision])
  return state
}

export function Empty({ children, icon }: { children: ReactNode; icon?: ReactNode }) {
  return <div className="empty"><div className="empty-icon">{icon ?? <Bike size={22} />}</div>{children}</div>
}
export function ErrorBox({ message }: { message?: string }) {
  return message ? <div className="error" role="alert"><AlertCircle size={18} /> {message}</div> : null
}
export function Loading() { return <div className="loading" aria-live="polite">Cargando datos…</div> }
export function Card({ title, description, children, action, className = '', explanation }: {
  title?: string; description?: string; children: ReactNode; action?: ReactNode; className?: string
  explanation?: ReactNode
}) {
  const explanationId = useId()
  const [hovering, setHovering] = useState(false)
  const [override, setOverride] = useState<boolean | null>(null)
  const expanded = override ?? hovering
  return <section className={`card ${className}`}
    onPointerEnter={explanation ? event => { if (event.pointerType === 'mouse') setHovering(true) } : undefined}
    onPointerLeave={explanation ? event => {
      if (event.pointerType === 'mouse') { setHovering(false); setOverride(value => value === false ? null : value) }
    } : undefined}>
    {(title || action || explanation) && <header className="card-head"><div><h2>{title}</h2>
      {description && <p>{description}</p>}</div>{explanation ? <div className="card-head-actions">
        {action}<button className="card-explanation-toggle" type="button" aria-label={title ? `Explicación de ${title}` : 'Explicación de la tarjeta'}
          aria-expanded={expanded} aria-controls={explanationId} onClick={() => setOverride(!expanded)}>
          <CircleHelp size={16} aria-hidden="true"/>
        </button>
      </div> : action}</header>}
    {children}
    {explanation && <div className="card-explanation" id={explanationId} hidden={!expanded}>{explanation}</div>}
  </section>
}
export function FormField({ label, children }: { label: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}</label>
}
export function Dialog({ title, children, close }: { title: string; children: ReactNode; close: () => void }) {
  useEffect(() => {
    const listener = (event: KeyboardEvent) => { if (event.key === 'Escape') close() }
    window.addEventListener('keydown', listener)
    return () => window.removeEventListener('keydown', listener)
  }, [close])
  return <div className="dialog-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) close() }}>
    <div role="dialog" aria-modal="true" aria-label={title} className="dialog card">
      <header className="card-head"><h2>{title}</h2><button className="icon-btn" aria-label="Cerrar" onClick={close}><X size={21} /></button></header>
      {children}
    </div>
  </div>
}
export function Pager<T>({ page, data, choose }: { page: number; data?: Page<T>; choose: (page: number) => void }) {
  if (!data || (!data.next && !data.previous)) return null
  return <div className="pager"><button disabled={!data.previous} onClick={() => choose(page - 1)} aria-label="Anterior"><ChevronLeft size={18} /></button><span>Página {page}</span>
    <button disabled={!data.next} onClick={() => choose(page + 1)} aria-label="Siguiente"><ChevronRight size={18} /></button></div>
}

export function ImportDialog({ close, changed }: { close: () => void; changed: () => void }) {
  const bikes = useData<Page<Configuration>>('bicycle-configurations/')
  const [files, setFiles] = useState<File[]>([])
  const [bike, setBike] = useState('1')
  const [status, setStatus] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function upload() {
    if (!files.length) return
    setBusy(true)
    setError('')
    setStatus({})
    try {
      for (let i = 0; i < files.length; i += 20) {
        const form = new FormData()
        for (const file of files.slice(i, i + 20)) form.append('files', file)
        form.append('configuration_id', bike)
        const payload = await send<{ imports: { filename: string; error?: string; job_id?: number; duplicate: boolean }[] }>('activities/import/', form)
        changed()
        await Promise.all(payload.imports.map(async entry => {
          const update = (text: string) => setStatus(state => ({ ...state, [entry.filename]: text }))
          if (entry.error || entry.duplicate) {
            update(entry.error ?? 'Ya existe en la biblioteca')
            return
          }
          for (let attempt = 0; attempt < 1200; attempt += 1) {
            const job = await api<Job>(`jobs/${entry.job_id}/`)
            if (job.state === 'completed' || job.state === 'failed') {
              update(job.error || 'Análisis completado')
              changed()
              return
            }
            update(job.state === 'pending' ? 'En cola' : `Analizando · ${job.progress}%`)
            await new Promise(resolve => window.setTimeout(resolve, 900))
          }
          update('El análisis sigue en la cola. Consulta Actividades.')
        }))
      }
    } catch (unknown) { setError((unknown as Error).message) }
    finally { setBusy(false) }
  }
  return <Dialog title="Importar actividades" close={close}>
    <p className="muted">Selecciona uno o varios archivos FIT de tu ciclocomputador.</p>
    <label className="drop-zone" onDragOver={event => event.preventDefault()} onDrop={event => {
      event.preventDefault()
      if (!busy) setFiles(Array.from(event.dataTransfer.files))
    }}>
      <Upload size={26} /><strong>Selecciona o arrastra tus archivos</strong><span>.FIT · hasta 64 MiB por archivo</span>
      <input type="file" multiple accept=".fit" disabled={busy} onChange={event => setFiles(Array.from(event.target.files ?? []))} />
    </label>
    {files.length > 0 && <ul className="import-list">{files.map((file, index) =>
      <li key={file.name + index}><span>{file.name}</span><strong>{status[file.name] ?? 'Listo para importar'}</strong></li>)}</ul>}
    <FormField label="Configuración de bicicleta"><select value={bike} onChange={e => setBike(e.target.value)} disabled={busy}>
      {bikes.data?.results.map(config => <option key={config.id} value={config.id}>{config.bicycle_name} · {config.name}</option>) ??
        <option value="1">Bicicleta de ruta</option>}
    </select></FormField>
    <ErrorBox message={error} />
    <footer className="form-actions"><button className="button secondary" onClick={close}>Cerrar</button>
      <button className="button primary" disabled={busy || !files.length} onClick={upload}><Upload size={17} />{busy ? 'Procesando…' : 'Importar FIT'}</button></footer>
  </Dialog>
}
export function Help({ text }: { text: string }) {
  return <span className="help" title={text} aria-label={text}><CircleHelp size={16} /></span>
}
