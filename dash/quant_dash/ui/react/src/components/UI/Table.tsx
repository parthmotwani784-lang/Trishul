// Table Component - Reusable data table with Tailwind styling

import { forwardRef, HTMLAttributes } from 'react'

export const Table = forwardRef<HTMLTableElement, HTMLAttributes<HTMLTableElement>>(
  ({ className = '', children, ...props }, ref) => (
    <div className="overflow-x-auto">
      <table
        ref={ref}
        className={`w-full border-collapse text-sm ${className}`}
        {...props}
      >
        {children}
      </table>
    </div>
  )
)
Table.displayName = 'Table'

export const TableHeader = forwardRef<HTMLTableSectionElement, HTMLAttributes<HTMLTableSectionElement>>(
  ({ className = '', children, ...props }, ref) => (
    <thead ref={ref} className={`[&_tr]:border-b [&_tr]:border-[var(--grid)] ${className}`} {...props}>
      {children}
    </thead>
  )
)
TableHeader.displayName = 'TableHeader'

export const TableBody = forwardRef<HTMLTableSectionElement, HTMLAttributes<HTMLTableSectionElement>>(
  ({ className = '', children, ...props }, ref) => (
    <tbody ref={ref} className={`[&_tr:last-child]:border-0 ${className}`} {...props}>
      {children}
    </tbody>
  )
)
TableBody.displayName = 'TableBody'

export const TableFooter = forwardRef<HTMLTableSectionElement, HTMLAttributes<HTMLTableSectionElement>>(
  ({ className = '', children, ...props }, ref) => (
    <tfoot ref={ref} className={`border-t border-[var(--grid)] bg-[var(--surface-0)]/50 ${className}`} {...props}>
      {children}
    </tfoot>
  )
)
TableFooter.displayName = 'TableFooter'

export const TableRow = forwardRef<HTMLTableRowElement, HTMLAttributes<HTMLTableRowElement>>(
  ({ className = '', children, ...props }, ref) => (
    <tr
      ref={ref}
      className={`border-b border-[var(--grid)] transition-colors hover:bg-[var(--surface-1)] ${className}`}
      {...props}
    >
      {children}
    </tr>
  )
)
TableRow.displayName = 'TableRow'

interface TableHeadProps extends HTMLAttributes<HTMLTableCellElement> {
  colSpan?: number
}

export const TableHead = forwardRef<HTMLTableCellElement, TableHeadProps>(
  ({ className = '', children, colSpan, ...props }, ref) => (
    <th
      ref={ref}
      colSpan={colSpan}
      className={`h-12 px-4 text-left align-middle font-semibold text-[var(--ink-secondary)] bg-[var(--surface-0)] [&:has([role=checkbox])]:pr-0 ${className}`}
      {...props}
    >
      {children}
    </th>
  )
)
TableHead.displayName = 'TableHead'

interface TableCellProps extends HTMLAttributes<HTMLTableCellElement> {
  colSpan?: number
}

export const TableCell = forwardRef<HTMLTableCellElement, TableCellProps>(
  ({ className = '', children, colSpan, ...props }, ref) => (
    <td
      ref={ref}
      colSpan={colSpan}
      className={`p-4 align-middle text-[var(--ink-primary)] ${className}`}
      {...props}
    >
      {children}
    </td>
  )
)
TableCell.displayName = 'TableCell'

export const TableCaption = forwardRef<HTMLTableCaptionElement, HTMLAttributes<HTMLTableCaptionElement>>(
  ({ className = '', children, ...props }, ref) => (
    <caption ref={ref} className={`mt-4 text-sm text-[var(--ink-muted)] ${className}`} {...props}>
      {children}
    </caption>
  )
)
TableCaption.displayName = 'TableCaption'