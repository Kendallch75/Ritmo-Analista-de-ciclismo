import { useCallback, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Activity, Bike, CalendarDays, ChevronRight, CircleGauge, FlaskConical, GitCompareArrows,
  LayoutDashboard, Map, Menu, Mountain, Settings, SlidersHorizontal, Target, Upload, X } from 'lucide-react'
import { ImportDialog } from './ui'
import { ActivityDetail, ActivityList } from './activity'
import { Climbs } from './climbs'
import { Dashboard, Performance } from './dashboard'
import { Calendar, Comparisons, Simulator, Training } from './training'
import { Bicycles, Profile } from './settings'
import './style.css'

const primary = [
  ['inicio', 'Inicio', LayoutDashboard], ['actividades', 'Actividades', Activity],
  ['rutas', 'Análisis de rutas', Map], ['subidas', 'Subidas', Mountain],
  ['rendimiento', 'Rendimiento', CircleGauge], ['estado', 'Estado de forma', Target],
  ['entrenamiento', 'Entrenamiento', SlidersHorizontal], ['calendario', 'Calendario', CalendarDays],
  ['simulador', 'Simulador', FlaskConical], ['comparaciones', 'Comparaciones', GitCompareArrows],
] as const
const configuration = [['bicicletas', 'Bicicletas', Bike], ['configuracion', 'Configuración', Settings]] as const

function App() {
  const [route, setRoute] = useState(location.hash.slice(1) || 'inicio')
  const [revision, setRevision] = useState(0)
  const [importing, setImporting] = useState(false)
  const [menu, setMenu] = useState(false)
  useEffect(() => {
    const update = () => { setRoute(location.hash.slice(1) || 'inicio'); setMenu(false); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  const [prefix, record, climbId] = route.split('/')
  const section = prefix === 'segmentos' ? 'subidas' : prefix
  const selected = [...primary, ...configuration].find(item => item[0] === section)
  const changed = useCallback(() => setRevision(value => value + 1), [])
  const navLink = ([key, label, Icon]: typeof primary[number] | typeof configuration[number]) =>
    <a key={key} href={`#${key}`} aria-current={section === key ? 'page' : undefined}
      className={section === key ? 'selected' : ''}><Icon size={19} strokeWidth={1.8} /><span>{label}</span>
      {section === key && <ChevronRight className="nav-chevron" size={14} />}</a>
  let content
  switch (section) {
    case 'actividades': case 'rutas':
      content = record ? <ActivityDetail key={record + '/' + (climbId ?? '')} id={Number(record)} initialClimb={climbId ? Number(climbId) : undefined} revision={revision} changed={changed} /> :
        <ActivityList key={section} routes={section === 'rutas'} revision={revision} importing={() => setImporting(true)} />; break
    case 'subidas': content = <Climbs revision={revision} />; break
    case 'rendimiento': content = <Performance revision={revision} />; break
    case 'estado': content = <Dashboard revision={revision} fitness importing={() => setImporting(true)} />; break
    case 'entrenamiento': content = <Training revision={revision} changed={changed} />; break
    case 'calendario': content = <Calendar revision={revision} changed={changed} />; break
    case 'simulador': content = <Simulator />; break
    case 'comparaciones': content = <Comparisons revision={revision} />; break
    case 'bicicletas': content = <Bicycles revision={revision} changed={changed} />; break
    case 'configuracion': content = <Profile revision={revision} changed={changed} showZones={record === 'zonas'} />; break
    default: content = <Dashboard revision={revision} importing={() => setImporting(true)} />
  }
  return <div className="app">
    {menu && <button className="mobile-overlay" aria-label="Cerrar menú" onClick={() => setMenu(false)} />}
    <aside className={`sidebar ${menu ? 'open' : ''}`}>
      <a className="brand" href="#inicio"><span className="brand-mark"><Activity size={23} /></span>
        <span>ritmo<span className="brand-dot">.</span><small>LABORATORIO DE CICLISMO</small></span></a>
      <button className="mobile-close" aria-label="Cerrar menú" onClick={() => setMenu(false)}><X size={19}/></button>
      <nav aria-label="Navegación principal">
        <div className="nav-links">{primary.map(navLink)}</div>
        <div className="nav-rule" />
        <div className="nav-links">{configuration.map(navLink)}</div>
      </nav>
      <footer className="side-footer"><span className="local-dot" /> Espacio de trabajo local</footer>
    </aside>
    <div className="workspace">
      <header className="topbar">
        <div className="breadcrumb"><button className="icon-btn mobile-menu" onClick={() => setMenu(true)} aria-label="Abrir menú"><Menu size={22} /></button>
          <span>Panel de ciclismo</span><ChevronRight size={14}/><strong>{selected?.[1] ?? 'Inicio'}</strong></div>
        <button className="button primary" onClick={() => setImporting(true)}><Upload size={17}/> <span>Importar FIT</span></button>
      </header>
      <main className="content">{content}</main>
    </div>
    {importing && <ImportDialog close={() => setImporting(false)} changed={changed} />}
  </div>
}
createRoot(document.getElementById('root')!).render(<App />)
