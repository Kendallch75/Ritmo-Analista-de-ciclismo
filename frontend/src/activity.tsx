import { useEffect, useState } from 'react'
import { Activity as ActivityIcon, Bike, Mountain, Search, Upload } from 'lucide-react'
import { confidence, day, duration, fmt, kinds, scaled, sources, type Activity, type Page, type Segment } from './api'
import { Heading } from './dashboard'
import { Card, Empty, ErrorBox, Loading, Pager, useData } from './ui'
export { ActivityDetail } from './activity-detail'

export function ActivityList({ revision, routes, importing }: { revision: number; routes: boolean; importing: () => void }) {
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [poll, setPoll] = useState(0)
  const state = useData<Page<Activity>>(`activities/?page=${page}&q=${encodeURIComponent(search)}`, revision + poll)
  useEffect(() => {
    if (!state.data?.results.some(item => item.job?.state === 'running' || item.job?.state === 'pending')) return
    const timer = window.setTimeout(() => setPoll(value => value + 1), 1000)
    return () => window.clearTimeout(timer)
  }, [state.data, poll])
  return <>
    <Heading title={routes ? 'Análisis de rutas' : 'Actividades'} intro={routes ?
      'Consulta el mapa, el perfil de elevación y las pendientes de cada recorrido.' :
      'Explora y analiza tu biblioteca local de entrenamientos.'}/>
    <ErrorBox message={state.error}/>
    <Card title={routes ? 'Recorridos guardados' : 'Biblioteca de actividades'} action={
      <label className="search"><Search size={16}/><input placeholder="Buscar actividad" aria-label="Buscar actividad"
        value={search} onChange={e => { setSearch(e.target.value); setPage(1) }}/></label>}>
      {state.data?.results.length ? <div className="table-wrap"><table><thead><tr>
        <th>Actividad</th><th>Fecha</th><th>Distancia</th><th>Tiempo</th><th>Desnivel</th><th>Potencia</th><th>Estado</th>
      </tr></thead><tbody>{state.data.results.map(item => <tr key={item.id}>
        <td><a className="table-link" href={`#${routes ? 'rutas' : 'actividades'}/${item.id}`}><Bike size={17}/>{item.title}</a></td>
        <td>{day(item.started_at)}</td><td>{scaled(item.metrics?.distance_m, 1000, 1, 'km')}</td>
        <td>{duration(item.metrics?.moving_s)}</td><td>{fmt(item.metrics?.ascent_m, 0, 'm')}</td>
        <td>{fmt(item.metrics?.power_mean_w, 0, 'W')}</td><td><span className={`tag ${item.job?.state === 'failed' ? 'warn' : ''}`}>
          {item.job?.state === 'failed' ? 'Error de análisis' : item.job?.state === 'pending' ? 'En cola' :
            item.job?.state === 'running' ? `Procesando ${item.job.progress}%` :
            sources[String(item.metrics?.power_source)] ?? 'Sin potencia'}</span></td>
      </tr>)}</tbody></table></div> : state.loading ? <Loading/> : <Empty icon={<ActivityIcon size={24}/>}>
        <strong>{search ? 'Sin resultados para esta búsqueda' : 'Todavía no hay actividades'}</strong>
        {!search && <button className="button secondary" onClick={importing}><Upload size={17}/>Importar FIT</button>}
      </Empty>}
      <Pager page={page} data={state.data} choose={setPage}/>
    </Card>
  </>
}

export function Segments({ revision }: { revision: number }) {
  const [type, setType] = useState('')
  const [page, setPage] = useState(1)
  const state = useData<Page<Segment>>(`segments/?page=${page}&type=${type}`, revision)
  return <>
    <Heading title="Segmentos" intro="Subidas, bajadas y tramos llanos detectados en tus rutas."/>
    <ErrorBox message={state.error}/>
    <Card title="Segmentos detectados" action={<select aria-label="Tipo de segmento" value={type}
      onChange={e => { setType(e.target.value); setPage(1) }}><option value="">Todos los terrenos</option>
      {Object.entries(kinds).map(([key, label]) => <option value={key} key={key}>{label}</option>)}</select>}>
      {state.data?.results.length ? <SegmentTable rows={state.data.results}/> : state.loading ? <Loading/> :
        <Empty icon={<Mountain size={23}/>}>No hay segmentos disponibles.</Empty>}
      <Pager page={page} data={state.data} choose={setPage}/>
    </Card>
  </>
}

export function SegmentTable({ rows, selected, choose }: { rows: Segment[]; selected?: number; choose?: (row: Segment) => void }) {
  return <div className="table-wrap"><table><thead><tr><th>Segmento</th><th>Distancia</th><th>Pendiente</th>
    <th>Desnivel +</th><th>Tiempo</th><th>Potencia</th><th>VAM</th><th>Confianza</th></tr></thead>
    <tbody>{rows.map(row => <tr key={row.id} className={row.id === selected ? 'row-selected' : ''}>
      <td>{choose ? <button className={`terrain ${row.type}`} onClick={() => choose(row)}>{kinds[row.type]} {row.number}</button> :
        <a className="table-link" href={`#actividades/${row.activity_id}`}>{kinds[row.type]} {row.number} · {row.activity_title}</a>}</td>
      <td>{scaled(row.length_m, 1000, 2, 'km')}</td><td>{fmt(row.grade_pct, 1, '%')}</td>
      <td>{fmt(row.ascent_m, 0, 'm')}</td><td>{duration(row.duration_s)}</td>
      <td>{fmt(row.power_mean_w, 0, 'W')}</td><td>{fmt(row.vam_mh, 0, 'm/h')}</td>
      <td>{confidence(row.confidence)}</td>
    </tr>)}</tbody></table></div>
}
