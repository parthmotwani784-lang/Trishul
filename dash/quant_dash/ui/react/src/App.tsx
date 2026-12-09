// Main App Component - Trishul Trading Dashboard
// Frontend-only layout refresh. Simulation hooks, state, callbacks and data flow are preserved.

import { useState, useCallback, useEffect } from 'react'
import {
  Activity, BarChart3, CheckCircle2, FileUp, FlaskConical,
  Layers3, Rocket, ShieldCheck, Target, TrendingUp, LayoutGrid,
} from 'lucide-react'
import { Sidebar } from './components/Panels/Sidebar'
import { UploadPanel } from './components/Panels/UploadPanel'
import { SyntheticPanel } from './components/Panels/SyntheticPanel'
import { StrategyUploaderPanel } from './components/Panels/StrategyUploaderPanel'
import { ResultsPanel } from './components/Panels/ResultsPanel'
import { FirmComparisonPanel } from './components/Panels/FirmComparisonPanel'
import { useSimulation } from './hooks/useSimulation'
import { Phase } from './types'
import { Tab, TabList, TabPanel, TabPanels, Tabs } from './components/UI/Tabs'
import { ToastContainer } from './components/UI/Toast'

// Default phase for simulation (Phase 1 rules applied)
const DEFAULT_PHASE: Phase = 'PHASE_1'

function TrishulMark({ className = 'h-9 w-9' }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 48 56" role="img" aria-label="Shiva trishul" xmlns="http://www.w3.org/2000/svg">
      <path d="M24 53V18" stroke="#22D3EE" strokeWidth="3.2" strokeLinecap="round" />
      <path d="M24 18C18 18 14 13 14 6C19 8 22 12 24 18Z" fill="#22D3EE" />
      <path d="M24 18C30 18 34 13 34 6C29 8 26 12 24 18Z" fill="#22D3EE" />
      <path d="M24 18V3" stroke="#22D3EE" strokeWidth="3.2" strokeLinecap="round" />
      <path d="M12 10C12 17 16 22 24 24C32 22 36 17 36 10" fill="none" stroke="#A78BFA" strokeWidth="2.5" strokeLinecap="round" />
      <path d="M17 34H31M19 40H29" stroke="#A78BFA" strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="24" cy="27" r="3" fill="#F59E0B" />
    </svg>
  )
}

function Header() {
  return (
    <header className="app-header">
      <div className="header-brand">
        <div className="brand-mark-wrap"><TrishulMark /></div>
        <div className="min-w-0">
          <h1 className="brand-title">TRISHUL</h1>
          <p className="brand-subtitle">PROP FIRM SIMULATOR <span className="brand-dot">/</span> STRATEGY VALIDATION</p>
        </div>
      </div>
      <div className="header-meta">
        <span className="version-chip">V1.0.0</span>
        <span className="header-divider" />
        <span className="live-indicator"><span className="live-dot" /> NIGHT MODE</span>
      </div>
    </header>
  )
}

function MainContent() {
  const {
    trades, result, loading, error, toasts, setTrades,
    runSimulation, runSyntheticTest, removeToast,
    firms: firmsData, firmsLoading,
  } = useSimulation()

  const [selectedFirm, setSelectedFirm] = useState('FTMO')
  const [selectedProgram, setSelectedProgram] = useState('100K 2-Step')
  const [accountSize, setAccountSize] = useState(100000)
  const [activeTab, setActiveTab] = useState<string>('upload')
  const [rulesLastUpdated, setRulesLastUpdated] = useState<string>('')
  const [mcMethod, setMcMethod] = useState<'start_date_replay' | 'block_bootstrap' | 'regime_aware' | 'shuffle' | 'parametric'>('start_date_replay')

  // Update selectedProgram when selectedFirm changes
  useEffect(() => {
    if (!firmsLoading && firmsData.length > 0) {
      const firm = firmsData.find(f => f.name === selectedFirm)
      if (firm && firm.programs.length > 0) {
        setSelectedProgram(firm.programs[0].name)
      }
    }
  }, [selectedFirm, firmsData, firmsLoading])

  // Set initial firm if not loaded yet
  useEffect(() => {
    if (!firmsLoading && firmsData.length > 0 && !firmsData.find(f => f.name === selectedFirm)) {
      setSelectedFirm(firmsData[0].name)
    }
  }, [firmsData, firmsLoading, selectedFirm])

  useEffect(() => {
    const fetchRulesTimestamp = async () => {
      try {
        const res = await fetch('http://localhost:8000/api/rules/timestamp')
        if (res.ok) {
          const data = await res.json()
          setRulesLastUpdated(data.yaml_modified)
        }
      } catch {
        setRulesLastUpdated(new Date().toISOString())
      }
    }
    fetchRulesTimestamp()
    const interval = setInterval(fetchRulesTimestamp, 60000)
    return () => clearInterval(interval)
  }, [])

  const handleRunSimulation = useCallback(() => {
    runSimulation(selectedFirm, selectedProgram, accountSize, DEFAULT_PHASE, mcMethod)
    setActiveTab('results')
  }, [runSimulation, selectedFirm, selectedProgram, accountSize, mcMethod])

  const handleSyntheticTest = useCallback((profile: string, count: number) => {
    runSyntheticTest(profile, count, selectedFirm, selectedProgram, accountSize, DEFAULT_PHASE, mcMethod)
    setActiveTab('results')
  }, [runSyntheticTest, selectedFirm, selectedProgram, accountSize, mcMethod])

  const handleUploadTrades = useCallback((loadedTrades: any[]) => setTrades(loadedTrades), [setTrades])

  const handleStrategyUploadSimulation = useCallback(() => {
    runSimulation(selectedFirm, selectedProgram, accountSize, DEFAULT_PHASE, mcMethod)
    setActiveTab('results')
  }, [runSimulation, selectedFirm, selectedProgram, accountSize, mcMethod])

  const handleExport = useCallback(() => {
    if (!result) return
    const report = {
      firm: result.firm, phase: result.phase, account_size: result.account_size,
      passed: result.passed, final_equity: result.final_equity,
      total_return_pct: result.total_pnl_pct, max_dd_pct: result.max_drawdown_pct,
      trading_days: result.trading_days, days_to_target: result.days_to_target,
      payout_estimate: result.payout_estimate, consistency_pct: result.consistency_pct,
      breaches: result.breaches.map(b => ({
        rule: b.rule_type, severity: b.severity, message: b.message,
        day: b.day?.toISOString() || null, value: b.value, limit: b.limit,
      })),
      timestamp: new Date().toISOString(),
    }
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `trishul_sim_${result.firm}_${new Date().toISOString().slice(0, 19).replace(/:/g, '-')}.json`
    a.click()
    URL.revokeObjectURL(url)
  }, [result])

  const tabMetaMap: Record<string, { title: string; subtitle: string }> = {
    upload: { title: 'Trade data workspace', subtitle: 'Import historical trades and validate them against the selected firm rules.' },
    strategy: { title: 'Strategy backtest', subtitle: 'Upload a strategy file and configure its backtest environment.' },
    synthetic: { title: 'Synthetic test lab', subtitle: 'Generate controlled trade samples to stress-test challenge constraints.' },
    results: { title: 'Simulation report', subtitle: 'Review performance, drawdown, challenge progress and rule breaches.' },
    compare: { title: 'Firm comparison', subtitle: 'Side-by-side comparison of all prop firms for your trade data.' },
  }
  const tabMeta = tabMetaMap[activeTab] || { title: 'Trading workspace', subtitle: 'Validate trading performance against prop firm constraints.' }

  return (
    <div className="app-layout">
      <Header />
      <div className="app-shell">
        <Sidebar
          selectedFirm={selectedFirm}
          setSelectedFirm={setSelectedFirm}
          selectedProgram={selectedProgram}
          setSelectedProgram={setSelectedProgram}
          accountSize={accountSize}
          setAccountSize={setAccountSize}
          rulesLastUpdated={rulesLastUpdated}
          mcMethod={mcMethod}
          setMcMethod={setMcMethod}
        />

        <main className="app-main">
          <div className="app-content">
            <section className="welcome-row">
              <div>
                <div className="eyebrow"><Activity size={14} /> SIMULATION WORKSPACE</div>
                <h2 className="welcome-title">Trading intelligence, <span>without guesswork.</span></h2>
                <p className="welcome-copy">Test your edge. Understand your risk. Respect the rules.</p>
              </div>
              <div className="workspace-status"><span className="live-dot" /> SYSTEM READY</div>
            </section>

            <section className="overview-grid" aria-label="Workspace overview">
              <div className="overview-card">
                <div className="overview-icon cyan"><Layers3 size={18} /></div>
                <div><p className="overview-label">SELECTED FIRM</p><p className="overview-value">{selectedFirm}</p><p className="overview-note">{selectedProgram}</p></div>
              </div>
              <div className="overview-card">
                <div className="overview-icon violet"><ShieldCheck size={18} /></div>
                <div><p className="overview-label">SIMULATION MODE</p><p className="overview-value">Phase 1 Rules</p><p className="overview-note">Phase 1 rules applied</p></div>
              </div>
              <div className="overview-card">
                <div className="overview-icon green"><FileUp size={18} /></div>
                <div><p className="overview-label">LOADED TRADES</p><p className="overview-value">{trades.length.toLocaleString()}</p><p className="overview-note">{trades.length ? 'Trade data available' : 'Waiting for trade data'}</p></div>
              </div>
              <div className="overview-card">
                <div className="overview-icon amber"><Target size={18} /></div>
                <div><p className="overview-label">ACCOUNT SIZE</p><p className="overview-value">${accountSize.toLocaleString()}</p><p className="overview-note">Configured account balance</p></div>
              </div>
            </section>

            <section className="workspace-section">
              <div className="workspace-heading">
                <div>
                  <h3>{tabMeta.title}</h3>
                  <p>{tabMeta.subtitle}</p>
                </div>
                <div className="workspace-firm-chip"><span className="chip-dot" /> {selectedFirm} <span className="chip-separator">/</span> {selectedProgram}</div>
              </div>

              <Tabs value={activeTab} onChange={setActiveTab}>
                <TabList className="workspace-tabs">
                  <Tab value="upload"><FileUp size={16} /> <span>Upload trades</span></Tab>
                  <Tab value="strategy"><Rocket size={16} /> <span>Strategy uploader</span></Tab>
                  <Tab value="synthetic"><FlaskConical size={16} /> <span>Synthetic test</span></Tab>
                  <Tab value="results"><BarChart3 size={16} /> <span>Results</span></Tab>
                  <Tab value="compare"><LayoutGrid size={16} /> <span>Compare firms</span></Tab>
                </TabList>
                <TabPanels className="workspace-panel">
                  <TabPanel value="upload">
                    <UploadPanel onTradesLoaded={handleUploadTrades} onRunSimulation={handleRunSimulation} loading={loading} hasTrades={trades.length > 0} />
                  </TabPanel>
                  <TabPanel value="strategy">
                    <StrategyUploaderPanel onTradesLoaded={handleUploadTrades} onRunSimulation={handleStrategyUploadSimulation} loading={loading} selectedFirm={selectedFirm} selectedProgram={selectedProgram} accountSize={accountSize} />
                  </TabPanel>
                  <TabPanel value="synthetic">
                    <SyntheticPanel onRunTest={handleSyntheticTest} loading={loading} />
                  </TabPanel>
                  <TabPanel value="results">
                    <ResultsPanel result={result} onExport={handleExport} />
                  </TabPanel>
                  <TabPanel value="compare">
                    <FirmComparisonPanel
                      trades={trades}
                      selectedFirm={selectedFirm}
                      selectedProgram={selectedProgram}
                      accountSize={accountSize}
                      mcMethod={mcMethod}
                      onFirmSelect={(firm, program) => {
                        setSelectedFirm(firm)
                        setSelectedProgram(program)
                        setActiveTab('results')
                      }}
                    />
                  </TabPanel>
                </TabPanels>
              </Tabs>
            </section>

            {error && (
              <div className="error-banner">
                <span className="error-symbol">!</span>
                <div><strong>Simulation error</strong><p>{error}</p></div>
              </div>
            )}

            <footer className="app-footer">
              <span><TrishulMark className="h-4 w-4" /> TRISHUL SIMULATOR</span>
              <span><CheckCircle2 size={13} /> Local workspace <i /> Rules-aware testing</span>
              <span><TrendingUp size={13} /> Built for disciplined evaluation</span>
            </footer>
          </div>
        </main>
      </div>
      <ToastContainer toasts={toasts} onRemove={removeToast} />
    </div>
  )
}

export default function App() {
  return <div className="min-h-screen bg-[var(--surface-0)]"><MainContent /></div>
}
