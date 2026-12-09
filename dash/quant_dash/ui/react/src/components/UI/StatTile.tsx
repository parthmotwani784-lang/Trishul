// Stat Tile / Metric Card - Trading terminal style
// Following dataviz skill: mono font for values, uppercase labels, recessive styling

interface StatTileProps {
  label: string
  value: string | number
  prefix?: string
  suffix?: string
  trend?: 'up' | 'down' | 'neutral'
  trendValue?: string
  className?: string
}

export function StatTile({
  label,
  value,
  prefix = '',
  suffix = '',
  trend,
  trendValue,
  className = '',
}: StatTileProps) {
  return (
    <div className={`stat-tile ${className}`}>
      <div className="stat-tile-label">{label}</div>
      <div className="stat-tile-value flex items-baseline gap-1">
        <span>{prefix}</span>
        <span>{value}</span>
        <span>{suffix}</span>
      </div>
      {trend && trendValue && (
        <div
          className={`flex items-center gap-1 mt-1 text-xs font-mono ${
            trend === 'up' ? 'text-[var(--status-good)]' :
            trend === 'down' ? 'text-[var(--status-critical)]' :
            'text-[var(--ink-muted)]'
          }`}
        >
          {trend === 'up' && '▲'}
          {trend === 'down' && '▼'}
          {trend === 'neutral' && '●'}
          <span>{trendValue}</span>
        </div>
      )}
    </div>
  )
}

// Grid of stat tiles
interface StatGridProps {
  tiles: StatTileProps[]
  columns?: 2 | 3 | 4 | 6
}

export function StatGrid({ tiles, columns = 4 }: StatGridProps) {
  const gridCols = {
    2: 'grid-cols-2',
    3: 'grid-cols-3',
    4: 'grid-cols-4',
    6: 'grid-cols-6',
  }[columns]

  return (
    <div className={`grid gap-4 ${gridCols} md:grid-cols-2 lg:grid-cols-${columns}`}>
      {tiles.map((tile, i) => (
        <StatTile key={i} {...tile} />
      ))}
    </div>
  )
}