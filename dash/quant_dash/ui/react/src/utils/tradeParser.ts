// Trade file parser - CSV/JSON with flexible column mapping

import { ParsedTrade } from '../types'

interface ColumnMap {
  entry_time: string[]
  exit_time: string[]
  symbol: string[]
  direction: string[]
  entry_price: string[]
  exit_price: string[]
  size: string[]
  pnl: string[]
  commission: string[]
  swap: string[]
}

const COL_MAP: ColumnMap = {
  entry_time: ['entry_time', 'entrytime', 'open_time', 'opentime', 'date', 'entry_date', 'time_open'],
  exit_time: ['exit_time', 'exittime', 'close_time', 'closetime', 'exit_date', 'time_close'],
  symbol: ['symbol', 'pair', 'instrument', 'ticker', 'market'],
  direction: ['direction', 'type', 'side', 'action', 'position'],
  entry_price: ['entry_price', 'entryprice', 'open_price', 'openprice', 'price_open'],
  exit_price: ['exit_price', 'exitprice', 'close_price', 'closeprice', 'price_close'],
  size: ['size', 'volume', 'lots', 'quantity', 'qty', 'amount'],
  pnl: ['pnl', 'profit', 'net_profit', 'pl', 'netpl', 'gain', 'loss'],
  commission: ['commission', 'comm', 'fees', 'fee', 'brokerage'],
  swap: ['swap', 'rollover', 'interest', 'swap_long', 'swap_short'],
}

export function parseTradesFile(file: File): Promise<ParsedTrade[]> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()

    reader.onload = (e) => {
      try {
        const content = e.target?.result as string
        let trades: ParsedTrade[] = []

        if (file.name.endsWith('.csv')) {
          trades = parseCSV(content)
        } else if (file.name.endsWith('.json')) {
          trades = parseJSON(content)
        } else {
          reject(new Error('Unsupported file format. Use CSV or JSON.'))
          return
        }

        resolve(trades)
      } catch (err) {
        reject(err)
      }
    }

    reader.onerror = () => reject(new Error('Failed to read file'))
    reader.readAsText(file)
  })
}

function parseCSV(content: string): ParsedTrade[] {
  const lines = content.trim().split('\n')
  if (lines.length < 2) throw new Error('CSV file is empty or has no data rows')

  const headers = lines[0].split(',').map(h => h.trim().toLowerCase().replace(/"/g, ''))
  const dataLines = lines.slice(1)

  // Map columns
  const colIndex: Record<string, number> = {}
  for (const [req, aliases] of Object.entries(COL_MAP)) {
    for (const alias of aliases) {
      const idx = headers.findIndex(h => h === alias.toLowerCase())
      if (idx !== -1) {
        colIndex[req] = idx
        break
      }
    }
  }

  // Validate required columns
  if (colIndex.entry_time === undefined || colIndex.exit_time === undefined || colIndex.pnl === undefined) {
    throw new Error(`Missing required columns. Found: ${headers.join(', ')}. Required: entry_time, exit_time, pnl`)
  }

  const trades: ParsedTrade[] = []

  for (let i = 0; i < dataLines.length; i++) {
    const line = dataLines[i].trim()
    if (!line) continue

    const values = parseCSVLine(line)
    if (values.length < headers.length) continue

    try {
      const trade = parseTradeRow(values, colIndex, i + 2)
      trades.push(trade)
    } catch (err) {
      console.warn(`Skipping row ${i + 2}:`, err)
    }
  }

  return trades
}

function parseCSVLine(line: string): string[] {
  const result: string[] = []
  let current = ''
  let inQuotes = false

  for (let i = 0; i < line.length; i++) {
    const char = line[i]
    if (char === '"') {
      if (inQuotes && line[i + 1] === '"') {
        current += '"'
        i++
      } else {
        inQuotes = !inQuotes
      }
    } else if (char === ',' && !inQuotes) {
      result.push(current.trim())
      current = ''
    } else {
      current += char
    }
  }
  result.push(current.trim())
  return result
}

function parseJSON(content: string): ParsedTrade[] {
  const data = JSON.parse(content)
  const trades = Array.isArray(data) ? data : [data]

  const parsed: ParsedTrade[] = []

  for (let i = 0; i < trades.length; i++) {
    const row = trades[i]
    try {
      const trade = parseTradeObject(row, i + 1)
      parsed.push(trade)
    } catch (err) {
      console.warn(`Skipping JSON item ${i + 1}:`, err)
    }
  }

  return parsed
}

function parseTradeObject(obj: Record<string, unknown>, _index: number): ParsedTrade {
  const lowerKeys = Object.keys(obj).reduce((acc, key) => {
    acc[key.toLowerCase()] = key
    return acc
  }, {} as Record<string, string>)

  const getVal = (aliases: string[]): unknown => {
    for (const alias of aliases) {
      const key = lowerKeys[alias.toLowerCase()]
      if (key !== undefined) return obj[key]
    }
    return undefined
  }

  const entryTime = getVal(COL_MAP.entry_time)
  const exitTime = getVal(COL_MAP.exit_time)
  const pnl = getVal(COL_MAP.pnl)

  if (!entryTime || !exitTime || pnl === undefined) {
    throw new Error('Missing required fields: entry_time, exit_time, pnl')
  }

  return {
    entry_time: new Date(entryTime as string),
    exit_time: new Date(exitTime as string),
    symbol: (getVal(COL_MAP.symbol) as string) || 'EURUSD',
    direction: ((getVal(COL_MAP.direction) as string) || 'long').toLowerCase() as 'long' | 'short',
    entry_price: Number(getVal(COL_MAP.entry_price)) || 0,
    exit_price: Number(getVal(COL_MAP.exit_price)) || 0,
    size: Number(getVal(COL_MAP.size)) || 1,
    pnl: Number(pnl),
    commission: Number(getVal(COL_MAP.commission)) || 0,
    swap: Number(getVal(COL_MAP.swap)) || 0,
  }
}

function parseTradeRow(values: string[], colIndex: Record<string, number>, _rowNum: number): ParsedTrade {
  const getVal = (key: string) => values[colIndex[key]]

  const entryTime = getVal('entry_time')
  const exitTime = getVal('exit_time')
  const pnl = getVal('pnl')

  if (!entryTime || !exitTime || pnl === undefined) {
    throw new Error('Missing required fields')
  }

  return {
    entry_time: new Date(entryTime),
    exit_time: new Date(exitTime),
    symbol: getVal('symbol') || 'EURUSD',
    direction: ((getVal('direction') || 'long').toLowerCase()) as 'long' | 'short',
    entry_price: Number(getVal('entry_price')) || 0,
    exit_price: Number(getVal('exit_price')) || 0,
    size: Number(getVal('size')) || 1,
    pnl: Number(pnl),
    commission: Number(getVal('commission')) || 0,
    swap: Number(getVal('swap')) || 0,
  }
}

export function getQuickStats(trades: ParsedTrade[]) {
  if (trades.length === 0) return null

  const totalPnl = trades.reduce((sum, t) => sum + t.pnl, 0)
  const wins = trades.filter(t => t.pnl > 0)
  const losses = trades.filter(t => t.pnl < 0)
  const winRate = (wins.length / trades.length) * 100
  const grossProfit = wins.reduce((sum, t) => sum + t.pnl, 0)
  const grossLoss = Math.abs(losses.reduce((sum, t) => sum + t.pnl, 0))
  const profitFactor = grossLoss > 0 ? grossProfit / grossLoss : Infinity
  const avgWin = wins.length > 0 ? grossProfit / wins.length : 0
  const avgLoss = losses.length > 0 ? grossLoss / losses.length : 0
  const maxWin = wins.length > 0 ? Math.max(...wins.map(t => t.pnl)) : 0
  const maxLoss = losses.length > 0 ? Math.min(...losses.map(t => t.pnl)) : 0

  return {
    totalTrades: trades.length,
    totalPnl,
    winRate,
    profitFactor,
    avgWin,
    avgLoss,
    maxWin,
    maxLoss,
    grossProfit,
    grossLoss,
  }
}