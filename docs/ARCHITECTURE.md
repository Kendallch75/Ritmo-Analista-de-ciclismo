# Arquitectura y plan de implementación

1. Infraestructura local con Django REST, SQLite, React, Vite y scripts portables.
2. Importación FIT con verificación CRC, SHA-256, trabajos persistentes y diagnóstico.
3. Geometría espacial y vistas coordinadas de rutas y segmentos.
4. Física en tiempo real de muestreo, energía, análisis de sensibilidad y calibración.
5. Rendimiento con potencia medida y estimada, zonas, historial y carga.
6. Seguimiento diario, registro de recuperación, calendario y recomendaciones.
7. Comparación, simulación, respaldo y validación.

`backend/engine` recibe estructuras Python y matrices NumPy. No importa el ORM.
`backend/cycling` organiza persistencia, trabajos y API. El worker se ejecuta
como proceso local independiente. React consume la API desde el proxy de Vite.
Leaflet puede dibujar el recorrido localmente y las teselas se activan por separado.
Los procesos usan loopback. La versión web está preparada para alojarse detrás
de un servidor WSGI local al empaquetar una edición de escritorio.

## Extensiones previstas

La arquitectura reserva el análisis atmosférico con viento vectorial y humedad,
el TRIMP por zonas de Edwards, la búsqueda de recorridos equivalentes por
geometría y el empaquetado de escritorio para iteraciones futuras.
