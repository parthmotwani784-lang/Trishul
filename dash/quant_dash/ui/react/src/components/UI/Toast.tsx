// Toast Container - Notification system

import { X, CheckCircle, AlertCircle, Info } from 'lucide-react'
import { Toast as ToastType } from '../../types'

interface ToastContainerProps {
  toasts: ToastType[]
  onRemove: (id: string) => void
}

export function ToastContainer({ toasts, onRemove }: ToastContainerProps) {
  if (toasts.length === 0) return null

  return (
    <div className="fixed bottom-8 right-8 z-50 flex flex-col gap-2 pointer-events-none">
      {toasts.map(toast => (
        <ToastItem key={toast.id} toast={toast} onRemove={onRemove} />
      ))}
    </div>
  )
}

function ToastItem({ toast, onRemove }: { toast: ToastType; onRemove: (id: string) => void }) {
  const icons = {
    success: CheckCircle,
    error: AlertCircle,
    info: Info,
  }

  const Icon = icons[toast.type]
  const classes = {
    success: 'toast toast-success',
    error: 'toast toast-error',
    info: 'toast toast-info',
  }

  return (
    <div className={`${classes[toast.type]} pointer-events-auto`}>
      <div className="flex items-start gap-3">
        <Icon className={`w-5 h-5 flex-shrink-0 mt-0.5 ${
          toast.type === 'success' ? 'text-[var(--status-good)]' :
          toast.type === 'error' ? 'text-[var(--status-critical)]' :
          'text-[var(--series-1)]'
        }`} />
        <div className="flex-1">
          <p className="text-[var(--ink-primary)]">{toast.message}</p>
        </div>
        <button
          className="text-[var(--ink-muted)] hover:text-[var(--ink-primary)] p-1"
          onClick={() => onRemove(toast.id)}
          aria-label="Dismiss"
        >
          <X className="w-4 h-4" />
        </button>
      </div>
    </div>
  )
}