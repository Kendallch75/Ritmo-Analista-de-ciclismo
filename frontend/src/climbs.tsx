import { useState } from 'react'
import { Mountain } from 'lucide-react'
import { climbLabels, duration, fmt, scaled, type Climb, type Page } from './api'
import { Heading } from './dashboard'
import { Card, Empty, ErrorBox, Loading, Pager, useData } from './ui'

const categories = ['HC', '1', '2', '3', '4', 'minor'] as const

export function Climbs({ revision }: { revision: number }) {
  const [category, setCategory] = useState('')
  const [page, setPage] = useState(1)
  const state = useData<Page<Climb>>(`climbs/?page=${page}&category=${category}`, revision)
  return <>
    <Heading title="Subidas" intro="Consulta los ascensos de tus actividades por distancia, pendiente y categoría."/>
    <ErrorBox message={state.error}/>
    <Card title="Subidas detectadas" action={<select aria-label="Categoría de subida" value={category}
      onChange={event => { setCategory(event.target.value); setPage(1) }}>
      <option value="">Todas las categorías</option>
      {categories.map(key => <option value={key} key={key}>{climbLabels[key]}</option>)}
    </select>}>
      {state.data?.results.length ? <ClimbTable rows={state.data.results}/> : state.loading ? <Loading/> :
        <Empty icon={<Mountain size={23}/>}>No hay subidas que coincidan con esta selección.</Empty>}
      <Pager page={page} data={state.data} choose={setPage}/>
    </Card>
  </>
}

export function ClimbTable({ rows, selected, choose }: { rows: Climb[]; selected?: number; choose?: (row: Climb) => void }) {
  return <div className="table-wrap"><table><thead><tr><th>Subida</th><th>Categoría</th><th>Inicio (km)</th><th>Longitud</th>
    <th>Pendiente media</th><th>Desnivel +</th><th>Tiempo</th></tr></thead>
    <tbody>{rows.map(row => <tr key={row.id} className={row.id === selected ? 'row-selected' : ''}>
      <td>{choose ? <button className="text-link" aria-pressed={row.id === selected} onClick={() => choose(row)}>Subida {row.number}</button> :
        <a className="table-link" href={`#actividades/${row.activity_id}/${row.id}`}>{row.activity_title} · Subida {row.number}</a>}</td>
      <td><span className={`tag climb-category cat-${row.category}`}>{climbLabels[row.category]}</span></td>
      <td>{scaled(row.start_m, 1000, 0)}</td><td>{scaled(row.length_m, 1000, 0, 'km')}</td>
      <td>{fmt(row.grade_pct, 0, '%')}</td><td>{fmt(row.ascent_m, 0, 'm')}</td><td>{duration(row.duration_s)}</td>
    </tr>)}</tbody></table></div>
}
