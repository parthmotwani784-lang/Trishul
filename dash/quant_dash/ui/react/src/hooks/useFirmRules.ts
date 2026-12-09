// useFirmRules Hook - Polls backend for firm rules updates

import { useState, useEffect, useCallback, useRef } from 'react'
import { FirmConfig } from '../types'

export interface RulesStatus {
  yamlModified: string | null
  watcherLastRun: string | null
  watcherChanges: number
  watcherFirmsChanged: string[]
  version: string
  changed: boolean
}

export interface RulesState {
  firms: FirmConfig[]
  status: RulesStatus | null
  lastChecked: Date | null
  error: string | null
  isLoading: boolean
}

const API_BASE = 'http://localhost:8000'

export function useFirmRules(pollInterval = 30000) {
  const [state, setState] = useState<RulesState>({
    firms: [],
    status: null,
    lastChecked: null,
    error: null,
    isLoading: true,
  })

  const previousVersionRef = useRef<string>('')

  const fetchStatus = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/rules/timestamp`)
      if (!response.ok) throw new Error(`HTTP ${response.status}`)

      const data = await response.json()

      setState(prev => ({
        ...prev,
        status: {
          yamlModified: data.yaml_modified,
          watcherLastRun: data.watcher_last_run,
          watcherChanges: data.watcher_changes,
          watcherFirmsChanged: data.watcher_firms_changed || [],
          version: data.version,
          changed: data.version !== previousVersionRef.current && previousVersionRef.current !== '',
        },
        lastChecked: new Date(),
        error: null,
      }))

      // If version changed, fetch full rules
      if (data.version !== previousVersionRef.current && previousVersionRef.current !== '') {
        await fetchFullRules()
      }

      previousVersionRef.current = data.version
    } catch (err) {
      setState(prev => ({
        ...prev,
        error: err instanceof Error ? err.message : 'Failed to fetch rules status',
      }))
    }
  }, [])

  const fetchFullRules = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/rules`)
      if (!response.ok) throw new Error(`HTTP ${response.status}`)

      const data = await response.json()
      setState(prev => ({
        ...prev,
        firms: data.firms || [],
      }))
    } catch (err) {
      setState(prev => ({
        ...prev,
        error: err instanceof Error ? err.message : 'Failed to fetch firm rules',
      }))
    }
  }, [])

  const refresh = useCallback(async () => {
    setState(prev => ({ ...prev, isLoading: true }))
    await fetchStatus()
    setState(prev => ({ ...prev, isLoading: false }))
  }, [fetchStatus])

  // Initial load - fetch directly from backend (no local firms.ts dependency)
  useEffect(() => {
    let mounted = true

    const initialLoad = async () => {
      try {
        // Fetch full rules from backend on startup
        const response = await fetch(`${API_BASE}/api/rules`)
        if (!response.ok) throw new Error(`HTTP ${response.status}`)

        const data = await response.json()

        if (mounted) {
          setState(prev => ({
            ...prev,
            firms: data.firms || [],
            isLoading: false,
          }))
        }

        // Then start polling for status updates
        await fetchStatus()
      } catch (err) {
        if (mounted) {
          setState(prev => ({
            ...prev,
            error: err instanceof Error ? err.message : 'Initial load failed',
            isLoading: false,
          }))
        }
      }
    }

    initialLoad()

    // Poll for updates
    const interval = setInterval(() => {
      if (mounted) fetchStatus()
    }, pollInterval)

    return () => {
      mounted = false
      clearInterval(interval)
    }
  }, [fetchStatus, pollInterval])

  // WebSocket connection for real-time updates (optional enhancement)
  useEffect(() => {
    let ws: WebSocket | null = null
    let reconnectTimeout: ReturnType<typeof setTimeout>

    const connect = () => {
      try {
        ws = new WebSocket(`${API_BASE.replace('http', 'ws')}/ws/rules`)

        ws.onopen = () => {
          console.log('[useFirmRules] WebSocket connected')
        }

        ws.onmessage = (event) => {
          try {
            const message = JSON.parse(event.data)
            if (message.type === 'rules_update' && message.data) {
              setState(prev => ({
                ...prev,
                status: {
                  ...prev.status!,
                  ...message.data,
                  changed: true,
                },
                lastChecked: new Date(),
              }))
              // Auto-fetch new rules
              fetchFullRules()
            } else if (message.type === 'init' && message.data) {
              setState(prev => ({
                ...prev,
                status: {
                  yamlModified: message.data.yaml_modified,
                  watcherLastRun: message.data.watcher_last_run,
                  watcherChanges: message.data.watcher_changes,
                  watcherFirmsChanged: message.data.watcher_firms_changed || [],
                  version: message.data.version,
                  changed: false,
                },
              }))
            }
          } catch (e) {
            console.error('[useFirmRules] WS message parse error:', e)
          }
        }

        ws.onclose = () => {
          console.log('[useFirmRules] WebSocket disconnected, reconnecting...')
          reconnectTimeout = setTimeout(connect, 5000)
        }

        ws.onerror = (err) => {
          console.error('[useFirmRules] WebSocket error:', err)
        }
      } catch (e) {
        console.error('[useFirmRules] WebSocket connection failed:', e)
        reconnectTimeout = setTimeout(connect, 5000)
      }
    }

    // Only connect if backend is available (optional)
    // connect()

    return () => {
      if (ws) ws.close()
      if (reconnectTimeout) clearTimeout(reconnectTimeout)
    }
  }, [fetchFullRules])

  return {
    firms: state.firms,
    status: state.status,
    lastChecked: state.lastChecked,
    error: state.error,
    isLoading: state.isLoading,
    refresh,
  }
}

// Helper to format timestamp for display
export function formatTimestamp(isoString: string | null): string {
  if (!isoString) return '—'
  try {
    return new Date(isoString).toLocaleString()
  } catch {
    return 'Invalid date'
  }
}

// Helper to get relative time
export function getRelativeTime(isoString: string | null): string {
  if (!isoString) return '—'
  try {
    const diff = Date.now() - new Date(isoString).getTime()
    const minutes = Math.floor(diff / 60000)
    const hours = Math.floor(diff / 3600000)
    const days = Math.floor(diff / 86400000)

    if (minutes < 1) return 'just now'
    if (minutes < 60) return `${minutes}m ago`
    if (hours < 24) return `${hours}h ago`
    return `${days}d ago`
  } catch {
    return '—'
  }
}