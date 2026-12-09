// Daily P&L Bars - Separate chart, categorical green/red
// Following dataviz skill: status colors distinct from series, direct labels

import {
  BarChart,
  Bar,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from 'recharts'
import { DailyStat } from '../../types'

interface DailyPnLChartProps {
  data: DailyStat[]
  height?: number
}

export function DailyPnLChart({ data, height = 240 }: DailyPnLChartProps) {
  if (!data || data.length === 0) {
    return (
      <div className="chart-container" style={{ height }}>
        <div className="flex items-center justify-center h-full text-[var(--ink-muted)]">
          No data to display
        </div>
      </div>
    )
  }

  const chartData = data.map(d => ({
    date: d.date,
    pnl: d.daily_pnl,
    formattedDate: d.date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
    color: d.daily_pnl >= 0 ? 'var(--status-good)' : 'var(--status-critical)',
  }))

  const maxPnl = Math.max(...chartData.map(d => Math.abs(d.pnl)), 100)

  return (
    <div className="chart-container" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={chartData}
          margin={{ top: 10, right: 20, left: 60, bottom: 50 }}
          layout="vertical"
        >
          <CartesianGrid
            stroke="var(--grid)"
            strokeWidth={0.5}
            horizontal={false}
            vertical={true}
          />

          <XAxis
            type="number"
            domain={[-maxPnl * 1.1, maxPnl * 1.1]}
            tick={{ fill: 'var(--ink-muted)', fontSize: 10, fontFamily: 'system-ui' }}
            axisLine={{ stroke: 'var(--baseline)', strokeWidth: 1 }}
            tickLine={{ stroke: 'var(--grid)', strokeWidth: 0.5 }}
            tickFormatter={(value) => `$${(value / 1000).toFixed(0)}k`}
            width={60}
          />

          <YAxis
            dataKey="formattedDate"
            type="category"
            tick={{ fill: 'var(--ink-muted)', fontSize: 10, fontFamily: 'system-ui' }}
            axisLine={false}
            tickLine={false}
            width={80}
            dy={-5}
          />

          <Tooltip
            contentStyle={{
              backgroundColor: 'var(--surface-2)',
              border: '1px solid var(--grid)',
              borderRadius: '6px',
              boxShadow: '0 8px 24px rgba(0,0,0,0.4)',
            }}
            labelStyle={{
              color: 'var(--ink-secondary)',
              fontSize: '0.75rem',
              textTransform: 'uppercase',
              letterSpacing: '0.05em',
              fontWeight: 500,
            }}
            itemStyle={{
              color: 'var(--ink-primary)',
              fontFamily: 'JetBrains Mono, monospace',
              fontSize: '0.875rem',
              fontWeight: 500,
            }}
            formatter={(value: number) => [`$${value.toLocaleString(undefined, { minimumFractionDigits: 2 })}`, 'P&L']}
            labelFormatter={(label: string) => label}
          />

          <ReferenceLine x={0} stroke="var(--baseline)" strokeWidth={1} />

          <Bar
            dataKey="pnl"
            fill="#888"
            radius={[0, 4, 4, 0]}
            maxBarSize={24}
          >
            {chartData.map((entry, index) => (
              <Cell key={index} fill={entry.color} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}