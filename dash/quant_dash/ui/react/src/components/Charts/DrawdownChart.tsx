// Drawdown Chart - Separate chart (not dual-axis), single axis
// Following dataviz skill: drawdown grows downward (reversed Y axis)

import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from 'recharts'
import { DailyStat } from '../../types'

interface DrawdownChartProps {
  data: DailyStat[]
  maxDdLimit?: number
  height?: number
}

export function DrawdownChart({ data, maxDdLimit = 10, height = 280 }: DrawdownChartProps) {
  if (!data || data.length === 0) {
    return (
      <div className="chart-container" style={{ height }}>
        <div className="flex items-center justify-center h-full text-[var(--ink-muted)]">
          No data to display
        </div>
      </div>
    )
  }

  // Calculate drawdown series
  let peak = data[0]?.ending_equity || 0
  const chartData = data.map(d => {
    if (d.ending_equity > peak) peak = d.ending_equity
    const dd = peak > 0 ? ((peak - d.ending_equity) / peak) * 100 : 0
    return {
      date: d.date,
      drawdown: dd,
      formattedDate: d.date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
    }
  })

  const maxDrawdown = Math.max(...chartData.map(d => d.drawdown), maxDdLimit)

  return (
    <div className="chart-container" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={chartData}
          margin={{ top: 10, right: 20, left: 60, bottom: 50 }}
        >
          <CartesianGrid
            stroke="var(--grid)"
            strokeWidth={0.5}
            horizontal={true}
            vertical={false}
          />

          <XAxis
            dataKey="formattedDate"
            tick={{ fill: 'var(--ink-muted)', fontSize: 10, fontFamily: 'system-ui' }}
            axisLine={{ stroke: 'var(--baseline)', strokeWidth: 1 }}
            tickLine={{ stroke: 'var(--grid)', strokeWidth: 0.5 }}
            dy={10}
          />

          <YAxis
            width={60}
            tick={{ fill: 'var(--ink-muted)', fontSize: 10, fontFamily: 'system-ui' }}
            axisLine={{ stroke: 'var(--baseline)', strokeWidth: 1 }}
            tickLine={{ stroke: 'var(--grid)', strokeWidth: 0.5 }}
            tickFormatter={(value) => `${value.toFixed(1)}%`}
            domain={[0, maxDrawdown * 1.15]}
            reversed={true}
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
            formatter={(value: number) => [`${value.toFixed(2)}%`, 'Drawdown']}
            labelFormatter={(label: string) => label}
          />

          {/* Max DD reference line (typical prop firm limit) */}
          <ReferenceLine
            y={maxDdLimit}
            stroke="var(--status-critical)"
            strokeWidth={1}
            strokeDasharray="4 4"
            label={{
              value: `Typical Max DD (${maxDdLimit}%)`,
              position: 'right',
              fill: 'var(--status-critical)',
              fontSize: 10,
              offset: 10,
            }}
          />

          {/* Drawdown area */}
          <Area
            type="monotone"
            dataKey="drawdown"
            stroke="var(--series-2)"
            strokeWidth={2}
            fill="var(--series-2)"
            fillOpacity={0.12}
            dot={false}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}