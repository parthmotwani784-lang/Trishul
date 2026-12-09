// RulesStatus Component - Shows firm rules update status in sidebar

import { useFirmRules, formatTimestamp, getRelativeTime } from '../../hooks/useFirmRules'
import { RefreshCw, Clock, AlertCircle, Loader2 } from 'lucide-react'

interface RulesStatusProps {
  pollInterval?: number
  compact?: boolean
}

export function RulesStatus({ pollInterval = 30000, compact = false }: RulesStatusProps) {
  const { status, lastChecked, error, refresh, isLoading } = useFirmRules(pollInterval)

  if (!status && isLoading) {
    return (
      <div className="card">
        <div className="card-body">
          <div className="flex items-center gap-2 text-[var(--ink-secondary)]">
            <Loader2 className="w-4 h-4 animate-spin text-[var(--neon-cyan)]" />
            <span className="text-sm font-mono">Loading rules status...</span>
          </div>
        </div>
      </div>
    )
  }

  if (!status) {
    return null
  }

  const isChanged = status.changed
  const hasWatcher = !!status.watcherLastRun

  if (compact) {
    return (
      <div className={`flex items-center gap-2 p-3 bg-[var(--surface-1)] border border-[var(--grid)] rounded-lg ${isChanged ? 'border-[var(--neon-orange)]' : 'border-[var(--neon-green)]'}`}>
        <div className={`w-2 h-2 rounded-full ${isChanged ? 'bg-[var(--neon-orange)] animate-pulse' : 'bg-[var(--neon-green)]'}`} />
        <span className="text-xs font-mono text-[var(--ink-secondary)]">
          Rules: {isChanged ? 'Updated!' : 'Current'}
        </span>
        {hasWatcher && (
          <span className="text-xs text-[var(--ink-muted)] font-mono">
            ({getRelativeTime(status.watcherLastRun)})
          </span>
        )}
      </div>
    )
  }

  return (
    <div className="card">
      <div className="card-header">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="text-lg">📋</span>
            <span className="font-mono text-sm">Firm Rules Status</span>
          </div>
          <span className={`badge ${isChanged ? 'badge-orange' : 'badge-green'}`}>
            v{status.version}
          </span>
        </div>
      </div>
      <div className="card-body space-y-3">
        {/* Status Indicator */}
        <div className="flex items-center gap-3 p-3 bg-[var(--surface-2)] rounded-lg border border-[var(--grid)]">
          <div className={`w-3 h-3 rounded-full ${isChanged ? 'bg-[var(--neon-orange)] animate-pulse' : 'bg-[var(--neon-green)]'}`} />
          <div className="flex-1 min-w-0">
            <p className={`text-sm font-mono ${isChanged ? 'text-[var(--neon-orange)]' : 'text-[var(--neon-green)]'}`}>
              {isChanged ? '⚠ Rules Updated' : '✓ Rules Current'}
            </p>
            <p className="text-xs text-[var(--ink-muted)] font-mono">
              {isChanged
                ? `Detected ${status.watcherChanges} change${status.watcherChanges !== 1 ? 's' : ''}`
                : 'No changes since last check'
              }
            </p>
          </div>
          {isChanged && (
            <span className="badge badge-orange text-xs animate-pulse">
              NEW
            </span>
          )}
        </div>

        {/* Timestamps */}
        <div className="space-y-2 text-xs">
          <div className="grid grid-cols-2 gap-2">
            <div className="flex justify-between">
              <span className="text-[var(--ink-secondary)]">YAML Modified</span>
              <span className="text-[var(--ink-primary)] font-mono text-right truncate max-w-[120px]">
                {formatTimestamp(status.yamlModified)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--ink-secondary)]">Last Checked</span>
              <span className="text-[var(--ink-muted)] font-mono text-right">
                {lastChecked ? lastChecked.toLocaleTimeString() : '—'}
              </span>
            </div>
          </div>

          {hasWatcher && (
            <div className="pt-2 border-t border-[var(--grid)] space-y-2">
              <div className="flex justify-between">
                <span className="text-[var(--ink-secondary)] flex items-center gap-1">
                  <Clock className="w-3 h-3" />
                  Watcher Last Run
                </span>
                <span className="text-[var(--neon-green)] font-mono text-right">
                  {formatTimestamp(status.watcherLastRun)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--ink-secondary)]">Changes Detected</span>
                <span className={`font-mono ${status.watcherChanges > 0 ? 'text-[var(--neon-orange)]' : 'text-[var(--neon-green)]'}`}>
                  {status.watcherChanges}
                </span>
              </div>
              {status.watcherFirmsChanged.length > 0 && (
                <div className="flex justify-between">
                  <span className="text-[var(--ink-secondary)]">Firms Changed</span>
                  <span className="text-[var(--ink-primary)] font-mono text-right truncate max-w-[120px]">
                    {status.watcherFirmsChanged.join(', ')}
                  </span>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Error Display */}
        {error && (
          <div className="p-3 bg-[rgba(255,51,102,0.1)] border border-[var(--neon-red)] rounded-lg">
            <div className="flex items-center gap-2 text-[var(--neon-red)] text-xs">
              <AlertCircle className="w-4 h-4" />
              <span className="font-mono">{error}</span>
            </div>
          </div>
        )}

        {/* Refresh Button */}
        <button
          className="btn btn-secondary w-full text-xs flex items-center justify-center gap-2"
          onClick={refresh}
          disabled={isLoading}
        >
          <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
          {isLoading ? 'Checking...' : 'Check Now'}
        </button>

        {/* Auto-refresh info */}
        <p className="text-xs text-[var(--ink-muted)] text-center">
          Auto-refresh every {pollInterval / 1000}s
        </p>
      </div>
    </div>
  )
}

// Inline version for sidebar integration
export function InlineRulesStatus() {
  const { status, lastChecked, refresh, isLoading } = useFirmRules(30000)

  if (!status) return null

  const isChanged = status.changed
  const hasWatcher = !!status.watcherLastRun

  return (
    <div className="expander">
      <div className="expander-summary flex items-center gap-2">
        <span className="text-[var(--neon-cyan)]">📋</span>
        <span className="font-mono text-sm flex-1 truncate">Firm Rules</span>
        <span className={`badge ${isChanged ? 'badge-orange' : 'badge-green'} text-xs`}>
          v{status.version}
        </span>
      </div>
      <div className="expander-content space-y-2 text-xs">
        <div className="flex items-center gap-2 p-2 bg-[var(--surface-2)] rounded border border-[var(--grid)]">
          <div className={`w-2 h-2 rounded-full ${isChanged ? 'bg-[var(--neon-orange)] animate-pulse' : 'bg-[var(--neon-green)]'}`} />
          <span className={`font-mono ${isChanged ? 'text-[var(--neon-orange)]' : 'text-[var(--neon-green)]'}`}>
            {isChanged ? 'Updated' : 'Current'}
          </span>
          {hasWatcher && (
            <span className="text-[var(--ink-muted)] font-mono">
              ({getRelativeTime(status.watcherLastRun)})
            </span>
          )}
        </div>

        <div className="grid grid-cols-2 gap-2 text-[var(--ink-secondary)]">
          <div>
            <div className="text-[var(--ink-muted)]">YAML Modified</div>
            <div className="font-mono text-[var(--ink-primary)]">{formatTimestamp(status.yamlModified)}</div>
          </div>
          <div>
            <div className="text-[var(--ink-muted)]">Last Checked</div>
            <div className="font-mono text-[var(--ink-primary)]">{lastChecked?.toLocaleTimeString() || '—'}</div>
          </div>
        </div>

        {hasWatcher && (
          <div className="pt-2 border-t border-[var(--grid)] space-y-1">
            <div className="flex justify-between">
              <span className="text-[var(--ink-muted)]">Watcher Run</span>
              <span className="text-[var(--neon-green)] font-mono">{getRelativeTime(status.watcherLastRun)} ago</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--ink-muted)]">Changes</span>
              <span className={`font-mono ${status.watcherChanges > 0 ? 'text-[var(--neon-orange)]' : 'text-[var(--neon-green)]'}`}>
                {status.watcherChanges}
              </span>
            </div>
          </div>
        )}

        <button
          className="btn btn-secondary text-xs w-full mt-2 flex items-center justify-center gap-1"
          onClick={refresh}
          disabled={isLoading}
        >
          <RefreshCw className={`w-3 h-3 ${isLoading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>
    </div>
  )
}