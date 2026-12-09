// Core types for Trishul Trading Dashboard

export interface TradeDistributionResponse {
  win_loss_histogram: {
    wins: { bins: number[]; bin_edges: number[]; count: number; mean: number; std: number; max: number }
    losses: { bins: number[]; bin_edges: number[]; count: number; mean: number; std: number; min: number }
    total_trades: number
    win_rate: number
    profit_factor: number
  }
  mfe_mae_scatter: Array<{ mfe: number; mae: number; pnl: number }>
  daily_pnl_distribution: {
    values: number[]
    dates: string[]
    bins: number[]
    bin_edges: number[]
    mean: number
    std: number
    min: number
    max: number
    median: number
    positive_days: number
    negative_days: number
    flat_days: number
  }
  trade_stats: {
    total: number
    wins: number
    losses: number
    avg_win: number
    avg_loss: number
    largest_win: number
    largest_loss: number
    win_rate: number
    profit_factor: number
    avg_trade: number
    expectancy: number
  }
}

export interface EquityCurvePercentiles {
  p5: number
  p25: number
  p50: number
  p75: number
  p95: number
  min: number
  max: number
  equity_curve: number[]
}

export interface Trade {
  entry_time: Date
  exit_time: Date
  symbol: string
  direction: 'long' | 'short'
  entry_price: number
  exit_price: number
  size: number
  pnl: number
  commission: number
  swap: number
}

export interface ParsedTrade {
  entry_time: Date
  exit_time: Date
  symbol: string
  direction: 'long' | 'short'
  entry_price: number
  exit_price: number
  size: number
  pnl: number
  commission: number
  swap: number
}

export interface DailyStat {
  date: Date
  starting_equity: number
  ending_equity: number
  daily_pnl: number
  daily_pnl_pct: number
  max_drawdown_pct: number
  trades_count: number
  breaches: Breach[]
}

export interface Breach {
  rule_type: RuleType
  severity: RuleSeverity
  message: string
  day?: Date
  value: number
  limit: number
}

export type RuleType =
  | 'max_drawdown'
  | 'daily_drawdown'
  | 'profit_target'
  | 'min_trading_days'
  | 'consistency'
  | 'max_positions'
  | 'news_filter'
  | 'weekend_hold'

export type RuleSeverity = 'HARD_BREACH' | 'SOFT_BREACH' | 'INFO'

export interface SimulationResult {
  passed: boolean
  final_equity: number
  total_pnl: number
  total_pnl_pct: number
  max_drawdown: number
  max_drawdown_pct: number
  trading_days: number
  days_to_target: number | null
  total_trades: number
  payout_estimate: number
  consistency_pct: number | null
  daily_stats: DailyStat[]
  breaches: Breach[]
  phase: Phase
  firm: string
  account_size: number
  equity_curve_percentiles?: EquityCurvePercentiles
}

export type Phase = 'PHASE_1' | 'PHASE_2' | 'FUNDED'

export interface FirmConfig {
  name: string
  programs: FirmProgram[]
}

export type AccountType = 'Instant Funding' | '1-Step Challenge' | '2-Step Challenge' | '3-Step Challenge' | 'Bootcamp / Evaluation'

export interface FirmProgram {
  name: string
  fee: number
  account_size: number
  account_type: AccountType
  phase_1: PhaseConfig
  phase_2: PhaseConfig
  funded: FundedConfig
  restrictions: RestrictionsConfig
}

export interface PhaseConfig {
  target_pct: number
  max_dd_pct: number
  daily_dd_pct: number
  min_days: number
}

export interface FundedConfig {
  profit_split: number
  max_dd_pct: number
  daily_dd_pct: number
  consistency_rule: string | null
  scaling_plan: boolean
  max_allocation: number
  payout_frequency: string
  activation_fee: number
}

export interface RestrictionsConfig {
  allow_bots: boolean
  allow_ea: boolean
  max_positions: number
  news_filter: boolean
  weekend_hold: boolean
}

export interface CoinFlipMetrics {
  pass_rate: number
  ev_multiple: number
}

export interface StrategyProfile {
  id: string
  name: string
  type: 'conservative' | 'moderate' | 'aggressive' | 'scalper' | 'swing' | 'dd_heavy'
  description: string
}

export interface UploadState {
  file: File | null
  trades: ParsedTrade[]
  error: string | null
  loading: boolean
}

export interface SimulationState {
  result: SimulationResult | null
  loading: boolean
  error: string | null
}

export interface SidebarState {
  selectedFirm: string
  selectedProgram: string
  accountSize: number
  phase: Phase
}

export type TabType = 'upload' | 'synthetic' | 'strategy' | 'results'

export interface Toast {
  id: string
  type: 'success' | 'error' | 'info'
  message: string
}

// Strategy Uploader Types
export type Platform = 'MT5' | 'NT8'

export interface StrategyFile {
  file: File
  platform: Platform
  content: string
  name: string
}

export interface BacktestConfig {
  platform: Platform
  symbol: string
  timeframe: string
  startDate: string
  endDate: string
  parameters: Record<string, any>
  accountSize: number
  commission?: number
  slippage?: number
  leverage?: number
  deposit?: number
}

export interface BacktestJob {
  id: string
  status: 'pending' | 'compiling' | 'running' | 'completed' | 'failed'
  progress: number
  stage: 'idle' | 'uploading' | 'compiling' | 'backtesting' | 'parsing' | 'done'
  message: string
  result?: BacktestResult
  error?: string
}

export interface BacktestResult {
  success: boolean
  metrics: Record<string, number>
  equityCurve: number[]
  trades: ParsedTrade[]
  breaches: Breach[]
  passed: boolean
  error?: string
  rawResult?: any
}