// Equity Curve Percentiles Chart - BuildAlpha-style equity curve with confidence bands

import { useMemo } from 'react'
import {
  AreaChart, Area, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  ReferenceLine
} from 'recharts'

interface EquityPercentilesProps {
  equityCurvePercentiles: {
    p5: number
    p25: number
    p50: number
    p75: number
    p95: number
    min: number
    max: number
    equity_curve: number[]
  }
}

export function EquityPercentiles({ equityCurvePercentiles }: EquityPercentilesProps) {
  const { equity_curve, p5, p50, p95 } = equityCurvePercentiles

  const data = useMemo(() => {
    return equity_curve.map((equity, i) => ({
      day: i + 1,
      equity,
    }))
  }, [equity_curve])

  const finalEquity = equity_curve[equity_curve.length - 1] || 0
  const totalReturn = ((finalEquity - 100000) / 100000 * 100)

  return (
    <div className="chart-card">
      <div className="chart-header">
        <h3 className="chart-title">Equity Curve Percentiles</h3>
        <div className="chart-stats">
          <span className="stat"><strong>Final</strong> ${finalEquity.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
          <span className="stat return">{totalReturn >= 0 ? '+' : ''}{totalReturn}%</span>
          <span className="stat"><strong>P5</strong> ${p5.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
          <span className="stat"><strong>P50</strong> ${p50.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
          <span className="stat"><strong>P95</strong> ${p95.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
        </div>
      </div>
      <div className="chart-wrapper">
        <ResponsiveContainer width="100%" height={300}>
          <AreaChart data={data} margin={{ top: 20, right: 30, left: 50, bottom: 20 }}>
            <defs>
              <linearGradient id="equityGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="var(--cyan)" stopOpacity={0.3} />
                <stop offset="95%" stopColor="var(--cyan)" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" opacity={0.1} />
            <XAxis
              type="number"
              name="Trading Day"
              tickFormatter={v => v.toFixed(0)}
            />
            <YAxis
              type="number"
              name="Equity ($)"
              tickFormatter={v => `$${(v / 1000).toFixed(0)}k`}
              domain={['auto', 'auto']}
            />
            <Tooltip
              formatter={(value: number) => [`$${value.toLocaleString()}`, 'Equity']}
              labelFormatter={(label: string) => `Day ${label}`}
            />
            <ReferenceLine y={100000} stroke="var(--border)" strokeWidth={1} strokeDasharray="5 5" label={{ value: 'Starting $100k', position: 'left', fill: 'var(--muted)', fontSize: 11 }} />
            <ReferenceLine y={p5} stroke="var(--danger)" strokeWidth={1} strokeDasharray="3 3" label={{ value: `P5: $${p5.toLocaleString()}`, position: 'right', fill: 'var(--danger)', fontSize: 11 }} />
            <ReferenceLine y={p50} stroke="var(--cyan)" strokeWidth={1} strokeDasharray="3 3" label={{ value: `P50: $${p50.toLocaleString()}`, position: 'right', fill: 'var(--cyan)', fontSize: 11 }} />
            <ReferenceLine y={p95} stroke="var(--success)" strokeWidth={1} strokeDasharray="3 3" label={{ value: `P95: $${p95.toLocaleString()}`, position: 'right', fill: 'var(--success)', fontSize: 11 }} />
            <Area
              type="monotone"
              dataKey="equity"
              stroke="var(--cyan)"
              strokeWidth={2}
              fillOpacity={1}
              fill="url(#equityGradient)"
              dot={false}
            />
            <Line
              type="monotone"
              dataKey="equity"
              stroke="var(--cyan)"
              strokeWidth={2}
              dot={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <div className="percentile-legend">
        <span className="legend-item"><span className="legend-line p5" /> P5 (Worst Case)</span>
        <span className="legend-item"><span className="legend-line p50" /> P50 (Median)</span>
        <span className="legend-item"><span className="legend-line p95" /> P95 (Best Case)</span>
      </div>
    </div>
  )
}