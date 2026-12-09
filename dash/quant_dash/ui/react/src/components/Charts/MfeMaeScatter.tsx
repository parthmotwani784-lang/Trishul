// MFE/MAE Scatter Chart - BuildAlpha-style maximum favorable/adverse excursion

import { useMemo } from 'react'
import {
  ScatterChart, Scatter, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  ReferenceLine, Cell
} from 'recharts'

interface MfeMaeScatterProps {
  mfeMaeScatter: Array<{ mfe: number; mae: number; pnl: number }>
}

export function MfeMaeScatter({ mfeMaeScatter }: MfeMaeScatterProps) {
  const data = useMemo(() => {
    return mfeMaeScatter.map((d, i) => ({
      ...d,
      id: i,
      color: d.pnl >= 0 ? 'var(--success)' : 'var(--danger)',
      shape: d.pnl >= 0 ? 'circle' : 'cross',
    }))
  }, [mfeMaeScatter])

  const maxMfe = Math.max(...data.map(d => d.mfe), 1)
  const maxMae = Math.max(...data.map(d => Math.abs(d.mae)), 1)
  const maxAxis = Math.max(maxMfe, maxMae) * 1.1

  return (
    <div className="chart-card">
      <div className="chart-header">
        <h3 className="chart-title">MFE / MAE Analysis</h3>
        <p className="chart-subtitle">Maximum Favorable vs Adverse Excursion per trade</p>
      </div>
      <div className="chart-wrapper">
        <ResponsiveContainer width="100%" height={300}>
          <ScatterChart margin={{ top: 20, right: 30, left: 50, bottom: 50 }}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.1} />
            <XAxis
              type="number"
              domain={[0, maxAxis]}
              name="MFE ($)"
              tickFormatter={v => `$${v.toFixed(0)}`}
            />
            <YAxis
              type="number"
              domain={[0, maxAxis]}
              name="MAE ($)"
              tickFormatter={v => `$${v.toFixed(0)}`}
              reversed
            />
            <Tooltip
              formatter={(value: number, name: string) => {
                if (name === 'mfe') return [`$${value.toFixed(2)}`, 'MFE']
                if (name === 'mae') return [`$${value.toFixed(2)}`, 'MAE']
                return [`$${value.toFixed(2)}`, name]
              }}
              labelFormatter={(label: string) => `Trade #${label}`}
            />
            <ReferenceLine x={0} stroke="var(--border)" strokeWidth={1} />
            <ReferenceLine y={0} stroke="var(--border)" strokeWidth={1} />
            <ReferenceLine x={0} y={0} stroke="var(--muted)" strokeWidth={1} strokeDasharray="5 5" />
            <Scatter
              data={data}
              name="Trades"
              shape="circle"
            >
              {data.map((d, i) => (
                <Cell key={i} fill={d.color} />
              ))}
            </Scatter>
          </ScatterChart>
        </ResponsiveContainer>
      </div>
      <div className="scatter-legend">
        <span className="legend-item"><span className="legend-dot win" /> Winners</span>
        <span className="legend-item"><span className="legend-dot loss" /> Losers</span>
        <span className="legend-note">Ideal: High MFE, Low MAE (top-left)</span>
      </div>
    </div>
  )
}