// Win/Loss Histogram Chart - BuildAlpha-style trade distribution visualization

import { useMemo } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  Legend, Cell
} from 'recharts'

interface WinLossHistogramProps {
  winLossHistogram: {
    wins: { bins: number[]; bin_edges: number[]; count: number; mean: number; std: number; max: number }
    losses: { bins: number[]; bin_edges: number[]; count: number; mean: number; std: number; min: number }
    total_trades: number
    win_rate: number
    profit_factor: number
  }
}

export function WinLossHistogram({ winLossHistogram }: WinLossHistogramProps) {
  const { wins, losses, total_trades, win_rate, profit_factor } = winLossHistogram

  const winData = useMemo(() => {
    if (!wins.bins.length || !wins.bin_edges.length) return []
    return wins.bins.map((count, i) => ({
      range: `$${wins.bin_edges[i].toFixed(0)}–$${wins.bin_edges[i + 1]?.toFixed(0) || '+'}`,
      value: count,
      type: 'Wins',
    }))
  }, [wins])

  const lossData = useMemo(() => {
    if (!losses.bins.length || !losses.bin_edges.length) return []
    return losses.bins.map((count, i) => {
      const nextEdge = losses.bin_edges[i + 1]
      const endStr = nextEdge !== undefined ? `$${Math.abs(nextEdge).toFixed(0)}` : '+'
      return {
        range: `-$${Math.abs(losses.bin_edges[i]).toFixed(0)}–${endStr}`,
        value: count,
        type: 'Losses',
      }
    })
  }, [losses])

  const allData = [...winData, ...lossData].sort((a, b) => a.range.localeCompare(b.range))

  const maxValue = Math.max(
    ...winData.map(d => d.value),
    ...lossData.map(d => d.value),
    1
  )

  return (
    <div className="chart-card">
      <div className="chart-header">
        <h3 className="chart-title">Win/Loss Distribution</h3>
        <div className="chart-stats">
          <span className="stat"><strong>{total_trades}</strong> trades</span>
          <span className="stat win-rate">{win_rate.toFixed(1)}% WR</span>
          <span className="stat pf">PF: {profit_factor.toFixed(2)}</span>
        </div>
      </div>
      <div className="chart-wrapper">
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={allData} layout="vertical" margin={{ top: 20, right: 30, left: 20, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.1} />
            <XAxis type="number" domain={[0, maxValue * 1.2]} tickFormatter={v => v.toFixed(0)} />
            <YAxis type="category" dataKey="range" width={100} tick={{ fontSize: 11 }} />
            <Tooltip
              formatter={(value: number, name: string) => [value, name === 'Wins' ? 'Winning Trades' : 'Losing Trades']}
              labelFormatter={(label: string) => label}
            />
            <Legend />
            <Bar dataKey="Wins" fill="var(--success)" name="Wins" radius={[0, 4, 4, 0]}>
              {winData.map((_, i) => <Cell key={`win-${i}`} fill="var(--success)" />)}
            </Bar>
            <Bar dataKey="Losses" fill="var(--danger)" name="Losses" radius={[4, 0, 0, 4]}>
              {lossData.map((_, i) => <Cell key={`loss-${i}`} fill="var(--danger)" />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}