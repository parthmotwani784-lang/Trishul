// Firm Comparison Panel - Side-by-side multi-firm comparison (BuildAlpha style)

import { useState, useEffect } from 'react'
import { Table, TableHeader, TableBody, TableRow, TableHead, TableCell, TableFooter } from '../UI/Table'
import { useSimulation } from '../../hooks/useSimulation'

interface FirmComparisonPanelProps {
  trades: ParsedTrade[]
  selectedFirm: string
  selectedProgram: string
  accountSize: number
  mcMethod: string
  onFirmSelect?: (firm: string, program: string) => void
}

interface ComparisonRow {
  firm: string
  program: string
  fee: number
  accountType: string
  target: number
  maxDD: number
  dailyDD: number
  profitSplit: number
  consistencyRule: string | null
  // Simulation results
  passRate: number
  meanFinalEquity: number
  medianMaxDD: number
  edgeRatio: number
  evPerTicket: number
  payoutEstimate: number
  coinFlipPassRate: number
  coinFlipEV: number
}

import { ParsedTrade } from '../../types'

export function FirmComparisonPanel({ trades, selectedFirm, selectedProgram, accountSize, mcMethod, onFirmSelect }: FirmComparisonPanelProps) {
  const { firms, firmsLoading } = useSimulation()
  const [comparisonData, setComparisonData] = useState<ComparisonRow[]>([])
  const [running, setRunning] = useState(false)
  const [selectedRow, setSelectedRow] = useState<string | null>(null)

  // Build comparison for all firms when trades change
  useEffect(() => {
    if (trades.length === 0 || firmsLoading || firms.length === 0) {
      setComparisonData([])
      return
    }
    runComparison()
  }, [trades, firms, firmsLoading, accountSize, mcMethod])

  const runComparison = async () => {
    if (trades.length === 0) return
    setRunning(true)

    try {
      const results: ComparisonRow[] = []

      for (const firm of firms) {
        for (const program of firm.programs) {
          try {
            const response = await fetch('http://localhost:8000/api/prop-sim/run', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                firm: firm.name,
                program: program.name,
                account_size: accountSize || program.account_size,
                phase: 'phase_1',
                trades: trades.map(t => ({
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
                })),
                method: mcMethod,
                n_simulations: 2000, // Faster for comparison
              }),
            })

            if (!response.ok) continue

            const data = await response.json()

            // Also get coin-flip baseline
            const coinflipResponse = await fetch('http://localhost:8000/api/coinflip/calculate', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                target_pct: program.phase_1.target_pct,
                max_dd_pct: program.phase_1.max_dd_pct,
                daily_dd_pct: program.phase_1.daily_dd_pct,
                profit_split_pct: program.funded.profit_split,
                fee: program.fee,
              }),
            })
            const coinflip = coinflipResponse.ok ? await coinflipResponse.json() : { pass_rate_pct: 0, ev_multiple: 0 }

            const meanFinalEquity = data.final_equity || 0
            const totalReturn = data.total_pnl_pct || 0
            const medianMaxDD = data.max_drawdown_pct || 0

            // Edge ratio = total return / median max DD
            const edgeRatio = medianMaxDD > 0 ? totalReturn / medianMaxDD : 0

            // EV per ticket = pass_rate * profit_split * maxDD * account / fee / 100
            const passProb = data.passed ? 1 : 0 // Simplified - would need MC pass rate
            const evPerTicket = passProb * (program.funded.profit_split / 100) * program.phase_1.max_dd_pct * (accountSize || program.account_size) / program.fee

            // Payout estimate
            const payoutEstimate = data.payout_estimate || 0

            results.push({
              firm: firm.name,
              program: program.name,
              fee: program.fee,
              accountType: program.account_type,
              target: program.phase_1.target_pct,
              maxDD: program.phase_1.max_dd_pct,
              dailyDD: program.phase_1.daily_dd_pct,
              profitSplit: program.funded.profit_split,
              consistencyRule: program.funded.consistency_rule,
              passRate: data.passed ? 100 : 0, // Simplified - single run
              meanFinalEquity,
              medianMaxDD,
              edgeRatio,
              evPerTicket,
              payoutEstimate,
              coinFlipPassRate: coinflip.pass_rate_pct || 0,
              coinFlipEV: coinflip.ev_multiple || 0,
            })
          } catch (e) {
            console.error(`Comparison failed for ${firm.name} ${program.name}:`, e)
          }
        }
      }

      // Sort by edge ratio descending
      results.sort((a, b) => b.edgeRatio - a.edgeRatio)
      setComparisonData(results)
    } catch (e) {
      console.error('Comparison error:', e)
    } finally {
      setRunning(false)
    }
  }

  const handleRowClick = (row: ComparisonRow) => {
    setSelectedRow(`${row.firm}|${row.program}`)
    if (onFirmSelect) {
      onFirmSelect(row.firm, row.program)
    }
  }

  if (trades.length === 0) {
    return (
      <div className="flex items-center justify-center h-[40vh] text-[var(--ink-secondary)]">
        <div className="text-center">
          <div className="text-6xl mb-4">📊</div>
          <p className="text-lg">Load trades to see firm comparison</p>
          <p className="text-sm mt-1">Run a simulation to compare all firms</p>
        </div>
      </div>
    )
  }

  if (running) {
    return (
      <div className="flex items-center justify-center h-[40vh]">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-4 border-[var(--primary)] border-t-transparent mx-auto mb-4" />
          <p>Running comparison across {firms.length} firms...</p>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold">Multi-Firm Comparison</h2>
        <button
          className="btn btn-secondary"
          onClick={runComparison}
          disabled={running}
        >
          {running ? 'Running...' : 'Refresh Comparison'}
        </button>
      </div>

      <div className="card">
        <div className="card-body p-0">
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-8"></TableHead>
                  <TableHead>Firm</TableHead>
                  <TableHead>Program</TableHead>
                  <TableHead className="text-right">Fee</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead className="text-right">Target</TableHead>
                  <TableHead className="text-right">Max DD</TableHead>
                  <TableHead className="text-right">Daily DD</TableHead>
                  <TableHead className="text-right">Split</TableHead>
                  <TableHead className="text-right">Edge Ratio</TableHead>
                  <TableHead className="text-right">EV/Ticket</TableHead>
                  <TableHead className="text-right">Payout</TableHead>
                  <TableHead className="text-right">Coin-Flip</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {comparisonData.map((row) => {
                  const isSelected = selectedRow === `${row.firm}|${row.program}`
                  const isCurrent = row.firm === selectedFirm && row.program === selectedProgram
                  const edgeRatioClass = row.edgeRatio > 1 ? 'text-[var(--success)]' : row.edgeRatio > 0.5 ? 'text-[var(--warning)]' : 'text-[var(--danger)]'

                  return (
                    <TableRow
                      key={`${row.firm}|${row.program}`}
                      onClick={() => handleRowClick(row)}
                      className={`cursor-pointer transition-colors ${isSelected ? 'bg-[var(--primary)]/10' : ''} ${isCurrent ? 'bg-[var(--primary)]/5' : ''} hover:bg-[var(--surface-1)]`}
                    >
                      <TableCell className="text-center">
                        {isCurrent && <span className="text-[var(--primary)] font-bold">★</span>}
                        {isSelected && <span className="text-[var(--primary)] font-bold">✓</span>}
                      </TableCell>
                      <TableCell className="font-medium">{row.firm}</TableCell>
                      <TableCell>{row.program}</TableCell>
                      <TableCell className="text-right font-mono">${row.fee}</TableCell>
                      <TableCell>
                        <span className={`px-2 py-0.5 rounded text-xs font-medium ${getTypeColor(row.accountType)}`}>
                          {row.accountType}
                        </span>
                      </TableCell>
                      <TableCell className="text-right font-mono">{row.target}%</TableCell>
                      <TableCell className="text-right font-mono">{row.maxDD}%</TableCell>
                      <TableCell className="text-right font-mono">{row.dailyDD}%</TableCell>
                      <TableCell className="text-right font-mono">{row.profitSplit}%</TableCell>
                      <TableCell className={`text-right font-mono font-semibold ${edgeRatioClass}`}>
                        {row.edgeRatio.toFixed(2)}
                      </TableCell>
                      <TableCell className="text-right font-mono">${row.evPerTicket.toFixed(2)}</TableCell>
                      <TableCell className="text-right font-mono font-semibold text-[var(--success)]">
                        ${row.payoutEstimate.toLocaleString()}
                      </TableCell>
                      <TableCell className="text-right font-mono text-[var(--ink-muted)]">
                        {row.coinFlipPassRate.toFixed(1)}% / {row.coinFlipEV.toFixed(2)}x
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
              <TableFooter>
                <TableRow>
                  <TableHead colSpan={2}>Legend</TableHead>
                  <TableHead colSpan={11} className="text-left text-sm text-[var(--ink-muted)]">
                    ★ Current selection | ✓ Selected for comparison | Edge Ratio = Return % / Max DD % | EV/Ticket = Pass prob × Split × DD × Balance / Fee
                    | Coin-Flip = Random entry baseline (DD/(Target+DD) × Split × DD / Fee)
                  </TableHead>
                </TableRow>
              </TableFooter>
            </Table>
          </div>
        </div>
      </div>

      {comparisonData.length > 0 && (
        <div className="card">
          <div className="card-header">
            <h3 className="text-lg font-semibold">Quick Stats</h3>
          </div>
          <div className="card-body grid grid-cols-2 md:grid-cols-4 gap-4">
            <StatBox
              label="Best Edge Ratio"
              value={comparisonData[0]?.edgeRatio.toFixed(2) || '—'}
              firm={comparisonData[0]?.firm}
              program={comparisonData[0]?.program}
              color="green"
            />
            <StatBox
              label="Highest EV/Ticket"
              value={`$${(Math.max(...comparisonData.map(d => d.evPerTicket))).toFixed(2)}`}
              firm={comparisonData.reduce((a, b) => a.evPerTicket > b.evPerTicket ? a : b)?.firm}
              program={comparisonData.reduce((a, b) => a.evPerTicket > b.evPerTicket ? a : b)?.program}
              color="cyan"
            />
            <StatBox
              label="Most Programs Pass"
              value={comparisonData.filter(d => d.passRate > 0).length.toString()}
              firm={`${comparisonData.filter(d => d.passRate > 0).length} of ${comparisonData.length}`}
              program=""
              color="violet"
            />
            <StatBox
              label="Best Payout"
              value={`$${Math.max(...comparisonData.map(d => d.payoutEstimate)).toLocaleString()}`}
              firm={comparisonData.reduce((a, b) => a.payoutEstimate > b.payoutEstimate ? a : b)?.firm}
              program={comparisonData.reduce((a, b) => a.payoutEstimate > b.payoutEstimate ? a : b)?.program}
              color="amber"
            />
          </div>
        </div>
      )}
    </div>
  )
}

function getTypeColor(type: string): string {
  switch (type) {
    case 'Instant Funding': return 'bg-[var(--success)]/20 text-[var(--success)]'
    case '1-Step Challenge': return 'bg-[var(--primary)]/20 text-[var(--primary)]'
    case '2-Step Challenge': return 'bg-[var(--violet)]/20 text-[var(--violet)]'
    case '3-Step Challenge': return 'bg-[var(--amber)]/20 text-[var(--amber)]'
    case 'Bootcamp / Evaluation': return 'bg-[var(--muted)]/20 text-[var(--muted)]'
    default: return 'bg-[var(--surface-1)] text-[var(--ink-primary)]'
  }
}

function StatBox({ label, value, firm, program, color }: { label: string; value: string; firm: string; program: string; color: string }) {
  const colors: Record<string, string> = {
    green: 'bg-[var(--success)]/10 text-[var(--success)] border-[var(--success)]/20',
    cyan: 'bg-[var(--primary)]/10 text-[var(--primary)] border-[var(--primary)]/20',
    violet: 'bg-[var(--violet)]/10 text-[var(--violet)] border-[var(--violet)]/20',
    amber: 'bg-[var(--amber)]/10 text-[var(--amber)] border-[var(--amber)]/20',
  }

  return (
    <div className={`p-4 rounded-lg border ${colors[color] || colors.green}`}>
      <div className="text-xs uppercase tracking-wider text-[var(--ink-muted)]">{label}</div>
      <div className="text-2xl font-bold mt-1">{value}</div>
      {firm && (
        <div className="text-xs text-[var(--ink-secondary)] mt-1">
          {firm} {program && <> <span className="text-[var(--muted)]">/</span> {program} </>}
        </div>
      )}
    </div>
  )
}