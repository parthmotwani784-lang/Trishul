// Upload Panel - Drag & drop CSV/JSON trade file

import { useCallback, useState } from 'react'
import { Upload, FileText, AlertCircle, Trash2 } from 'lucide-react'
import { ParsedTrade } from '../../types'
import { parseTradesFile, getQuickStats } from '../../utils/tradeParser'
import { StatGrid } from '../UI/StatTile'

interface UploadPanelProps {
  onTradesLoaded: (trades: ParsedTrade[]) => void
  onRunSimulation: () => void
  loading: boolean
  hasTrades: boolean
}

export function UploadPanel({
  onTradesLoaded,
  onRunSimulation,
  loading,
  hasTrades,
}: UploadPanelProps) {
  const [dragActive, setDragActive] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [fileName, setFileName] = useState<string | null>(null)
  const [stats, setStats] = useState<ReturnType<typeof getQuickStats> | null>(null)

  const handleDrag = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setDragActive(true)
    } else if (e.type === 'dragleave') {
      setDragActive(false)
    }
  }, [])

  const handleDrop = useCallback(async (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setDragActive(false)

    const file = e.dataTransfer.files[0]
    if (file) await processFile(file)
  }, [])

  const handleFileSelect = useCallback(async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) await processFile(file)
  }, [])

  const processFile = async (file: File) => {
    setError(null)
    setFileName(file.name)

    try {
      const trades = await parseTradesFile(file)
      if (trades.length === 0) {
        setError('No valid trades found in file')
        return
      }

      const tradeStats = getQuickStats(trades)
      setStats(tradeStats)
      onTradesLoaded(trades)
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to parse file'
      setError(msg)
    }
  }

  const removeFile = () => {
    setFileName(null)
    setStats(null)
    setError(null)
    onTradesLoaded([])
  }

  return (
    <div className="space-y-6">
      <div className="section-header">
        <span className="section-header-icon">📁</span>
        <div>
          <div className="section-header-title">Upload Trade Data</div>
          <div className="section-header-subtitle">CSV or JSON with entry_time, exit_time, pnl</div>
        </div>
      </div>

      {/* Drop Zone */}
      <div
        className={`file-uploader relative ${dragActive ? 'border-[var(--series-1)] bg-[rgba(57,135,229,0.05)]' : ''}`}
        onDragEnter={handleDrag}
        onDragLeave={handleDrag}
        onDragOver={handleDrag}
        onDrop={handleDrop}
      >
        <input
          type="file"
          accept=".csv,.json"
          className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
          onChange={handleFileSelect}
          disabled={loading}
        />
        <div className="flex flex-col items-center gap-3">
          <Upload className="w-12 h-12 text-[var(--ink-muted)]" />
          <div className="text-center">
            <p className="text-[var(--ink-primary)] font-medium">
              Drag & drop CSV or JSON file
            </p>
            <p className="text-[var(--ink-secondary)] text-sm mt-1">
              Required: entry_time, exit_time, pnl<br />
              Optional: symbol, direction, entry_price, exit_price, size, commission, swap
            </p>
          </div>
        </div>
      </div>

      {/* Error */}
      {error && (
        <div className="bg-[rgba(208,59,59,0.12)] border border-[var(--status-critical)] rounded-lg p-4 flex items-start gap-3">
          <AlertCircle className="w-5 h-5 text-[var(--status-critical)] flex-shrink-0 mt-0.5" />
          <div className="text-[var(--status-critical)]">{error}</div>
        </div>
      )}

      {/* File Loaded */}
      {fileName && stats && (
        <div className="card">
          <div className="card-header flex items-center justify-between">
            <div className="flex items-center gap-3">
              <FileText className="w-5 h-5 text-[var(--series-1)]" />
              <div>
                <p className="font-medium text-[var(--ink-primary)]">{fileName}</p>
                <p className="text-[var(--ink-secondary)] text-sm">{stats.totalTrades} trades loaded</p>
              </div>
            </div>
            <button
              className="btn btn-secondary text-sm"
              onClick={removeFile}
              disabled={loading}
            >
              <Trash2 className="w-4 h-4 mr-1" />
              Remove
            </button>
          </div>
          <div className="card-body">
            <StatGrid tiles={[
              { label: 'Total P&L', value: stats.totalPnl.toLocaleString(undefined, { minimumFractionDigits: 2 }), prefix: '$' },
              { label: 'Win Rate', value: stats.winRate.toFixed(1), suffix: '%' },
              { label: 'Profit Factor', value: stats.profitFactor === Infinity ? '∞' : stats.profitFactor.toFixed(2) },
              { label: 'Trades', value: stats.totalTrades },
            ]} columns={4} />
          </div>
        </div>
      )}

      {/* Run Button */}
      {hasTrades && (
        <button
          className="btn btn-primary w-full py-3 text-lg"
          onClick={onRunSimulation}
          disabled={loading}
        >
          {loading ? (
            <span className="flex items-center justify-center gap-2">
              <svg className="animate-spin h-5 w-5" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
              </svg>
              Running simulation...
            </span>
          ) : (
            '🚀 Run Simulation'
          )}
        </button>
      )}
    </div>
  )
}