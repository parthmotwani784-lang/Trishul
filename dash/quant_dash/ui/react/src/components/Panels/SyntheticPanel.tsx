// Synthetic Test Panel - Generate test trades for strategy profiling

import { useState } from 'react'

interface SyntheticPanelProps {
  onRunTest: (profile: string, count: number) => void
  loading: boolean
}

const strategyProfiles = [
  {
    id: 'conservative',
    name: 'Conservative',
    icon: '🛡️',
    description: 'Low DD, steady returns',
    color: 'text-[var(--status-good)]',
    params: { winRate: 0.55, avgWin: 1.5, avgLoss: -1.0, tradesPerDay: 3 },
  },
  {
    id: 'moderate',
    name: 'Moderate',
    icon: '⚖️',
    description: 'Balanced risk/reward',
    color: 'text-[var(--series-1)]',
    params: { winRate: 0.5, avgWin: 2.0, avgLoss: -1.5, tradesPerDay: 5 },
  },
  {
    id: 'aggressive',
    name: 'Aggressive',
    icon: '🚀',
    description: 'Higher returns, higher DD',
    color: 'text-[var(--status-warning)]',
    params: { winRate: 0.45, avgWin: 3.0, avgLoss: -2.0, tradesPerDay: 8 },
  },
  {
    id: 'scalper',
    name: 'Scalper',
    icon: '⚡',
    description: 'Many small trades',
    color: 'text-[var(--series-4)]',
    params: { winRate: 0.52, avgWin: 0.5, avgLoss: -0.4, tradesPerDay: 20 },
  },
  {
    id: 'swing',
    name: 'Swing',
    icon: '📈',
    description: 'Fewer larger trades',
    color: 'text-[var(--series-3)]',
    params: { winRate: 0.48, avgWin: 4.0, avgLoss: -2.5, tradesPerDay: 2 },
  },
  {
    id: 'dd_heavy',
    name: 'DD Heavy',
    icon: '⚠️',
    description: 'Tests max DD limits (will likely fail)',
    color: 'text-[var(--status-critical)]',
    params: { winRate: 0.4, avgWin: 2.0, avgLoss: -3.0, tradesPerDay: 5 },
  },
] as const

export function SyntheticPanel({ onRunTest, loading }: SyntheticPanelProps) {
  const [selectedProfile, setSelectedProfile] = useState('conservative')
  const [tradeCount, setTradeCount] = useState(200)

  const profile = strategyProfiles.find(p => p.id === selectedProfile)!

  return (
    <div className="space-y-6">
      <div className="section-header">
        <span className="section-header-icon">🧪</span>
        <div>
          <div className="section-header-title">Synthetic Test</div>
          <div className="section-header-subtitle">Generate test trades for strategy profiling</div>
        </div>
      </div>

      {/* Profile Selection */}
      <div className="card">
        <div className="card-header">
          <div className="text-[var(--ink-secondary)] text-xs uppercase tracking-wider mb-2">Strategy Profile</div>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
            {strategyProfiles.map(p => (
              <button
                key={p.id}
                className={`p-3 rounded-lg border-2 transition-all text-left ${
                  selectedProfile === p.id
                    ? 'border-[var(--series-1)] bg-[rgba(57,135,229,0.1)]'
                    : 'border-[var(--grid)] hover:border-[var(--series-1)]'
                }`}
                onClick={() => setSelectedProfile(p.id)}
              >
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-xl">{p.icon}</span>
                  <span className={`font-medium ${p.color}`}>{p.name}</span>
                </div>
                <p className="text-[var(--ink-secondary)] text-sm">{p.description}</p>
              </button>
            ))}
          </div>
        </div>
        <div className="card-body">
          <div className="grid grid-cols-4 gap-4 text-sm">
            <div>
              <div className="text-[var(--ink-secondary)] text-xs uppercase tracking-wider">Win Rate</div>
              <div className="text-[var(--ink-primary)] font-mono font-semibold">
                {(profile.params.winRate * 100).toFixed(0)}%
              </div>
            </div>
            <div>
              <div className="text-[var(--ink-secondary)] text-xs uppercase tracking-wider">Avg Win</div>
              <div className="text-[var(--status-good)] font-mono font-semibold">
                {profile.params.avgWin.toFixed(1)}%
              </div>
            </div>
            <div>
              <div className="text-[var(--ink-secondary)] text-xs uppercase tracking-wider">Avg Loss</div>
              <div className="text-[var(--status-critical)] font-mono font-semibold">
                {profile.params.avgLoss.toFixed(1)}%
              </div>
            </div>
            <div>
              <div className="text-[var(--ink-secondary)] text-xs uppercase tracking-wider">Trades/Day</div>
              <div className="text-[var(--ink-primary)] font-mono font-semibold">
                {profile.params.tradesPerDay}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Trade Count */}
      <div className="card">
        <div className="card-header">
          <div className="text-[var(--ink-secondary)] text-xs uppercase tracking-wider mb-2">Number of Trades</div>
          <input
            type="range"
            min={50}
            max={1000}
            step={50}
            value={tradeCount}
            onChange={(e) => setTradeCount(Number(e.target.value))}
            className="w-full h-2 bg-[var(--surface-3)] rounded-lg appearance-none accent-[var(--series-1)]"
          />
          <div className="flex justify-between text-sm text-[var(--ink-secondary)] mt-2">
            <span>50</span>
            <span className="font-mono font-semibold text-[var(--ink-primary)]">{tradeCount}</span>
            <span>1000</span>
          </div>
        </div>
      </div>

      {/* Run Button */}
      <button
        className="btn btn-primary w-full py-3 text-lg"
        onClick={() => onRunTest(selectedProfile, tradeCount)}
        disabled={loading}
      >
        {loading ? (
          <span className="flex items-center justify-center gap-2">
            <svg className="animate-spin h-5 w-5" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
            </svg>
            Generating & testing...
          </span>
        ) : (
          '🧪 Generate & Test'
        )}
      </button>

      {/* Info */}
      <div className="bg-[var(--surface-1)] border border-[var(--grid)] rounded-lg p-4 text-sm">
        <div className="text-[var(--ink-secondary)] text-xs uppercase tracking-wider mb-2">Profile Descriptions</div>
        <div className="space-y-1 text-[var(--ink-muted)]">
          <p><strong>Conservative:</strong> Low drawdown, steady compounding. Good for funded accounts.</p>
          <p><strong>Moderate:</strong> Balanced approach. Typical prop firm challenge profile.</p>
          <p><strong>Aggressive:</strong> High risk/reward. Tests challenge limits.</p>
          <p><strong>Scalper:</strong> High frequency, small targets. Many trades per day.</p>
          <p><strong>Swing:</strong> Lower frequency, larger moves. Few trades per day.</p>
          <p><strong>DD Heavy:</strong> Intentionally pushes drawdown limits. Stress test.</p>
        </div>
      </div>
    </div>
  )
}