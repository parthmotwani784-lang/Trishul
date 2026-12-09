// Sidebar Panel - Firm selection, account config
// Visual redesign only. Existing values, effects and callbacks are preserved.

import { useMemo, useEffect, useState } from 'react'
import { Building2, ChevronDown, CircleDollarSign, ShieldCheck, SlidersHorizontal, Sparkles, Filter, Brain } from 'lucide-react'
import { useFirmRules } from '../../hooks/useFirmRules'
import { CoinflipMetrics } from '../UI/StatusBadge'
import { InlineRulesStatus } from '../UI/RulesStatus'

// Monte Carlo method options matching backend
const MC_METHODS = [
  { value: 'start_date_replay', label: 'Start-Date Replay (BuildAlpha)', description: 'Preserves temporal trade structure — most realistic' },
  { value: 'block_bootstrap', label: 'Block Bootstrap', description: 'Preserves local autocorrelation with configurable blocks' },
  { value: 'regime_aware', label: 'Regime-Aware', description: 'Separates trades by volatility regime before sampling' },
  { value: 'shuffle', label: 'Full Shuffle', description: 'Randomly permutes all trades (destroys time structure)' },
  { value: 'parametric', label: 'Parametric (Normal)', description: 'Samples from fitted normal distribution' },
] as const

type McMethod = typeof MC_METHODS[number]['value']

interface SidebarProps {
  selectedFirm: string
  setSelectedFirm: (firm: string) => void
  selectedProgram: string
  setSelectedProgram: (program: string) => void
  accountSize: number
  setAccountSize: (size: number) => void
  rulesLastUpdated?: string
  mcMethod?: McMethod
  setMcMethod?: (method: McMethod) => void
}

export function Sidebar({ selectedFirm, setSelectedFirm, selectedProgram, setSelectedProgram, accountSize, setAccountSize, rulesLastUpdated, mcMethod = 'start_date_replay', setMcMethod }: SidebarProps) {
  const { firms: firmsData, isLoading } = useFirmRules()
  const [accountType, setAccountType] = useState('2-Step Challenge')
  const accountTypes = ['Instant Funding', '1-Step Challenge', '2-Step Challenge', '3-Step Challenge', 'Bootcamp / Evaluation']

  const allPrograms = useMemo(() => {
    const firm = firmsData.find(f => f.name === selectedFirm)
    return firm?.programs || []
  }, [firmsData, selectedFirm])

  // Filter programs by selected account type
  const filteredPrograms = useMemo(() => {
    return allPrograms.filter(program => program.account_type === accountType)
  }, [allPrograms, accountType])

  // If no programs match the account type, fall back to all programs
  const programs = filteredPrograms.length > 0 ? filteredPrograms : allPrograms

  const selectedProgramData = programs.find(p => p.name === selectedProgram)
  const coinFlip = selectedProgramData ? {
    pass_rate: (selectedProgramData.phase_1.max_dd_pct / (selectedProgramData.phase_1.target_pct + selectedProgramData.phase_1.max_dd_pct)) * 100,
    ev_multiple: (selectedProgramData.phase_1.max_dd_pct / (selectedProgramData.phase_1.target_pct + selectedProgramData.phase_1.max_dd_pct)) * (selectedProgramData.funded.profit_split / 100) * selectedProgramData.phase_1.max_dd_pct / selectedProgramData.fee * 100
  } : null
  const effectiveProgram = programs.find(p => p.name === selectedProgram) ? selectedProgram : programs[0]?.name || ''

  // Reset program selection when account type changes or firm changes
  useEffect(() => {
    if (programs.length > 0 && !programs.find(p => p.name === selectedProgram)) {
      setSelectedProgram(programs[0].name)
    }
  }, [programs, selectedProgram, setSelectedProgram])

  useEffect(() => {
    const program = programs.find(p => p.name === effectiveProgram)
    if (program && program.account_size !== accountSize) setAccountSize(program.account_size)
  }, [selectedFirm, effectiveProgram, accountSize, setAccountSize, programs])

  return (
    <aside className="app-sidebar">
      <div className="sidebar-topline"><div className="sidebar-section-icon"><SlidersHorizontal size={17} /></div><div><p className="sidebar-kicker">CONTROL CENTER</p><h2>Configuration</h2></div><span className="sidebar-collapse-mark"><ChevronDown size={15} /></span></div>

      <div className="sidebar-group">
        <div className="sidebar-group-heading"><Building2 size={14} /><span>CHALLENGE SETUP</span></div>
        <div className="sidebar-field">
          <label htmlFor="firm-select">Prop firm</label>
          <select id="firm-select" className="select w-full" value={selectedFirm} onChange={e => setSelectedFirm(e.target.value)} disabled={isLoading || firmsData.length === 0}>
            {firmsData.map(firm => <option key={firm.name} value={firm.name}>{firm.name}</option>)}
            {isLoading && <option value="" disabled>Loading firms...</option>}
            {firmsData.length === 0 && !isLoading && <option value="" disabled>No firms available</option>}
          </select>
        </div>
        <div className="sidebar-field">
          <label htmlFor="account-type-select">Account type</label>
          <div className="input-with-icon">
            <Filter size={16} />
            <select
              id="account-type-select"
              className="select w-full"
              value={accountType}
              onChange={e => setAccountType(e.target.value)}
            >
              {accountTypes.map(type => <option key={type} value={type}>{type}</option>)}
            </select>
          </div>
          <p className="field-hint">Filters programs by account type</p>
          {filteredPrograms.length === 0 && allPrograms.length > 0 && (
            <div className="account-type-warning" style={{ marginTop: '8px', padding: '8px 12px', background: 'rgba(208,59,59,0.12)', border: '1px solid var(--status-critical)', borderRadius: '6px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'var(--status-critical)' }}>
                <span style={{ fontSize: '14px' }}>⚠</span>
                <div>
                  <strong>No programs match "{accountType}"</strong>
                  <p style={{ fontSize: '12px', marginTop: '2px', opacity: 0.8 }}>
                    This firm has {allPrograms.length} program(s) but none are "{accountType}".
                    Available types: {Array.from(new Set(allPrograms.map(p => p.account_type))).join(', ')}.
                  </p>
                </div>
              </div>
            </div>
          )}
        </div>
        <div className="sidebar-field">
          <label htmlFor="program-select">Configured challenge program {filteredPrograms.length !== allPrograms.length && <span className="filter-badge">({filteredPrograms.length}/{allPrograms.length})</span>}</label>
          <select id="program-select" className="select w-full" value={effectiveProgram} onChange={e => setSelectedProgram(e.target.value)} disabled={programs.length === 0}>
            {programs.map(program => <option key={program.name} value={program.name}>{program.name} (${program.fee}) — ${program.account_size.toLocaleString()}</option>)}
          </select>
          {filteredPrograms.length === 0 && allPrograms.length > 0 && (
            <div className="account-type-warning" style={{ marginTop: '8px', padding: '8px 12px', background: 'rgba(208,59,59,0.12)', border: '1px solid var(--status-critical)', borderRadius: '6px' }}>
              <div style={{ display: 'flex', alignItems: 'flex-start', gap: '8px', color: 'var(--status-critical)' }}>
                <span style={{ fontSize: '14px', marginTop: '2px' }}>⚠</span>
                <div>
                  <strong>Fallback: Showing all {allPrograms.length} program(s)</strong>
                  <p style={{ fontSize: '12px', marginTop: '2px', opacity: 0.8 }}>
                    Selected account type "{accountType}" has no matching programs.
                    Available types for {selectedFirm}: {Array.from(new Set(allPrograms.map(p => p.account_type))).join(', ')}.
                  </p>
                </div>
              </div>
            </div>
          )}
        </div>
        <div className="sidebar-field">
          <label htmlFor="account-size">Account size</label>
          <div className="input-with-icon"><CircleDollarSign size={16} /><input id="account-size" type="number" className="input w-full" value={selectedProgramData?.account_size || accountSize} onChange={e => setAccountSize(Number(e.target.value))} min={1000} step={1000} readOnly title="Auto-filled from selected program config" /></div>
          <p className="field-hint">Auto-filled from selected program</p>
        </div>
      </div>

      {/* Monte Carlo Method Selector */}
      <div className="sidebar-group">
        <div className="sidebar-group-heading"><Brain size={14} /><span>MONTE CARLO ENGINE</span></div>
        <div className="sidebar-field">
          <label htmlFor="mc-method-select">Simulation method</label>
          <select
            id="mc-method-select"
            className="select w-full"
            value={mcMethod}
            onChange={e => setMcMethod?.(e.target.value as McMethod)}
          >
            {MC_METHODS.map(method => (
              <option key={method.value} value={method.value}>
                {method.label}
              </option>
            ))}
          </select>
          <p className="field-hint">
            {MC_METHODS.find(m => m.value === mcMethod)?.description || 'Select a Monte Carlo method'}
          </p>
        </div>
      </div>

      {selectedProgramData && (
        <div className="sidebar-rules-card">
          <div className="rules-card-heading"><div className="rules-card-icon"><ShieldCheck size={16} /></div><div><p>RULEBOOK</p><h3>Firm rules</h3></div><span className="rules-card-program">{selectedProgramData.name}</span></div>
          {rulesLastUpdated && <div className="rules-refresh"><span className="live-dot" /><span>Rules synced {new Date(rulesLastUpdated).toLocaleString()}</span></div>}
          <div className="rules-metric-list">
            <div><span>Challenge fee</span><strong>${selectedProgramData.fee}</strong></div>
            <div><span>Profit target</span><strong className="metric-cyan">{selectedProgramData.phase_1.target_pct}%</strong></div>
            <div><span>Maximum drawdown</span><strong>{selectedProgramData.phase_1.max_dd_pct}%</strong></div>
            <div><span>Daily drawdown</span><strong>{selectedProgramData.phase_1.daily_dd_pct}%</strong></div>
            <div><span>Minimum days</span><strong>{selectedProgramData.phase_1.min_days}</strong></div>
            <div><span>Profit split</span><strong className="metric-green">{selectedProgramData.funded.profit_split}%</strong></div>
          </div>
          {selectedProgramData.phase_2.target_pct > 0 && <div className="rules-subsection"><p>PHASE 2</p><div className="rules-metric-list compact"><div><span>Target</span><strong>{selectedProgramData.phase_2.target_pct}%</strong></div><div><span>Max DD</span><strong>{selectedProgramData.phase_2.max_dd_pct}%</strong></div><div><span>Daily DD</span><strong>{selectedProgramData.phase_2.daily_dd_pct}%</strong></div><div><span>Minimum days</span><strong>{selectedProgramData.phase_2.min_days}</strong></div></div></div>}
          <div className="rules-subsection"><p>FUNDED ACCOUNT</p><div className="rules-metric-list compact"><div><span>Max DD</span><strong>{selectedProgramData.funded.max_dd_pct}%</strong></div><div><span>Daily DD</span><strong>{selectedProgramData.funded.daily_dd_pct}%</strong></div><div><span>Consistency</span><strong>{selectedProgramData.funded.consistency_rule || 'None'}</strong></div><div><span>Payout cycle</span><strong>{selectedProgramData.funded.payout_frequency}</strong></div></div></div>
        </div>
      )}

      {coinFlip && <div className="sidebar-baseline"><div className="baseline-heading"><Sparkles size={14} /><span>RANDOM-ENTRY BASELINE</span></div><CoinflipMetrics passRate={coinFlip.pass_rate} evMultiple={coinFlip.ev_multiple} /></div>}

      <div className="sidebar-rules-status"><InlineRulesStatus /></div>
      <div className="sidebar-footnote"><span className="live-dot" /> CONFIGURATION ACTIVE</div>
    </aside>
  )
}
