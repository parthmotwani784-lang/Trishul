// useStrategyBacktest Hook - Manages strategy backtest state and execution

import { useState, useCallback, useRef } from 'react'
import { BacktestConfig, BacktestJob, BacktestResult, Platform } from '../types'
import { runNT8Backtest, runMT5Backtest, testNT8Connection, testMT5Connection } from '../api/bridges'

export interface UseStrategyBacktestReturn {
  job: BacktestJob | null
  result: BacktestResult | null
  error: string | null
  isRunning: boolean
  progress: number
  stage: BacktestJob['stage']
  message: string
  runBacktest: (config: BacktestConfig, sourceCode: string) => Promise<void>
  cancelBacktest: () => void
  reset: () => void
  testConnection: (platform: Platform) => Promise<{ connected: boolean; status?: string }>
}

export function useStrategyBacktest(): UseStrategyBacktestReturn {
  const [job, setJob] = useState<BacktestJob | null>(null)
  const [result, setResult] = useState<BacktestResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  const abortControllerRef = useRef<AbortController | null>(null)
  const isCancelledRef = useRef(false)

  const updateJob = useCallback((updates: Partial<BacktestJob>) => {
    setJob((prev: BacktestJob | null) => prev ? { ...prev, ...updates } : null)
  }, [])

  const runBacktest = useCallback(async (config: BacktestConfig, sourceCode: string) => {
    // Reset state
    isCancelledRef.current = false
    abortControllerRef.current = new AbortController()
    setError(null)
    setResult(null)

    const jobId = `job_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`

    const initialJob: BacktestJob = {
      id: jobId,
      status: 'pending',
      progress: 0,
      stage: 'uploading',
      message: 'Initializing...',
    }

    setJob(initialJob)

    try {
      // Stage: Uploading/Compiling
      updateJob({
        status: 'compiling',
        progress: 10,
        stage: 'compiling',
        message: config.platform === 'NT8' ? 'Sending to NT8 bridge...' : 'Compiling MQL5 strategy...'
      })

      // Stage: Backtesting
      updateJob({
        status: 'running',
        progress: 30,
        stage: 'backtesting',
        message: `Running backtest on ${config.platform}...`
      })

      // Run the actual backtest
      let backtestResult: BacktestResult

      if (config.platform === 'NT8') {
        // Simulate progress updates for NT8
        const progressInterval = setInterval(() => {
          if (isCancelledRef.current) return
          setJob((prev: BacktestJob | null) => prev ? {
            ...prev,
            progress: Math.min(prev.progress + 5, 80),
            message: `NT8 backtest running... ${Math.min(prev.progress + 5, 80)}%`
          } : null)
        }, 3000)

        backtestResult = await runNT8Backtest(config, sourceCode)
        clearInterval(progressInterval)
      } else {
        // MT5
        backtestResult = await runMT5Backtest(config, sourceCode)
      }

      if (isCancelledRef.current) {
        updateJob({ status: 'failed', stage: 'idle', message: 'Cancelled', progress: 0 })
        return
      }

      // Stage: Parsing results
      updateJob({
        progress: 90,
        stage: 'parsing',
        message: 'Parsing results...'
      })

      // Simulate parsing delay
      await new Promise(resolve => setTimeout(resolve, 500))

      // Complete
      updateJob({
        status: 'completed',
        progress: 100,
        stage: 'done',
        message: 'Backtest completed!',
        result: backtestResult,
      })

      setResult(backtestResult)

    } catch (err) {
      if (isCancelledRef.current) return

      const errorMessage = err instanceof Error ? err.message : 'Backtest failed'
      setError(errorMessage)

      updateJob({
        status: 'failed',
        progress: 0,
        stage: 'idle',
        message: errorMessage,
        error: errorMessage,
      })
    }
  }, [updateJob])

  const cancelBacktest = useCallback(() => {
    isCancelledRef.current = true
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
    }
    setJob(prev => prev ? {
      ...prev,
      status: 'failed',
      stage: 'idle',
      message: 'Cancelled by user',
      progress: 0,
    } : null)
  }, [])

  const reset = useCallback(() => {
    setJob(null)
    setResult(null)
    setError(null)
    isCancelledRef.current = false
  }, [])

  const testConnection = useCallback(async (platform: Platform) => {
    if (platform === 'NT8') {
      return testNT8Connection()
    }
    return testMT5Connection()
  }, [])

  return {
    job,
    result,
    error,
    isRunning: job?.status === 'pending' || job?.status === 'compiling' || job?.status === 'running',
    progress: job?.progress || 0,
    stage: job?.stage || 'idle',
    message: job?.message || 'Ready',
    runBacktest,
    cancelBacktest,
    reset,
    testConnection,
  }
}