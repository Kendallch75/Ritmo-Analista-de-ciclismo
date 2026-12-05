import { useEffect, useRef } from 'react'
import { Map as MapIcon } from 'lucide-react'
import L, { type LatLngTuple } from 'leaflet'
import { type Segment } from './api'
import { Empty } from './ui'
import 'leaflet/dist/leaflet.css'

export type MapPoint = { lat: number; lon: number; t: number; broken: boolean }
export function RouteMap({ points, segments, selected, cursor, tile, choose }: {
  points: MapPoint[]; segments: Segment[]; selected?: Segment; cursor: number | null;
  tile: boolean; choose: (segment: Segment) => void
}) {
  const container = useRef<HTMLDivElement>(null)
  const marker = useRef<L.CircleMarker | null>(null)
  const selectedLayer = useRef<L.LayerGroup | null>(null)
  const chooseRef = useRef(choose)
  chooseRef.current = choose
  useEffect(() => {
    if (!container.current || !points.length) return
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
      const layer = L.polyline(coordinates, { color: '#227b68', weight: 5 }).addTo(instance)
      layer.on('click', (event: L.LeafletMouseEvent) => {
        const near = batch.reduce((closest, point) => event.latlng.distanceTo([point.lat, point.lon]) <
          event.latlng.distanceTo([closest.lat, closest.lon]) ? point : closest)
        const match = segments.find(item => near.t >= item.start_t && near.t <= item.end_t)
        if (match) chooseRef.current(match)
      })
    }
    instance.fitBounds(L.latLngBounds(points.map(point => [point.lat, point.lon] as LatLngTuple)), {
      padding: [26, 26], maxZoom: 16,
    })
    selectedLayer.current = L.layerGroup().addTo(instance)
    marker.current = L.circleMarker([points[0].lat, points[0].lon], { radius: 6, opacity: 0, fillOpacity: 0 }).addTo(instance)
    return () => { instance.remove(); marker.current = null; selectedLayer.current = null }
  }, [points, segments, tile])
  useEffect(() => {
    const layer = selectedLayer.current
    if (!layer) return
    layer.clearLayers()
    if (!selected) return
    let part: LatLngTuple[] = []
    for (const point of points) {
      if (point.t >= selected.start_t && point.t <= selected.end_t) {
        if (point.broken && part.length) {
          L.polyline(part, { color: '#ec684a', weight: 7, interactive: false }).addTo(layer)
          part = []
        }
        part.push([point.lat, point.lon])
      }
    }
    if (part.length) L.polyline(part, { color: '#ec684a', weight: 7, interactive: false }).addTo(layer)
  }, [selected, points, segments, tile])
  useEffect(() => {
    if (!marker.current || !points.length) return
    if (cursor === null) { marker.current.setStyle({ opacity: 0, fillOpacity: 0 }); return }
    const closest = points.reduce((a, b) => Math.abs(a.t - cursor) < Math.abs(b.t - cursor) ? a : b)
    marker.current.setLatLng([closest.lat, closest.lon]).setStyle({ color: '#fff', fillColor: '#db684d', opacity: 1, fillOpacity: 1 })
  }, [cursor, points, segments, tile])
  return points.length ? <div className="route-map" ref={container} aria-label="Mapa interactivo del recorrido"/> :
    <Empty icon={<MapIcon size={24}/>}>Esta actividad no tiene coordenadas utilizables.</Empty>
}
