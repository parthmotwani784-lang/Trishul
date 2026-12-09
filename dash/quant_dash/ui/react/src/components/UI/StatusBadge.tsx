// Status Badge - Icon + label, never color alone
// Following dataviz skill: status colors reserved, icon+label mandatory

import { CheckCircle, XCircle } from 'lucide-react'

interface StatusBadgeProps {
  passed: boolean
  className?: string
}

export function StatusBadge({ passed, className = '' }: StatusBadgeProps) {
  return (
    <div className={`status-badge ${passed ? 'status-badge-pass' : 'status-badge-fail'} ${className}`}>
      {passed ? (
        <>
          <CheckCircle className="w-5 h-5" aria-hidden="true" />
          <span>CHALLENGE PASSED</span>
        </>
      ) : (
        <>
          <XCircle className="w-5 h-5" aria-hidden="true" />
          <span>CHALLENGE FAILED</span>
        </>
      )}
    </div>
  )
}

// Phase progress indicator
interface PhaseProgressProps {
  currentPhase: 'PHASE_1' | 'PHASE_2' | 'FUNDED'
  completedPhases: ('PHASE_1' | 'PHASE_2')[]
  className?: string
}

export function PhaseProgress({ currentPhase, completedPhases, className = '' }: PhaseProgressProps) {
  const phases = [
    { id: 'PHASE_1', label: 'Phase 1', desc: 'Evaluation' },
    { id: 'PHASE_2', label: 'Phase 2', desc: 'Verification' },
    { id: 'FUNDED', label: 'Funded', desc: 'Live Trading' },
  ]

  return (
    <div className={`space-y-2 ${className}`}>
      {phases.map((phase, index) => {
        const isDone = completedPhases.includes(phase.id as any)
        const isActive = phase.id === currentPhase && !isDone

        return (
          <div className={`progress-step ${isDone ? 'progress-step-done' : ''} ${isActive ? 'progress-step-active' : ''}`}>
            <div className="progress-step-num">
              {isDone ? (
                <CheckCircle className="w-4 h-4" />
              ) : (
                <span>{index + 1}</span>
              )}
            </div>
            <div className="flex-1">
              <div className="progress-step-label">{phase.label}</div>
              <div className="progress-step-desc">{phase.desc}</div>
            </div>
            {isActive && (
              <span className="text-xs text-[var(--series-1)] font-mono">ACTIVE</span>
            )}
          </div>
        )
      })}
    </div>
  )
}

// Coinflip metrics row
interface CoinflipMetricsProps {
  passRate: number
  evMultiple: number
}

export function CoinflipMetrics({ passRate, evMultiple }: CoinflipMetricsProps) {
  return (
    <div className="coinflip-row">
      <div className="coinflip-item">
        <div className="coinflip-label">Coin-Flip Pass Rate</div>
        <div className="coinflip-value">{passRate.toFixed(1)}%</div>
      </div>
      <div className="coinflip-item">
        <div className="coinflip-label">EV Multiple (Zero Edge)</div>
        <div className="coinflip-value">{evMultiple.toFixed(1)}×</div>
      </div>
    </div>
  )
}