// Equity Curve Chart - Single axis, thin marks, direct labels
// Following dataviz skill: no dual-axis, CVD-safe colors, thin lines

import {
  LineChart,
  Line,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  ReferenceLine,
} from 'recharts'
import { DailyStat } from '../../types'

interface EquityChartProps {
  data: DailyStat[]
  startingBalance: number
  height?: number
}

export function EquityChart({ data, startingBalance, height = 400 }: EquityChartProps) {
  if (!data || data.length === 0) {
    return (
      <div className="chart-container" style={{ height }}>
        <div className="flex items-center justify-center h-full text-[var(--ink-muted)]">
          No data to display
        </div>
      </div>
    )
  }

  // Prepare chart data with peak line
  const chartData = data.reduce<{ date: Date; equity: number; peak: number; formattedDate: string }[]>((acc, d) => {
    const peak = acc.length === 0
      ? d.ending_equity
      : Math.max(d.ending_equity, acc[acc.length - 1].peak)
    acc.push({
      date: d.date,
      equity: d.ending_equity,
      peak,
      formattedDate: d.date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
    })
    return acc
  }, [])

  // Calculate Y domain with padding
  const minEquity = Math.min(...chartData.map(d => d.equity), startingBalance)
  const maxEquity = Math.max(...chartData.map(d => d.peak))
  const padding = (maxEquity - minEquity) * 0.1 || 1000

  return (
    <div className="chart-container" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart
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
            tickFormatter={(value) => `$${(value / 1000).toFixed(0)}k`}
            domain={[minEquity - padding, maxEquity + padding]}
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
            formatter={(value: number) => [`$${value.toLocaleString(undefined, { minimumFractionDigits: 2 })}`, 'Equity']}
            labelFormatter={(label: string) => label}
          />

          <Legend
            wrapperStyle={{
              paddingTop: 8,
            }}
            formatter={(value) => (
              <span style={{
                color: 'var(--ink-primary)',
                fontSize: '0.875rem',
                fontWeight: 500,
              }}>{value}</span>
            )}
          />

          {/* Starting balance baseline */}
          <ReferenceLine
            y={startingBalance}
            stroke="var(--baseline)"
            strokeWidth={1}
            strokeDasharray="4 4"
            label={{
              value: 'Start',
              position: 'left',
              fill: 'var(--ink-muted)',
              fontSize: 10,
              offset: -10,
            }}
          />

          {/* Peak line */}
          <Line
            type="monotone"
            dataKey="peak"
            stroke="var(--ink-muted)"
            strokeWidth={1}
            strokeDasharray="4 4"
            dot={false}
            isAnimationActive={false}
          />

          {/* Equity area fill */}
          <Area
            type="monotone"
            dataKey="equity"
            stroke="var(--series-1)"
            strokeWidth={2}
            fill="var(--series-1)"
            fillOpacity={0.08}
            dot={false}
            isAnimationActive={false}
          />

          {/* Equity line */}
          <Line
            type="monotone"
            dataKey="equity"
            stroke="var(--series-1)"
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
            name="Equity"
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}