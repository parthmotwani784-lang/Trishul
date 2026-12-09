// Daily P&L Distribution Chart - BuildAlpha-style daily returns histogram

import { useMemo } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  ReferenceLine, Cell
} from 'recharts'

interface DailyPnLDistributionProps {
  dailyPnlDistribution: {
    values: number[]
    dates: string[]
    bins: number[]
    bin_edges: number[]
    mean: number
    std: number
    min: number
    max: number
    median: number
    positive_days: number
    negative_days: number
    flat_days: number
  }
}

export function DailyPnLDistribution({ dailyPnlDistribution }: DailyPnLDistributionProps) {
  const { bins, bin_edges, mean, std, positive_days, negative_days, flat_days, median } = dailyPnlDistribution

  const data = useMemo(() => {
    if (!bins.length || !bin_edges.length) return []
    return bins.map((count, i) => ({
      range: `$${bin_edges[i].toFixed(0)}–$${bin_edges[i + 1]?.toFixed(0) || '+'}`,
      value: count,
      center: (bin_edges[i] + (bin_edges[i + 1] || bin_edges[i])) / 2,
    }))
  }, [bins, bin_edges])

  return (
    <div className="chart-card">
      <div className="chart-header">
        <h3 className="chart-title">Daily P&L Distribution</h3>
        <div className="chart-stats">
          <span className="stat"><strong>μ</strong> {mean.toFixed(0)}</span>
          <span className="stat"><strong>σ</strong> {std.toFixed(0)}</span>
          <span className="stat"><strong>Med</strong> {median.toFixed(0)}</span>
          <span className="stat win-rate">{positive_days}↑ / {negative_days}↓ / {flat_days}→</span>
        </div>
      </div>
      <div className="chart-wrapper">
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={data} margin={{ top: 20, right: 30, left: 50, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.1} />
            <XAxis
              type="number"
              domain={['auto', 'auto']}
              name="Daily P&L ($)"
              tickFormatter={v => `$${v.toFixed(0)}`}
            />
            <YAxis type="number" domain={[0, 'auto']} name="Frequency" />
            <Tooltip
              formatter={(value: number) => [value, 'Days']}
              labelFormatter={(label: string) => label}
            />
            <ReferenceLine x={0} stroke="var(--border)" strokeWidth={2} />
            <ReferenceLine x={mean} stroke="var(--success)" strokeWidth={1} strokeDasharray="5 5" label={{ value: `Mean: $${mean.toFixed(0)}`, position: 'top', fill: 'var(--success)' }} />
            <ReferenceLine x={median} stroke="var(--cyan)" strokeWidth={1} strokeDasharray="5 5" label={{ value: `Median: $${median.toFixed(0)}`, position: 'top', fill: 'var(--cyan)' }} />
            <Bar dataKey="value" fill="var(--cyan)" radius={[4, 4, 0, 0]} name="Days">
              {data.map((d, i) => (
                <Cell key={`daily-${i}`} fill={d.center >= 0 ? 'var(--success)' : 'var(--danger)'} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}