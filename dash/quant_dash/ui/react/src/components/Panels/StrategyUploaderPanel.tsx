// Strategy Uploader Panel - Upload custom MQL5 strategies and run backtests via MT5 MCP bridge

import React, { useState, useCallback, useEffect } from 'react'
import { Play, XCircle, Loader2, FileText, ArrowDown, Wifi, WifiOff, CheckCircle, Terminal } from 'lucide-react'
import { ParsedTrade, BacktestConfig, Phase } from '../../types'
import { StatGrid } from '../UI/StatTile'
import { useSimulation } from '../../hooks/useSimulation'
import { useStrategyBacktest } from '../../hooks/useStrategyBacktest'
import { getPlatformSymbols, getPlatformTimeframes } from '../../api/bridges'

// Default phase for simulation (Phase 1 rules applied)
const DEFAULT_PHASE: Phase = 'PHASE_1'

interface StrategyUploaderPanelProps {
  onTradesLoaded: (trades: ParsedTrade[]) => void
  onRunSimulation: () => void
  loading: boolean
  selectedFirm: string
  selectedProgram: string
  accountSize: number
}

export function StrategyUploaderPanel({
  onTradesLoaded,
  onRunSimulation,
  loading,
  selectedFirm,
  selectedProgram,
  accountSize,
}: StrategyUploaderPanelProps) {
  const { runSimulation } = useSimulation()
  const {
    job,
    result: backtestResult,
    error,
    isRunning,
    progress,
    message,
    runBacktest,
    cancelBacktest,
    reset,
    testConnection,
  } = useStrategyBacktest()

  // Platform is MT5 only
  const platform: 'MT5' = 'MT5'

  // Strategy file
  const [strategyFile, setStrategyFile] = useState<File | null>(null)
  const [strategyName, setStrategyName] = useState('')
  const [strategyCode, setStrategyCode] = useState('')

  // Backtest parameters (MT5 defaults)
  const [symbol, setSymbol] = useState(() => getPlatformSymbols('MT5')[0])
  const [timeframe, setTimeframe] = useState(() => getPlatformTimeframes('MT5')[2])
  const [startDate, setStartDate] = useState('2022-01-01')
  const [endDate, setEndDate] = useState(new Date().toISOString().split('T')[0])
  const [parameters, setParameters] = useState<Record<string, any>>({})

  // Connection status
  const [connectionStatus, setConnectionStatus] = useState<'unknown' | 'connected' | 'disconnected' | 'testing' | 'success'>('unknown')

  // MT5 symbols/timeframes
  const currentSymbols = getPlatformSymbols('MT5')
  const currentTimeframes = getPlatformTimeframes('MT5')

  // Handle strategy file upload
  const handleStrategyFile = useCallback((file: File) => {
    setStrategyFile(file)
    setStrategyName(file.name.replace(/\.mq5$/i, ''))

    const reader = new FileReader()
    reader.onload = (e) => {
      setStrategyCode(e.target?.result as string)
    }
    reader.readAsText(file)
  }, [])

  // Handle drag & drop
  const handleDrag = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
  }, [])

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    const file = e.dataTransfer.files[0]
    if (file && file.name.endsWith('.mq5')) {
      handleStrategyFile(file)
    }
  }, [handleStrategyFile])

  const handleFileSelect = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file && file.name.endsWith('.mq5')) {
      handleStrategyFile(file)
    }
  }, [handleStrategyFile])

  // Handle run backtest
  const handleRunBacktest = useCallback(async () => {
    if (!strategyFile || !strategyCode.trim()) {
      return
    }

    const config: BacktestConfig = {
      platform,
      symbol,
      timeframe,
      startDate,
      endDate,
      parameters: {
        ...parameters,
        strategy_name: strategyName,
      },
      accountSize,
      leverage: 100,
      deposit: accountSize,
    }

    await runBacktest(config, strategyCode)
  }, [strategyFile, strategyCode, symbol, timeframe, startDate, endDate, parameters, accountSize, runBacktest])

  // Process backtest result trades
  const processBacktestTrades = useCallback(async (result: any) => {
    const trades: ParsedTrade[] = (result.trades || []).map((t: any) => ({
      entry_time: new Date(t.entry_time || t.EntryTime),
      exit_time: new Date(t.exit_time || t.ExitTime),
      symbol: t.symbol || t.Symbol || symbol,
      direction: (t.direction || t.Direction || 'long').toLowerCase() as 'long' | 'short',
      entry_price: t.entry_price || t.EntryPrice || 0,
      exit_price: t.exit_price || t.ExitPrice || 0,
      size: t.size || t.Quantity || t.Contracts || 1,
      pnl: t.pnl || t.NetProfit || t.Profit || 0,
      commission: t.commission || t.Commission || 0,
      swap: t.swap || t.Slippage || t.Swap || 0,
    }))

    if (trades.length > 0) {
      onTradesLoaded(trades)
      runSimulation(selectedFirm, selectedProgram, accountSize, DEFAULT_PHASE)
    }
  }, [onTradesLoaded, runSimulation, selectedFirm, selectedProgram, accountSize, symbol])

  // Handle backtest completion
  useEffect(() => {
    if (backtestResult && !isRunning) {
      processBacktestTrades(backtestResult)
    }
  }, [backtestResult, isRunning, processBacktestTrades])

  // Test connection
  const [isTestingConnection, setIsTestingConnection] = useState(false)

  const handleTestConnection = useCallback(async () => {
    setIsTestingConnection(true)
    setConnectionStatus('testing')
    try {
      const result = await testConnection(platform)
      if (result.connected) {
        setConnectionStatus('success')
        // Keep success state visible for at least 1.5s
        await new Promise(resolve => setTimeout(resolve, 1500))
        // Then transition to persistent 'connected' state
        setConnectionStatus('connected')
      } else {
        setConnectionStatus('disconnected')
      }
    } catch {
      setConnectionStatus('disconnected')
    } finally {
      setIsTestingConnection(false)
    }
  }, [testConnection, platform])

  // Parameter editor
  const addParameter = useCallback(() => {
    setParameters(prev => ({ ...prev, [`param_${Object.keys(prev).length + 1}`]: '' }))
  }, [])

  const removeParameter = useCallback((key: string) => {
    setParameters(prev => {
      const next = { ...prev }
      delete next[key]
      return next
    })
  }, [])

  // Reset when new file uploaded
  useEffect(() => {
    if (strategyFile) {
      reset()
    }
  }, [strategyFile, reset])

  return (
    <div className="space-y-6">
      <div className="section-header">
        <span className="section-header-icon">🚀</span>
        <div>
          <div className="section-header-title">Strategy Uploader</div>
          <div className="section-header-subtitle">Upload MQL5 strategies & run backtests via MT5 MCP bridge</div>
        </div>
      </div>

      {/* Connection Test */}
      <div className="card">
        <div className="card-header">
          <div className="text-[var(--ink-secondary)] text-xs uppercase tracking-wider mb-2">MT5 Bridge Connection</div>
        </div>
        <div className="card-body">
          <div className="flex flex-wrap gap-4 items-end">
            <button
              className="btn btn-secondary flex items-center gap-2"
              onClick={handleTestConnection}
              disabled={isRunning || isTestingConnection}
            >
              <Terminal className="w-4 h-4" />
              {isTestingConnection ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Testing...
                </>
              ) : (
                'Test Connection'
              )}
            </button>
            <span className={`flex items-center gap-1 text-xs font-mono ${
              connectionStatus === 'success' ? 'text-[var(--neon-green)]' :
              connectionStatus === 'connected' ? 'text-[var(--neon-green)]' :
              connectionStatus === 'disconnected' ? 'text-[var(--neon-red)]' :
              connectionStatus === 'testing' ? 'text-[var(--neon-yellow)]' :
              'text-[var(--ink-muted)]'
            }`}>
              {connectionStatus === 'success' && <CheckCircle className="w-3 h-3" />}
              {connectionStatus === 'connected' && <Wifi className="w-3 h-3" />}
              {connectionStatus === 'disconnected' && <WifiOff className="w-3 h-3" />}
              {connectionStatus === 'testing' && <Loader2 className="w-3 h-3 animate-spin" />}
              {connectionStatus === 'success' && 'Connection Successful'}
              {connectionStatus === 'connected' && 'Connected'}
              {connectionStatus === 'disconnected' && 'Disconnected'}
              {connectionStatus === 'testing' && 'Testing...'}
              {connectionStatus === 'unknown' && 'MT5 Bridge'}
            </span>
          </div>
        </div>
      </div>

      {/* Strategy Upload */}
      <div className="card">
        <div className="card-header">
          <div className="section-header">
            <span className="section-header-icon">📝</span>
            <div className="section-header-title">Strategy Code</div>
          </div>
        </div>
        <div className="card-body space-y-4">
          <div>
            <label className="stat-tile-label mb-1 block">Strategy Name</label>
            <input
              type="text"
              className="input w-full"
              value={strategyName}
              onChange={(e) => setStrategyName(e.target.value)}
              placeholder="MyStrategy"
              disabled={isRunning}
            />
          </div>

          <div
            className={`file-uploader relative ${strategyFile ? 'border-[var(--neon-cyan)] bg-[rgba(0,255,255,0.05)]' : ''}`}
            onDragEnter={handleDrag}
            onDragLeave={handleDrag}
            onDragOver={handleDrag}
            onDrop={handleDrop}
          >
            <input
              type="file"
              accept=".mq5"
              className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
              onChange={handleFileSelect}
              disabled={isRunning}
            />
            <div className="flex flex-col items-center gap-3">
              <FileText className="w-12 h-12 text-[var(--ink-muted)]" />
              <div className="text-center">
                <p className="text-[var(--ink-primary)] font-medium">
                  Drag & drop .mq5 (MQL5) file
                </p>
                <p className="text-[var(--ink-secondary)] text-sm mt-1">
                  Or click to browse
                </p>
              </div>
            </div>
          </div>

          {strategyFile && (
            <div className="bg-[var(--surface-2)] border border-[var(--grid)] rounded-lg p-4">
              <div className="flex items-center justify-between mb-2">
                <p className="font-mono text-sm text-[var(--neon-cyan)]">{strategyFile.name}</p>
                <span className="text-xs text-[var(--ink-muted)]">{(strategyFile.size / 1024).toFixed(1)} KB</span>
              </div>
              <div className="bg-[var(--surface-0)] rounded p-3 max-h-64 overflow-auto font-mono text-xs text-[var(--ink-secondary)]">
                <pre>{strategyCode.slice(0, 2000)}</pre>
                {strategyCode.length > 2000 && <span className="text-[var(--ink-muted)]">... ({strategyCode.length} chars total)</span>}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Backtest Parameters */}
      <div className="card">
        <div className="card-header">
          <div className="section-header">
            <span className="section-header-icon">⚙️</span>
            <div className="section-header-title">Backtest Parameters</div>
          </div>
        </div>
        <div className="card-body space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div>
              <label className="stat-tile-label mb-1 block">Symbol</label>
              <select
                className="select w-full"
                value={symbol}
                onChange={(e) => setSymbol(e.target.value)}
                disabled={isRunning}
              >
                {currentSymbols.map(s => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
            <div>
              <label className="stat-tile-label mb-1 block">Timeframe</label>
              <select
                className="select w-full"
                value={timeframe}
                onChange={(e) => setTimeframe(e.target.value)}
                disabled={isRunning}
              >
                {currentTimeframes.map(tf => <option key={tf} value={tf}>{tf}</option>)}
              </select>
            </div>
            <div>
              <label className="stat-tile-label mb-1 block">Start Date</label>
              <input
                type="date"
                className="input w-full"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                disabled={isRunning}
              />
            </div>
            <div>
              <label className="stat-tile-label mb-1 block">End Date</label>
              <input
                type="date"
                className="input w-full"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                max={new Date().toISOString().split('T')[0]}
                disabled={isRunning}
              />
            </div>
          </div>

          {/* Strategy Parameters */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="stat-tile-label mb-0">Strategy Parameters</label>
              <button className="btn btn-secondary text-sm" onClick={addParameter} disabled={isRunning}>+ Add</button>
            </div>
            {Object.entries(parameters).map(([key, value]) => (
              <div key={key} className="flex gap-2 mb-2">
                <input
                  type="text"
                  className="input flex-1"
                  placeholder="Parameter name"
                  value={key}
                  onChange={(e) => {
                    if (e.target.value !== key) {
                      setParameters(prev => {
                        const next = { ...prev }
                        delete next[key]
                        next[e.target.value] = prev[key]
                        return next
                      })
                    }
                  }}
                  disabled={isRunning}
                />
                <input
                  type="text"
                  className="input flex-1"
                  placeholder="Value"
                  value={value}
                  onChange={(e) => setParameters(prev => ({ ...prev, [key]: e.target.value }))}
                  disabled={isRunning}
                />
                <button
                  className="btn btn-secondary text-[var(--neon-red)] hover:text-[var(--neon-red)]"
                  onClick={() => removeParameter(key)}
                  disabled={isRunning}
                >
                  <XCircle className="w-4 h-4" />
                </button>
              </div>
            ))}
            {Object.keys(parameters).length === 0 && (
              <p className="text-[var(--ink-muted)] text-sm">No parameters defined. Using strategy defaults.</p>
            )}
          </div>
        </div>
      </div>

      {/* Backtest Progress */}
      {(isRunning || job) && (
        <div className="card">
          <div className="card-header">
            <div className="section-header">
              <span className="section-header-icon">⏳</span>
              <div className="section-header-title">Backtest Progress</div>
            </div>
          </div>
          <div className="card-body">
            <div className="mb-2 flex justify-between text-sm">
              <span className="text-[var(--ink-secondary)]">{message}</span>
              <span className="font-mono text-[var(--neon-cyan)]">{progress}%</span>
            </div>
            <div className="w-full h-2 bg-[var(--surface-3)] rounded-full overflow-hidden">
              <div
                className="h-full rounded-full transition-all duration-300"
                style={{
                  width: `${progress}%`,
                  backgroundColor:
                    error ? 'var(--neon-red)' :
                    !isRunning && job?.status === 'completed' ? 'var(--neon-green)' :
                    'var(--neon-cyan)',
                }}
              />
            </div>
            {isRunning && (
              <button className="btn btn-secondary text-sm mt-3 flex items-center gap-2" onClick={cancelBacktest}>
                <Loader2 className="w-4 h-4 animate-spin" />
                Cancel
              </button>
            )}
          </div>
        </div>
      )}

      {/* Error Display */}
      {error && !isRunning && (
        <div className="card border-[var(--neon-red)]">
          <div className="card-header">
            <div className="section-header">
              <span className="section-header-icon">❌</span>
              <div className="section-header-title text-[var(--neon-red)]">Backtest Failed</div>
            </div>
          </div>
          <div className="card-body">
            <p className="text-[var(--neon-red)] font-mono text-sm">{error}</p>
            <button className="btn btn-secondary text-sm mt-3" onClick={reset}>Dismiss</button>
          </div>
        </div>
      )}

      {/* Backtest Result Summary */}
      {backtestResult && !isRunning && (
        <div className="card border-[var(--neon-cyan)]">
          <div className="card-header">
            <div className="section-header">
              <span className="section-header-icon">✅</span>
              <div className="section-header-title">Backtest Result</div>
            </div>
          </div>
          <div className="card-body">
            <StatGrid tiles={[
              { label: 'Net Profit', value: `$${(backtestResult.metrics?.net_profit || backtestResult.metrics?.total_pnl || 0).toLocaleString()}`, trend: (backtestResult.metrics?.net_profit || backtestResult.metrics?.total_pnl || 0) >= 0 ? 'up' : 'down' },
              { label: 'Max DD', value: `${(backtestResult.metrics?.max_drawdown_pct || backtestResult.metrics?.max_dd || 0).toFixed(2)}%`, trend: 'down' },
              { label: 'Profit Factor', value: (backtestResult.metrics?.profit_factor || backtestResult.metrics?.pf || 0).toFixed(2) },
              { label: 'Total Trades', value: backtestResult.metrics?.total_trades || backtestResult.trades?.length || 0 },
              { label: 'Win Rate', value: `${(backtestResult.metrics?.win_rate || 0).toFixed(1)}%` },
              { label: 'Sharpe', value: (backtestResult.metrics?.sharpe_ratio || 0).toFixed(2) },
            ]} columns={6} />

            <div className="mt-4 flex gap-2">
              <button
                className="btn btn-primary flex-1 flex items-center justify-center gap-2"
                onClick={onRunSimulation}
                disabled={loading}
              >
                <Play className="w-4 h-4" />
                Run Prop Firm Simulation
              </button>
              <button
                className="btn btn-secondary flex items-center gap-2"
                onClick={() => {
                  const blob = new Blob([JSON.stringify(backtestResult, null, 2)], { type: 'application/json' })
                  const url = URL.createObjectURL(blob)
                  const a = document.createElement('a')
                  a.href = url
                  a.download = `${strategyName}_backtest_${new Date().toISOString().slice(0, 10)}.json`
                  a.click()
                  URL.revokeObjectURL(url)
                }}
              >
                <ArrowDown className="w-4 h-4" />
                Export JSON
              </button>
              <button
                className="btn btn-secondary flex items-center gap-2"
                onClick={reset}
              >
                <XCircle className="w-4 h-4" />
                New Backtest
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Run Button */}
      {!backtestResult && strategyFile && !isRunning && !error && (
        <button
          className="btn btn-primary w-full py-3 text-lg flex items-center justify-center gap-2"
          onClick={handleRunBacktest}
          disabled={loading}
        >
          <Play className="w-5 h-5" />
          Run Backtest on MT5
        </button>
      )}

      {/* Info */}
      <div className="bg-[var(--surface-1)] border border-[var(--grid)] rounded-lg p-4 text-sm">
        <div className="text-[var(--ink-secondary)] text-xs uppercase tracking-wider mb-2">How it works</div>
        <div className="space-y-1 text-[var(--ink-muted)]">
          <p>1. Upload your strategy file (<code className="font-mono px-1 bg-[var(--surface-0)]">.mq5</code>)</p>
          <p>2. Configure symbol, timeframe, date range & parameters</p>
          <p>3. Click "Run Backtest" - connects to MT5 MCP Server</p>
          <p>4. Results auto-load into Prop Firm Simulator with current firm settings</p>
          <p>5. Click "Run Prop Firm Simulation" to test against challenge rules</p>
        </div>
      </div>
    </div>
  )
}