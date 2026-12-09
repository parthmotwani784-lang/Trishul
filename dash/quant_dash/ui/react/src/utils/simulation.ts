// Prop Firm Simulator - Core simulation logic (ported from Python)
// Runs entirely in the browser for instant feedback

import {
  ParsedTrade,
  SimulationResult,
  Phase,
  FirmProgram,
  Breach,
} from '../types'

interface SimConfig {
  firmProgram: FirmProgram
  accountSize: number
  phase: Phase
}

interface DayState {
  date: Date
  startingEquity: number
  endingEquity: number
  dailyPnl: number
  dailyPnlPct: number
  maxDrawdownPct: number
  tradesCount: number
  breaches: Breach[]
  peakEquity: number
}

export function simulateTrades(
  trades: ParsedTrade[],
  config: SimConfig
): SimulationResult {
  const { firmProgram, accountSize, phase } = config
  const phaseConfig = getPhaseConfig(firmProgram, phase)

  // Sort trades by exit time
  const sortedTrades = [...trades].sort((a, b) => a.exit_time.getTime() - b.exit_time.getTime())

  // Group trades by day
  const tradesByDay = groupTradesByDay(sortedTrades)

  const dailyStats: DayState[] = []
  let currentEquity = accountSize
  let peakEquity = accountSize
  let totalTrades = 0
  let totalPnl = 0
  let tradingDays = 0
  let daysToTarget: number | null = null
  let targetReached = false
  const allBreaches: Breach[] = []

  // Process each day
  for (const [date, dayTrades] of Object.entries(tradesByDay)) {
    const dayDate = new Date(date)
    const startingEquity = currentEquity
    let dayPnl = 0
    let dayMaxDd = 0
    let intraDayPeak = startingEquity

    // Process trades for this day
    for (const trade of dayTrades) {
      currentEquity += trade.pnl
      dayPnl += trade.pnl
      totalPnl += trade.pnl
      totalTrades++

      // Track intraday peak for drawdown
      if (currentEquity > intraDayPeak) {
        intraDayPeak = currentEquity
      }
      const dd = ((intraDayPeak - currentEquity) / intraDayPeak) * 100
      if (dd > dayMaxDd) dayMaxDd = dd
    }

    // Update peak equity
    if (currentEquity > peakEquity) {
      peakEquity = currentEquity
    }

    // Calculate metrics
    const dailyPnlPct = (dayPnl / startingEquity) * 100
    const overallDd = ((peakEquity - currentEquity) / peakEquity) * 100
    const maxDrawdownPct = Math.max(dayMaxDd, overallDd)

    // Check breaches for this day
    const dayBreaches = checkDayBreaches({
      date: dayDate,
      startingEquity,
      endingEquity: currentEquity,
      dailyPnl: dayPnl,
      dailyPnlPct,
      intradayMaxDd: dayMaxDd,        // For daily DD check (intraday peak-to-trough)
      overallMaxDd: overallDd,         // For overall max DD check
      maxDrawdownPct,                  // For display
      tradesCount: dayTrades.length,
      peakEquity,
      phaseConfig,
      accountSize,
      totalPnl,
      targetReached,
    })

    allBreaches.push(...dayBreaches)

    // Check if target reached
    if (!targetReached && currentEquity >= accountSize * (1 + phaseConfig.target_pct / 100)) {
      targetReached = true
      daysToTarget = tradingDays + 1
    }

    dailyStats.push({
      date: dayDate,
      startingEquity,
      endingEquity: currentEquity,
      dailyPnl: dayPnl,
      dailyPnlPct,
      maxDrawdownPct,
      tradesCount: dayTrades.length,
      breaches: dayBreaches,
      peakEquity,
    })

    tradingDays++
  }

  // Check minimum trading days
  if (tradingDays < phaseConfig.min_days) {
    allBreaches.push({
      rule_type: 'min_trading_days',
      severity: 'HARD_BREACH',
      message: `Minimum trading days not met: ${tradingDays}/${phaseConfig.min_days}`,
      value: tradingDays,
      limit: phaseConfig.min_days,
    })
  }

  // Check consistency rule (funded phase)
  let consistencyPct: number | null = null
  if (phase === 'FUNDED' && firmProgram.funded.consistency_rule) {
    const ruleMatch = firmProgram.funded.consistency_rule.match(/max_daily_pct_of_total_profit:\s*(\d+)/)
    if (ruleMatch) {
      const maxDailyPct = parseInt(ruleMatch[1], 10)
      const bestDay = dailyStats.reduce((max, d) => (d.dailyPnl > max.dailyPnl ? d : max), dailyStats[0])
      if (bestDay && totalPnl > 0) {
        consistencyPct = (bestDay.dailyPnl / totalPnl) * 100
        if (consistencyPct > maxDailyPct) {
          allBreaches.push({
            rule_type: 'consistency',
            severity: 'SOFT_BREACH',
            message: `Consistency rule violated: best day ${consistencyPct.toFixed(1)}% > ${maxDailyPct}% of total profit`,
            value: consistencyPct,
            limit: maxDailyPct,
          })
        }
      }
    }
  }

  // Final metrics
  const finalEquity = currentEquity
  const totalPnlPct = (totalPnl / accountSize) * 100
  const maxDrawdown = Math.max(...dailyStats.map(d => d.maxDrawdownPct), 0)

  // Check overall max drawdown
  if (maxDrawdown > phaseConfig.max_dd_pct) {
    allBreaches.push({
      rule_type: 'max_drawdown',
      severity: 'HARD_BREACH',
      message: `Max drawdown exceeded: ${maxDrawdown.toFixed(2)}% > ${phaseConfig.max_dd_pct}%`,
      value: maxDrawdown,
      limit: phaseConfig.max_dd_pct,
    })
  }

  // Check profit target
  const targetMet = totalPnlPct >= phaseConfig.target_pct

  // Calculate payout estimate
  let payoutEstimate = 0
  if (phase === 'FUNDED' && targetMet) {
    payoutEstimate = totalPnl * (firmProgram.funded.profit_split / 100)
  }

  // Determine pass/fail
  const hardBreaches = allBreaches.filter(b => b.severity === 'HARD_BREACH')
  const passed = hardBreaches.length === 0 && targetMet

  return {
    passed,
    final_equity: finalEquity,
    total_pnl: totalPnl,
    total_pnl_pct: totalPnlPct,
    max_drawdown: (maxDrawdown / 100) * accountSize,
    max_drawdown_pct: maxDrawdown,
    trading_days: tradingDays,
    days_to_target: daysToTarget,
    total_trades: totalTrades,
    payout_estimate: payoutEstimate,
    consistency_pct: consistencyPct,
    daily_stats: dailyStats.map(d => ({
      date: d.date,
      starting_equity: d.startingEquity,
      ending_equity: d.endingEquity,
      daily_pnl: d.dailyPnl,
      daily_pnl_pct: d.dailyPnlPct,
      max_drawdown_pct: d.maxDrawdownPct,
      trades_count: d.tradesCount,
      breaches: d.breaches,
    })),
    breaches: allBreaches,
    phase,
    firm: firmProgram.name,
    account_size: accountSize,
  }
}

function getPhaseConfig(program: FirmProgram, phase: Phase) {
  switch (phase) {
    case 'PHASE_1':
      return program.phase_1
    case 'PHASE_2':
      return program.phase_2
    case 'FUNDED':
      return {
        target_pct: 0, // No target in funded, just maintain
        max_dd_pct: program.funded.max_dd_pct,
        daily_dd_pct: program.funded.daily_dd_pct,
        min_days: 0,
      }
  }
}

function groupTradesByDay(trades: ParsedTrade[]): Record<string, ParsedTrade[]> {
  const grouped: Record<string, ParsedTrade[]> = {}

  for (const trade of trades) {
    const dateKey = trade.exit_time.toISOString().split('T')[0]
    if (!grouped[dateKey]) grouped[dateKey] = []
    grouped[dateKey].push(trade)
  }

  return grouped
}

function checkDayBreaches(params: {
  date: Date
  startingEquity: number
  endingEquity: number
  dailyPnl: number
  dailyPnlPct: number
  intradayMaxDd: number
  overallMaxDd: number
  maxDrawdownPct: number
  tradesCount: number
  peakEquity: number
  phaseConfig: { target_pct: number; max_dd_pct: number; daily_dd_pct: number; min_days: number }
  accountSize: number
  totalPnl: number
  targetReached: boolean
}): Breach[] {
  const breaches: Breach[] = []
  const { date, intradayMaxDd, overallMaxDd, phaseConfig, accountSize, totalPnl, targetReached } = params

  // Daily drawdown check — prop firms measure from intraday peak, not day open
  if (intradayMaxDd > phaseConfig.daily_dd_pct) {
    breaches.push({
      rule_type: 'daily_drawdown',
      severity: 'HARD_BREACH',
      message: `Daily drawdown breached: ${intradayMaxDd.toFixed(2)}% > ${phaseConfig.daily_dd_pct}%`,
      day: date,
      value: intradayMaxDd,
      limit: phaseConfig.daily_dd_pct,
    })
  }

  // Max drawdown check — overall max DD limit from all-time peak
  if (overallMaxDd > phaseConfig.max_dd_pct) {
    breaches.push({
      rule_type: 'max_drawdown',
      severity: 'HARD_BREACH',
      message: `Max drawdown breached: ${overallMaxDd.toFixed(2)}% > ${phaseConfig.max_dd_pct}%`,
      day: date,
      value: overallMaxDd,
      limit: phaseConfig.max_dd_pct,
    })
  }

  // Profit target (info only during challenge) — use cumulative P&L, not daily
  if (!targetReached && phaseConfig.target_pct > 0) {
    const targetAmount = accountSize * (phaseConfig.target_pct / 100)
    const progress = (totalPnl / targetAmount) * 100
    if (progress > 0) {
      breaches.push({
        rule_type: 'profit_target',
        severity: 'INFO',
        message: `Profit target progress: ${progress.toFixed(1)}%`,
        day: date,
        value: progress,
        limit: 100,
      })
    }
  }

  return breaches
}

// Generate synthetic trades for testing
export function generateTestTrades(
  profile: 'conservative' | 'moderate' | 'aggressive' | 'scalper' | 'swing' | 'dd_heavy',
  count: number
): ParsedTrade[] {
  const trades: ParsedTrade[] = []
  let currentDate = new Date('2024-01-01')
  let equity = 100000

  const profiles = {
    conservative: { winRate: 0.55, avgWin: 1.5, avgLoss: -1.0, tradesPerDay: 3 },
    moderate: { winRate: 0.5, avgWin: 2.0, avgLoss: -1.5, tradesPerDay: 5 },
    aggressive: { winRate: 0.45, avgWin: 3.0, avgLoss: -2.0, tradesPerDay: 8 },
    scalper: { winRate: 0.52, avgWin: 0.5, avgLoss: -0.4, tradesPerDay: 20 },
    swing: { winRate: 0.48, avgWin: 4.0, avgLoss: -2.5, tradesPerDay: 2 },
    dd_heavy: { winRate: 0.4, avgWin: 2.0, avgLoss: -3.0, tradesPerDay: 5 },
  }

  const config = profiles[profile]
  let tradeId = 0

  for (let i = 0; i < count; i++) {
    const isWin = Math.random() < config.winRate
    const pnlPct = isWin
      ? config.avgWin * (0.5 + Math.random())
      : config.avgLoss * (0.5 + Math.random())

    const pnl = equity * (pnlPct / 100)
    equity += pnl

    const entryTime = new Date(currentDate)
    entryTime.setHours(9 + Math.floor(Math.random() * 8), Math.floor(Math.random() * 60))

    const exitTime = new Date(entryTime)
    exitTime.setMinutes(exitTime.getMinutes() + Math.floor(Math.random() * 240))

    trades.push({
      entry_time: entryTime,
      exit_time: exitTime,
      symbol: 'EURUSD',
      direction: Math.random() > 0.5 ? 'long' : 'short',
      entry_price: 1.08 + Math.random() * 0.02,
      exit_price: 1.08 + Math.random() * 0.02,
      size: 1,
      pnl,
      commission: -2,
      swap: 0,
    })

    tradeId++

    // Move to next day occasionally
    if (tradeId % config.tradesPerDay === 0) {
      currentDate = new Date(currentDate)
      currentDate.setDate(currentDate.getDate() + 1)
      // Skip weekends
      while (currentDate.getDay() === 0 || currentDate.getDay() === 6) {
        currentDate.setDate(currentDate.getDate() + 1)
      }
    }
  }

  return trades
}