// Breach Card - Status colors + icon + label (never color alone)
// Following dataviz skill: icon+label mandatory, distinct from series colors

import React from 'react'
import { AlertCircle, AlertTriangle, CheckCircle, Info } from 'lucide-react'
import { Breach, RuleSeverity } from '../../types'

interface BreachCardProps {
  breach: Breach
}

const severityConfig = {
  HARD_BREACH: {
    icon: AlertCircle,
    label: 'Hard Breach — Instant Fail',
    className: 'breach-card-critical',
    labelClass: 'breach-label-critical',
    iconColor: 'text-[var(--status-critical)]',
    borderColor: 'border-[var(--status-critical)]',
    bgColor: 'bg-[rgba(208,59,59,0.08)]',
  },
  SOFT_BREACH: {
    icon: AlertTriangle,
    label: 'Soft Breach — Affects Payout',
    className: 'breach-card-warning',
    labelClass: 'breach-label-warning',
    iconColor: 'text-[var(--status-warning)]',
    borderColor: 'border-[var(--status-warning)]',
    bgColor: 'bg-[rgba(250,178,25,0.08)]',
  },
  INFO: {
    icon: Info,
    label: 'Info',
    className: 'breach-card-info',
    labelClass: 'breach-label-info',
    iconColor: 'text-[var(--series-1)]',
    borderColor: 'border-[var(--series-1)]',
    bgColor: 'bg-[rgba(57,135,229,0.08)]',
  },
} as const satisfies Record<RuleSeverity, {
  icon: React.ComponentType<{ className?: string }>
  label: string
  className: string
  labelClass: string
  iconColor: string
  borderColor: string
  bgColor: string
}>

export function BreachCard({ breach }: BreachCardProps) {
  const config = severityConfig[breach.severity]
  const Icon = config.icon

  return (
    <div className={`breach-card ${config.className}`}>
      <div className="flex items-start gap-3">
        <Icon className={`w-5 h-5 flex-shrink-0 mt-0.5 ${config.iconColor}`} aria-hidden="true" />
        <div className="flex-1">
          <div className={`breach-label ${config.labelClass}`}>
            {breach.rule_type.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())}
          </div>
          <div className="breach-message">{breach.message}</div>
          {breach.day && (
            <div className="text-[var(--ink-secondary)] text-xs font-mono mt-1">
              Day: {breach.day.toLocaleDateString()}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

interface BreachListProps {
  breaches: Breach[]
}

export function BreachList({ breaches }: BreachListProps) {
  if (!breaches || breaches.length === 0) {
    return (
      <div className="bg-[var(--surface-1)] border border-[var(--status-good)] rounded-lg p-4 text-center">
        <CheckCircle className="w-6 h-6 text-[var(--status-good)] mx-auto mb-2" />
        <div className="font-semibold text-[var(--status-good)]">No rule breaches detected</div>
      </div>
    )
  }

  const hard = breaches.filter(b => b.severity === 'HARD_BREACH')
  const soft = breaches.filter(b => b.severity === 'SOFT_BREACH')
  const info = breaches.filter(b => b.severity === 'INFO')

  return (
    <div className="space-y-3">
      {hard.length > 0 && (
        <div className={severityConfig.HARD_BREACH.bgColor + ' border ' + severityConfig.HARD_BREACH.borderColor + ' rounded-lg p-3'}>
          <div className="flex items-center gap-2 mb-3">
            <AlertCircle className="w-5 h-5 text-[var(--status-critical)]" />
            <span className="font-bold text-[var(--status-critical)]">
              🔴 {hard.length} Hard Breach{hard.length > 1 ? 'es' : ''} — Instant Fail
            </span>
          </div>
          <div className="space-y-2">
            {hard.map((breach, i) => (
              <BreachCard key={i} breach={breach} />
            ))}
          </div>
        </div>
      )}

      {soft.length > 0 && (
        <div className={severityConfig.SOFT_BREACH.bgColor + ' border ' + severityConfig.SOFT_BREACH.borderColor + ' rounded-lg p-3'}>
          <div className="flex items-center gap-2 mb-3">
            <AlertTriangle className="w-5 h-5 text-[var(--status-warning)]" />
            <span className="font-bold text-[var(--status-warning)]">
              🟡 {soft.length} Soft Breach{soft.length > 1 ? 'es' : ''} — Affects Payout
            </span>
          </div>
          <div className="space-y-2">
            {soft.map((breach, i) => (
              <BreachCard key={i} breach={breach} />
            ))}
          </div>
        </div>
      )}

      {info.length > 0 && (
        <div className={severityConfig.INFO.bgColor + ' border ' + severityConfig.INFO.borderColor + ' rounded-lg p-3'}>
          <div className="flex items-center gap-2 mb-3">
            <Info className="w-5 h-5 text-[var(--series-1)]" />
            <span className="font-bold text-[var(--series-1)]">
              ℹ️ {info.length} Info
            </span>
          </div>
          <div className="space-y-2">
            {info.map((breach, i) => (
              <BreachCard key={i} breach={breach} />
            ))}
          </div>
        </div>
      )}
    </div>
  )
}