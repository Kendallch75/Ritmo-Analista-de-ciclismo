import { useEffect, useRef } from 'react'
import { Map as MapIcon } from 'lucide-react'
import L, { type LatLngTuple } from 'leaflet'
import { climbLabels, type Climb } from './api'
import { Empty } from './ui'
import 'leaflet/dist/leaflet.css'

export type MapPoint = { lat: number; lon: number; t: number; broken: boolean }
export function RouteMap({ points, climbs, selected, cursor, tile, choose }: {
  points: MapPoint[]; climbs: Climb[]; selected?: Climb; cursor: number | null;
  tile: boolean; choose: (climb: Climb) => void
}) {
  const container = useRef<HTMLDivElement>(null)
  const marker = useRef<L.CircleMarker | null>(null)
  const selectedLayer = useRef<L.LayerGroup | null>(null)
  const colors = useRef({ climb: '', selected: '', hover: '' })
  const chooseRef = useRef(choose)
  chooseRef.current = choose
  useEffect(() => {
    if (!container.current || !points.length) return
    const palette = getComputedStyle(container.current)
    const routeColor = palette.getPropertyValue('--muted').trim()
    const hoverColor = palette.getPropertyValue('--hover').trim()
    colors.current = { climb: palette.getPropertyValue('--accent-blue').trim(),
      selected: palette.getPropertyValue('--accent-green').trim(), hover: hoverColor }
    const instance = L.map(container.current, { preferCanvas: true, scrollWheelZoom: true })
    if (tile) L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '&copy; OpenStreetMap contributors',
    }).addTo(instance)
    else instance.attributionControl.setPrefix('Leaflet · recorrido local')
    const split: MapPoint[][] = []
    for (const point of points) {
      if (!split.length || point.broken) split.push([])
      split[split.length - 1].push(point)
    }
    for (const batch of split) {
      const coordinates: LatLngTuple[] = batch.map(point => [point.lat, point.lon])
      const layer = L.polyline(coordinates, { color: routeColor, weight: 3, opacity: .75 }).addTo(instance)
      layer.on('mouseover', () => layer.setStyle({ color: hoverColor }))
      layer.on('mouseout', () => layer.setStyle({ color: routeColor }))

    }
    instance.fitBounds(L.latLngBounds(points.map(point => [point.lat, point.lon] as LatLngTuple)), {
      padding: [26, 26], maxZoom: 16,
    })
    selectedLayer.current = L.layerGroup().addTo(instance)
    marker.current = L.circleMarker([points[0].lat, points[0].lon], {
      radius: 6, color: palette.getPropertyValue('--text').trim(), fillColor: hoverColor,
      opacity: 0, fillOpacity: 0, interactive: false,
    }).addTo(instance)
    return () => { instance.remove(); marker.current = null; selectedLayer.current = null }
  }, [points, tile])
  useEffect(() => {
    const layer = selectedLayer.current
    if (!layer) return
    layer.clearLayers()
    const palette = colors.current
    for (const climb of climbs) {
      const active = climb.id === selected?.id
      const stroke = active ? palette.selected : palette.climb
      let part: LatLngTuple[] = []
      function draw() {
        if (part.length < 2 || !layer) return
        const path = L.polyline(part, { color: stroke, weight: active ? 7 : 5 }).addTo(layer)
        path.bindTooltip(`Subida ${climb.number} · ${climbLabels[climb.category]}`)
        path.on('click', () => chooseRef.current(climb))
        path.on('mouseover', () => path.setStyle({ color: palette.hover }))
        path.on('mouseout', () => path.setStyle({ color: stroke }))
      }
      for (const point of points) {
        if (point.t < climb.start_t || point.t > climb.end_t) continue
        if (point.broken) { draw(); part = [] }
        part.push([point.lat, point.lon])
      }
      draw()
    }
  }, [selected, points, climbs, tile])
  useEffect(() => {
    if (!marker.current || !points.length) return
    if (cursor === null) { marker.current.setStyle({ opacity: 0, fillOpacity: 0 }); return }
    const closest = points.reduce((a, b) => Math.abs(a.t - cursor) < Math.abs(b.t - cursor) ? a : b)
    marker.current.setLatLng([closest.lat, closest.lon]).setStyle({ opacity: 1, fillOpacity: 1 })
  }, [cursor, points, tile])
  return points.length ? <div className="route-map" ref={container} aria-label="Mapa interactivo del recorrido"/> :
    <Empty icon={<MapIcon size={24}/>}>Esta actividad no tiene coordenadas utilizables.</Empty>
}
