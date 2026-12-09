// Bridge API Client - Communicates with NT8 and MT5 backends

import { BacktestConfig, BacktestResult } from '../types'

const API_BASE = 'http://localhost:8000'
const MT5_MCP_BASE = 'http://localhost:8080'

interface NT8BacktestRequest {
  strategy_name: string
  source_code: string
  symbol: string
  timeframe: string
  start_date: string
  end_date: string
  parameters: Record<string, any>
  commission: number
  slippage: number
}

interface MT5CompileRequest {
  code: string
  name: string
}


/**
 * Run NT8 backtest via backend API
 */
export async function runNT8Backtest(config: BacktestConfig, sourceCode: string): Promise<BacktestResult> {
  const request: NT8BacktestRequest = {
    strategy_name: config.parameters.strategy_name || 'CustomStrategy',
    source_code: sourceCode,
    symbol: config.symbol,
    timeframe: config.timeframe,
    start_date: config.startDate,
    end_date: config.endDate,
    parameters: config.parameters,
    commission: config.commission || 2.50,
    slippage: config.slippage || 1,
  }

  const response = await fetch(`${API_BASE}/api/nt8/backtest`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }))
    throw new Error(error.detail || `NT8 backtest failed: ${response.status}`)
  }

  const job = await response.json()

  // Poll for result
  return pollNT8Result(job.job_id)
}

/**
 * Poll NT8 for backtest result
 */
async function pollNT8Result(jobId: string, maxAttempts = 60): Promise<BacktestResult> {
  for (let attempt = 0; attempt < maxAttempts; attempt++) {
    await new Promise(resolve => setTimeout(resolve, 5000)) // Wait 5 seconds

    try {
      const response = await fetch(`${API_BASE}/api/nt8/result/${jobId}`)
      if (response.ok) {
        const result = await response.json()
        if (result.status === 'completed' || result.status === 'failed') {
          return normalizeNT8Result(result)
        }
      }
    } catch (e) {
      console.warn(`Poll attempt ${attempt + 1} failed:`, e)
    }
  }

  throw new Error('Timeout waiting for NT8 backtest result')
}

/**
 * Normalize NT8 result to BacktestResult format
 */
function normalizeNT8Result(result: any): BacktestResult {
  const trades = (result.trades || []).map((t: any) => ({
    entry_time: new Date(t.entry_time || t.EntryTime),
    exit_time: new Date(t.exit_time || t.ExitTime),
    symbol: t.symbol || t.Symbol,
    direction: (t.direction || t.Direction || 'long').toLowerCase() as 'long' | 'short',
    entry_price: t.entry_price || t.EntryPrice || 0,
    exit_price: t.exit_price || t.ExitPrice || 0,
    size: t.size || t.Quantity || t.Contracts || 1,
    pnl: t.pnl || t.NetProfit || t.Profit || 0,
    commission: t.commission || t.Commission || 0,
    swap: t.swap || t.Swap || 0,
  }))

  return {
    success: result.success !== false,
    metrics: result.metrics || {},
    equityCurve: result.equity_curve || result.equityCurve || [],
    trades,
    breaches: result.breaches || [],
    passed: result.passed || false,
    error: result.error,
    rawResult: result,
  }
}

/**
 * Compile MQL5 strategy via MT5 MCP server
 */
export async function compileMT5Strategy(code: string, name: string): Promise<{ success: boolean; error?: string; details?: any }> {
  const request: MT5CompileRequest = { code, name }

  try {
    const response = await fetch(`${MT5_MCP_BASE}/tools/mt5_compile`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
    })

    const result = await response.json()
    return result
  } catch (e) {
    return { success: false, error: `MT5 MCP server unreachable: ${e instanceof Error ? e.message : 'Unknown error'}` }
  }
}

/**
 * Run MT5 backtest via backend API (uses unified vectorized backtester)
 */
export async function runMT5Backtest(config: BacktestConfig, sourceCode: string): Promise<BacktestResult> {
  // First compile via MT5 MCP (uses metaeditor64.exe)
  const strategyName = config.parameters.strategy_name || 'CustomStrategy'
  const compileResult = await compileMT5Strategy(sourceCode, strategyName)

  if (!compileResult.success) {
    throw new Error(`MT5 compile failed: ${compileResult.error || compileResult.details?.join(', ')}`)
  }

  // Then run backtest via backend API (uses unified vectorized backtester)
  const request = {
    expert_name: strategyName,
    symbol: config.symbol,
    timeframe: config.timeframe,
    start_date: config.startDate.replace(/-/g, '.'),
    end_date: config.endDate.replace(/-/g, '.'),
    parameters: config.parameters,
    deposit: config.accountSize,
    leverage: config.leverage || 100,
  }

  const response = await fetch(`${API_BASE}/api/mt5/backtest`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })

  if (!response.ok) {
    const error = await response.json().catch(() => ({ error: 'Unknown error' }))
    throw new Error(error.error || `MT5 backtest failed: ${response.status}`)
  }

  const result = await response.json()

  if (!result.success) {
    throw new Error(result.error || 'MT5 backtest failed')
  }

  return normalizeMT5Result(result)
}

/**
 * Normalize MT5 result to BacktestResult format
 */
function normalizeMT5Result(result: any): BacktestResult {
  // MT5 returns trades in its format, convert to ParsedTrade
  const trades = (result.trades || []).map((t: any) => ({
    entry_time: new Date(t.entry_time || t.open_time || t.EntryTime),
    exit_time: new Date(t.exit_time || t.close_time || t.ExitTime),
    symbol: t.symbol || t.Symbol,
    direction: (t.direction || t.type || 'long').toLowerCase() as 'long' | 'short',
    entry_price: t.entry_price || t.open_price || t.OpenPrice || 0,
    exit_price: t.exit_price || t.close_price || t.ClosePrice || 0,
    size: t.size || t.volume || t.Volume || 1,
    pnl: t.pnl || t.profit || t.Profit || 0,
    commission: t.commission || t.Commission || 0,
    swap: t.swap || t.Swap || 0,
  }))

  const metrics = result.metrics || result.stats || {}

  return {
    success: true,
    metrics: {
      net_profit: metrics.net_profit || metrics.total_net_profit || 0,
      max_drawdown_pct: metrics.max_drawdown_pct || metrics.max_drawdown_percent || 0,
      profit_factor: metrics.profit_factor || metrics.profit_factor || 0,
      total_trades: metrics.total_trades || trades.length,
      win_rate: metrics.win_rate || metrics.win_percent || 0,
      sharpe_ratio: metrics.sharpe_ratio || metrics.sharpe || 0,
    },
    equityCurve: result.equity_curve || result.equityCurve || [],
    trades,
    breaches: [],
    passed: false, // Will be calculated by simulator
    rawResult: result,
  }
}

/**
 * Test NT8 bridge connection
 */
export async function testNT8Connection(): Promise<{ connected: boolean; status?: string }> {
  try {
    const response = await fetch(`${API_BASE}/health`)
    const data = await response.json()
    return { connected: data.status === 'ok', status: data.status }
  } catch {
    return { connected: false }
  }
}

/**
 * Test MT5 MCP connection
 */
export async function testMT5Connection(): Promise<{ connected: boolean; status?: string }> {
  try {
    const response = await fetch(`${MT5_MCP_BASE}/health`)
    const data = await response.json()
    return { connected: data.status === 'ok', status: data.bridge || data.status }
  } catch {
    return { connected: false }
  }
}

/**
 * Get available symbols for platform
 */
export function getPlatformSymbols(platform: 'NT8' | 'MT5'): string[] {
  if (platform === 'NT8') {
    return ['NQ', 'ES', 'YM', 'RTY', 'GC', 'SI', 'CL', 'ZB', 'ZN', '6E', '6J', '6A', '6B', '6C']
  }
  return ['EURUSD', 'GBPUSD', 'USDJPY', 'AUDUSD', 'NZDUSD', 'USDCAD', 'USDCHF', 'XAUUSD', 'US30', 'US100', 'US500', 'BTCUSD', 'ETHUSD']
}

/**
 * Get available timeframes for platform
 */
export function getPlatformTimeframes(platform: 'NT8' | 'MT5'): string[] {
  if (platform === 'NT8') {
    return ['Minute', 'Minute5', 'Minute15', 'Minute30', 'Hour', 'Hour4', 'Day', 'Week', 'Month']
  }
  return ['M1', 'M5', 'M15', 'M30', 'H1', 'H4', 'D1', 'W1', 'MN1']
}