// Tabs Component - Accessible tab interface

import { createContext, useContext } from 'react'

interface TabContextValue {
  value: string
  onChange: (value: string) => void
}

const TabContext = createContext<TabContextValue | null>(null)

interface TabsProps {
  value: string
  onChange: (value: string) => void
  children: React.ReactNode
}

export function Tabs({ value, onChange, children }: TabsProps) {
  return (
    <TabContext.Provider value={{ value, onChange }}>
      <div>{children}</div>
    </TabContext.Provider>
  )
}

interface TabListProps {
  children: React.ReactNode
  className?: string
}

export function TabList({ children, className = '' }: TabListProps) {
  const context = useContext(TabContext)
  if (!context) throw new Error('TabList must be used within Tabs')

  return (
    <div className={`tabs ${className}`} role="tablist">
      {children}
    </div>
  )
}

interface TabProps {
  value: string
  children: React.ReactNode
  disabled?: boolean
  className?: string
}

export function Tab({ value, children, disabled = false, className = '' }: TabProps) {
  const context = useContext(TabContext)
  if (!context) throw new Error('Tab must be used within Tabs')

  const { value: currentValue, onChange } = context
  const isActive = currentValue === value

  return (
    <button
      role="tab"
      aria-selected={isActive}
      aria-disabled={disabled}
      tabIndex={isActive ? 0 : -1}
      className={`tab ${isActive ? 'tab-active' : ''} ${disabled ? 'opacity-50 cursor-not-allowed' : ''} ${className}`}
      onClick={() => !disabled && onChange(value)}
      disabled={disabled}
    >
      {children}
    </button>
  )
}

interface TabPanelsProps {
  children: React.ReactNode
  className?: string
}

export function TabPanels({ children, className = '' }: TabPanelsProps) {
  const context = useContext(TabContext)
  if (!context) throw new Error('TabPanels must be used within Tabs')

  return <div className={className}>{children}</div>
}

interface TabPanelProps {
  value: string
  children: React.ReactNode
  className?: string
}

export function TabPanel({ value, children, className = '' }: TabPanelProps) {
  const context = useContext(TabContext)
  if (!context) throw new Error('TabPanel must be used within Tabs')

  const { value: currentValue } = context
  const isActive = currentValue === value

  if (!isActive) return null

  return (
    <div role="tabpanel" className={className}>
      {children}
    </div>
  )
}