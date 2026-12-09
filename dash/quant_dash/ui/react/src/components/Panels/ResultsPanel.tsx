// Results Panel - Display simulation results with charts, breaches, metrics

import React from 'react'
import { Download, ChevronDown, ChevronUp } from 'lucide-react'
import {
  SimulationResult,
  DailyStat,
  TradeDistributionResponse,
} from '../../types'
import { EquityChart } from '../Charts/EquityChart'
import { DrawdownChart } from '../Charts/DrawdownChart'
import { DailyPnLChart } from '../Charts/DailyPnLChart'
import { WinLossHistogram } from '../Charts/WinLossHistogram'
import { MfeMaeScatter } from '../Charts/MfeMaeScatter'
import { DailyPnLDistribution } from '../Charts/DailyPnLDistribution'
import { EquityPercentiles } from '../Charts/EquityPercentiles'
import { BreachList } from '../UI/BreachCard'
import { StatusBadge, PhaseProgress, CoinflipMetrics } from '../UI/StatusBadge'
import { StatTile, StatGrid } from '../UI/StatTile'
import { useSimulation } from '../../hooks/useSimulation'

interface ResultsPanelProps {
  result: SimulationResult | null
  onExport: () => void
}

export function ResultsPanel({ result, onExport }: ResultsPanelProps) {
  const { trades } = useSimulation()
  const [tradeDist, setTradeDist] = React.useState<TradeDistributionResponse | null>(null)

  if (!result) {
    return (
      <div className="flex items-center justify-center h-[60vh] text-[var(--ink-secondary)]">
        <div className="text-center">
          <div className="text-6xl mb-4">📊</div>
          <p className="text-lg">Run a simulation to see results</p>
          <p className="text-sm mt-1">Upload trades or run a synthetic test</p>
        </div>
      </div>
    )
  }

  // Compute coin-flip baseline from result data
  const coinFlip = result ? {
    pass_rate: (result.max_drawdown_pct / (result.max_drawdown_pct + (result.total_pnl_pct > 0 ? result.total_pnl_pct : 10))) * 100,
    ev_multiple: (result.max_drawdown_pct / (result.max_drawdown_pct + (result.total_pnl_pct > 0 ? result.total_pnl_pct : 10))) * 0.8 * result.max_drawdown_pct / 100 * 100
  } : null

  // Fetch trade distribution analysis from backend
  React.useEffect(() => {
    if (trades.length === 0) return
    let cancelled = false
    const fetchTradeDist = async () => {
      try {
        const res = await fetch('http://localhost:8000/api/prop-sim/trade-distribution', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ trades: trades.map(t => ({
            entry_time: t.entry_time.toISOString(),
            exit_time: t.exit_time.toISOString(),
            symbol: t.symbol,
            direction: t.direction,
            entry_price: t.entry_price,
            exit_price: t.exit_price,
            size: t.size,
            pnl: t.pnl,
            commission: t.commission,
            swap: t.swap,
          })) }),
        })
        if (!cancelled) {
          const data = await res.json()
          if (data.trade_stats) setTradeDist(data)
        }
      } catch (e) {
        console.error('Trade distribution fetch failed:', e)
      }
    }
    fetchTradeDist()
    return () => { cancelled = true }
  }, [trades, result])

  // Determine completed phases
  const completedPhases: ('PHASE_1' | 'PHASE_2')[] = []
  if (result.phase !== 'PHASE_1') completedPhases.push('PHASE_1')
  if (result.phase === 'FUNDED') completedPhases.push('PHASE_2')

  return (
    <div className="space-y-6">
      {/* Status Badge */}
      <StatusBadge passed={result.passed} />

      {/* Key Metrics */}
      <StatGrid tiles={[
        { label: 'Final Equity', value: result.final_equity.toLocaleString(undefined, { minimumFractionDigits: 2 }), prefix: '$' },
        { label: 'Total Return', value: result.total_pnl_pct.toFixed(2), suffix: '%', trend: result.total_pnl_pct >= 0 ? 'up' : 'down' },
        { label: 'Max DD', value: result.max_drawdown_pct.toFixed(2), suffix: '%', trend: 'down' },
        { label: 'Trading Days', value: result.trading_days },
        { label: 'Days to Target', value: result.days_to_target?.toString() || '—' },
        { label: 'Total Trades', value: result.total_trades },
      ]} columns={6} />

      {result.payout_estimate > 0 && (
        <StatTile
          label="Est. Payout"
          value={result.payout_estimate.toLocaleString(undefined, { minimumFractionDigits: 2 })}
          prefix="$"
          className="max-w-xs"
        />
      )}

      {result.consistency_pct !== null && (
        <StatTile
          label="Consistency (Best Day)"
          value={result.consistency_pct.toFixed(1)}
          suffix="% of total profit"
          trend={result.consistency_pct > 30 ? 'down' : 'up'}
          className="max-w-xs"
        />
      )}

      {/* Coin-Flip Baseline */}
      {coinFlip && (
        <CoinflipMetrics
          passRate={coinFlip.pass_rate}
          evMultiple={coinFlip.ev_multiple}
        />
      )}

      {/* Phase Progress */}
      {result && (
        <div className="card">
          <div className="card-header">
            <div className="section-header">
              <span className="section-header-icon">📋</span>
              <div className="section-header-title">Challenge Progress</div>
            </div>
          </div>
          <div className="card-body">
            <PhaseProgress
              currentPhase={result.phase}
              completedPhases={completedPhases}
            />
          </div>
        </div>
      )}

      {/* Breaches */}
      <div className="card">
        <div className="card-header">
          <div className="section-header">
            <span className="section-header-icon">⚠️</span>
            <div className="section-header-title">Rule Breaches</div>
          </div>
        </div>
        <div className="card-body">
          <BreachList breaches={result.breaches} />
        </div>
      </div>

      {/* Charts */}
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="card lg:col-span-2">
          <div className="card-header">
            <div className="section-header">
              <span className="section-header-icon">📈</span>
              <div className="section-header-title">Equity Curve</div>
            </div>
          </div>
          <div className="card-body">
            <EquityChart
              data={result.daily_stats}
              startingBalance={result.account_size}
              height={400}
            />
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div className="section-header">
              <span className="section-header-icon">📉</span>
              <div className="section-header-title">Drawdown %</div>
            </div>
          </div>
          <div className="card-body">
            <DrawdownChart
              data={result.daily_stats}
              maxDdLimit={result.max_drawdown_pct || 10}
              height={280}
            />
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div className="section-header">
              <span className="section-header-icon">📊</span>
              <div className="section-header-title">Daily P&L</div>
            </div>
          </div>
          <div className="card-body">
            <DailyPnLChart
              data={result.daily_stats}
              height={240}
            />
          </div>
        </div>
      </div>

      {/* BuildAlpha-Style Trade Distribution Charts */}
      {tradeDist && (
        <div className="grid lg:grid-cols-2 gap-6">
          <div className="card lg:col-span-2">
            <div className="card-header">
              <div className="section-header">
                <span className="section-header-icon">📊</span>
                <div className="section-header-title">Win/Loss Distribution</div>
              </div>
            </div>
            <div className="card-body">
              <WinLossHistogram winLossHistogram={tradeDist.win_loss_histogram} />
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <div className="section-header">
                <span className="section-header-icon">🎯</span>
                <div className="section-header-title">MFE / MAE Analysis</div>
              </div>
            </div>
            <div className="card-body">
              <MfeMaeScatter mfeMaeScatter={tradeDist.mfe_mae_scatter} />
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <div className="section-header">
                <span className="section-header-icon">📊</span>
                <div className="section-header-title">Daily P&L Distribution</div>
              </div>
            </div>
            <div className="card-body">
              <DailyPnLDistribution dailyPnlDistribution={tradeDist.daily_pnl_distribution} />
            </div>
          </div>
        </div>
      )}

      {/* Equity Curve Percentiles from Simulation */}
      {result.equity_curve_percentiles && (
        <div className="card">
          <div className="card-header">
            <div className="section-header">
              <span className="section-header-icon">📈</span>
              <div className="section-header-title">Equity Curve Percentiles</div>
            </div>
          </div>
          <div className="card-body">
            <EquityPercentiles equityCurvePercentiles={result.equity_curve_percentiles} />
          </div>
        </div>
      )}

      {/* Daily Breakdown Table */}
      {result.daily_stats.length > 0 && (
        <div className="card">
          <div className="card-header">
            <div className="section-header">
              <span className="section-header-icon">📋</span>
              <div className="section-header-title">Daily Breakdown</div>
            </div>
          </div>
          <div className="card-body">
            <DailyBreakdownTable data={result.daily_stats} />
          </div>
        </div>
      )}

      {/* Export */}
      <div className="flex justify-end">
        <button
          className="btn btn-secondary"
          onClick={onExport}
        >
          <Download className="w-4 h-4 mr-2" />
          Export Report (JSON)
        </button>
      </div>
    </div>
  )
}

function DailyBreakdownTable({ data }: { data: DailyStat[] }) {
  const [expanded, setExpanded] = React.useState<Set<number>>(new Set())

  const toggleRow = (index: number) => {
    setExpanded(prev => {
      const next = new Set(prev)
      if (next.has(index)) next.delete(index)
      else next.add(index)
      return next
    })
  }

  return (
    <div className="table-container">
      <table className="table">
        <thead>
          <tr>
            <th style={{ width: '40px' }}></th>
            <th>Date</th>
            <th>Start Equity</th>
            <th>End Equity</th>
            <th>P&L</th>
            <th>P&L %</th>
            <th>Max DD %</th>
            <th>Trades</th>
            <th>Breaches</th>
          </tr>
        </thead>
        <tbody>
          {data.map((day, index) => (
            <React.Fragment key={index}>
              <tr
                onClick={() => toggleRow(index)}
                className="cursor-pointer"
              >
                <td className="text-center">
                  {expanded.has(index) ? (
                    <ChevronUp className="w-4 h-4 mx-auto text-[var(--ink-muted)]" />
                  ) : (
                    <ChevronDown className="w-4 h-4 mx-auto text-[var(--ink-muted)]" />
                  )}
                </td>
                <td className="font-mono">{day.date.toLocaleDateString()}</td>
                <td className="font-mono">${day.starting_equity.toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
                <td className="font-mono">${day.ending_equity.toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
                <td className={`font-mono ${day.daily_pnl >= 0 ? 'text-[var(--status-good)]' : 'text-[var(--status-critical)]'}`}>
                  ${day.daily_pnl.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                </td>
                <td className={`font-mono ${day.daily_pnl_pct >= 0 ? 'text-[var(--status-good)]' : 'text-[var(--status-critical)]'}`}>
                  {day.daily_pnl_pct >= 0 ? '+' : ''}{day.daily_pnl_pct.toFixed(2)}%
                </td>
                <td className="font-mono">{day.max_drawdown_pct.toFixed(2)}%</td>
                <td className="font-mono">{day.trades_count}</td>
                <td>
                  {day.breaches.length > 0 ? (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-[rgba(208,59,59,0.12)] text-[var(--status-critical)]">
                      {day.breaches.length}
                    </span>
                  ) : (
                    <span className="text-[var(--ink-muted)]">—</span>
                  )}
                </td>
              </tr>
              {expanded.has(index) && (
                <tr>
                  <td colSpan={10} className="p-0">
                    <div className="bg-[var(--surface-0)] border-t border-[var(--grid)] p-4">
                      {day.breaches.length > 0 && (
                        <div className="mb-4">
                          <div className="text-[var(--ink-secondary)] text-xs uppercase tracking-wider mb-2">Breaches</div>
                          <div className="space-y-2">
                            {day.breaches.map((breach, i) => (
                              <div key={i} className="text-sm text-[var(--ink-primary)] font-mono">
                                {breach.rule_type.replace(/_/g, ' ')}: {breach.message}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                      {day.breaches.length === 0 && (
                        <div className="text-[var(--ink-muted)] text-sm">No breaches this day</div>
                      )}
                    </div>
                  </td>
                </tr>
              )}
            </React.Fragment>
          ))}
        </tbody>
      </table>
    </div>
  )
}