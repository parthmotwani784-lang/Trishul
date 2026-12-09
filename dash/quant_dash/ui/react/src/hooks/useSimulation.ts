// Custom hook for simulation state management

import { useState, useCallback, useMemo } from 'react'
import { ParsedTrade, SimulationResult, Phase, Toast, CoinFlipMetrics } from '../types'
import { generateTestTrades } from '../utils/simulation'
import { getQuickStats } from '../utils/tradeParser'
import { useFirmRules } from './useFirmRules'

interface UseSimulationReturn {
  // State
  trades: ParsedTrade[]
  result: SimulationResult | null
  loading: boolean
  error: string | null
  toasts: Toast[]
  firms: Array<{ name: string; programs: any[] }>
  firmsLoading: boolean

  // Actions
  setTrades: (trades: ParsedTrade[]) => void
  runSimulation: (firmName: string, programName: string, accountSize: number, phase: Phase, mcMethod?: string) => Promise<void>
  runSyntheticTest: (profile: string, count: number, firmName: string, programName: string, accountSize: number, phase: Phase, mcMethod?: string) => Promise<void>
  clearResult: () => void
  addToast: (toast: Omit<Toast, 'id'>) => void
  removeToast: (id: string) => void

  // Computed
  quickStats: ReturnType<typeof import('../utils/tradeParser').getQuickStats> | null
  coinFlipMetrics: CoinFlipMetrics | null
}

const API_BASE = 'http://localhost:8000'

export function useSimulation(): UseSimulationReturn {
  const [trades, setTradesState] = useState<ParsedTrade[]>([])
  const [result, setResult] = useState<SimulationResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [toasts, setToasts] = useState<Toast[]>([])

  const { firms, isLoading: firmsLoading } = useFirmRules()

  const quickStats = useMemo(() => {
    if (trades.length === 0) return null
    return getQuickStats(trades)
  }, [trades])

  const coinFlipMetrics = useMemo(() => {
    if (!result) return null
    // Compute coin-flip baseline from result data
    // pass_prob = DD / (Target + DD)
    // Using max_dd_pct from result as the DD, and a reasonable target
    const maxDd = result.max_drawdown_pct || 10
    const target = 10 // default target
    const passProb = maxDd / (target + maxDd)
    const passRate = passProb * 100
    const evMultiple = passProb * 0.8 * maxDd / 100 * 100 // profit_split * max_dd / fee * 100
    return { pass_rate: passRate, ev_multiple: evMultiple }
  }, [result])

  const setTrades = useCallback((newTrades: ParsedTrade[]) => {
    setTradesState(newTrades)
    setResult(null)
    setError(null)
  }, [])

  const getProgram = useCallback((firmName: string, programName: string) => {
    const firm = firms.find(f => f.name === firmName)
    if (!firm) return null
    return firm.programs.find(p => p.name === programName) || null
  }, [firms])

  const callBackendSim = async (
    trades: ParsedTrade[],
    firmName: string,
    programName: string,
    accountSize: number,
    phase: Phase,
    mcMethod: string = 'start_date_replay'
  ): Promise<SimulationResult> => {
    const program = getProgram(firmName, programName)
    if (!program) {
      throw new Error(`Program ${programName} not found for ${firmName}`)
    }

    const simAccountSize = accountSize || program.account_size

    const response = await fetch(`${API_BASE}/api/prop-sim/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        firm: firmName,
        program: programName,
        account_size: simAccountSize,
        phase: phase.toLowerCase(),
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
      }),
    })

    if (!response.ok) {
      const err = await response.json()
      throw new Error(err.detail || 'Simulation failed')
    }

    const data = await response.json()
    return data as SimulationResult
  }

  const runSimulation = useCallback(async (
    firmName: string,
    programName: string,
    accountSize: number,
    phase: Phase,
    mcMethod: string = 'start_date_replay'
  ) => {
    if (trades.length === 0) {
      setError('No trades loaded')
      return
    }

    setLoading(true)
    setError(null)

    try {
      const simResult = await callBackendSim(trades, firmName, programName, accountSize, phase, mcMethod)

      setResult(simResult)
      addToast({
        type: simResult.passed ? 'success' : 'error',
        message: simResult.passed
          ? `✅ Challenge PASSED! Final equity: $${simResult.final_equity.toLocaleString()}`
          : `❌ Challenge FAILED. Max DD: ${simResult.max_drawdown_pct.toFixed(2)}%`,
      })
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Simulation failed'
      setError(msg)
      addToast({ type: 'error', message: msg })
    } finally {
      setLoading(false)
    }
  }, [trades, getProgram])

  const runSyntheticTest = useCallback(async (
    profile: string,
    count: number,
    firmName: string,
    programName: string,
    accountSize: number,
    phase: Phase,
    mcMethod: string = 'start_date_replay'
  ) => {
    setLoading(true)
    setError(null)

    try {
      const program = getProgram(firmName, programName)
      if (!program) {
        throw new Error(`Program ${programName} not found for ${firmName}`)
      }

      const syntheticTrades = generateTestTrades(profile as any, count)
      setTradesState(syntheticTrades)

      const simResult = await callBackendSim(syntheticTrades, firmName, programName, accountSize, phase, mcMethod)

      setResult(simResult)
      addToast({
        type: simResult.passed ? 'success' : 'error',
        message: `Synthetic test complete: ${syntheticTrades.length} trades, ${simResult.passed ? 'PASSED' : 'FAILED'}`,
      })
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Synthetic test failed'
      setError(msg)
      addToast({ type: 'error', message: msg })
    } finally {
      setLoading(false)
    }
  }, [getProgram])

  const clearResult = useCallback(() => {
    setResult(null)
    setError(null)
  }, [])

  const addToast = useCallback((toast: Omit<Toast, 'id'>) => {
    const id = Math.random().toString(36).slice(2, 9)
    setToasts(prev => [...prev, { ...toast, id }])
    // Auto-remove after 5 seconds
    setTimeout(() => {
      setToasts(prev => prev.filter(t => t.id !== id))
    }, 5000)
  }, [])

  const removeToast = useCallback((id: string) => {
    setToasts(prev => prev.filter(t => t.id !== id))
  }, [])

  return {
    trades,
    result,
    loading,
    error,
    toasts,
    firms,
    firmsLoading,
    setTrades,
    runSimulation,
    runSyntheticTest,
    clearResult,
    addToast,
    removeToast,
    quickStats,
    coinFlipMetrics,
  }
}