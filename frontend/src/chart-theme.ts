export const chartColors = [
  'var(--accent-green)',
  'var(--accent-blue)',
  'var(--text)',
  'color-mix(in srgb, var(--accent-blue) 50%, var(--text))',
  'color-mix(in srgb, var(--accent-green) 50%, var(--accent-blue))',
  'color-mix(in srgb, var(--accent-green) 50%, var(--text))',
  'var(--muted)',
]

export const chartAxis = { fontSize: 12, fill: 'var(--muted)' }
export const chartGrid = 'var(--line)'
export const chartCursor = { stroke: 'var(--hover)', strokeDasharray: '4 4' }
export const chartTooltip = {
  backgroundColor: 'var(--surface)',
  color: 'var(--text)',
  border: '1px solid var(--control-border)',
  borderRadius: 10,
  boxShadow: 'var(--shadow)',
}
