import type { ReactNode } from 'react'

export type IconName =
  | 'overview'
  | 'complaints'
  | 'prediction'
  | 'regulation'
  | 'review'
  | 'reports'
  | 'search'
  | 'filter'
  | 'refresh'
  | 'download'
  | 'chevron'
  | 'menu'
  | 'calendar'
  | 'sort'
  | 'close'
  | 'arrow'
  | 'shield'
  | 'database'
  | 'check'
  | 'external'
  | 'spark'

const iconContent: Record<IconName, ReactNode> = {
  overview: <><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /></>,
  complaints: <><path d="M5 4h14v16H5z" /><path d="M8 8h8M8 12h8M8 16h5" /></>,
  prediction: <><path d="M4 19V5M4 19h17" /><path d="m7 15 4-4 3 2 6-7" /></>,
  regulation: <><path d="M4 20h16M6 17V8m4 9V8m4 9V8m4 9V8M4 6l8-3 8 3v2H4z" /></>,
  review: <><path d="M4 5h16v14H4z" /><path d="m8 12 2.5 2.5L16 9" /></>,
  reports: <><path d="M6 3h9l4 4v14H6z" /><path d="M14 3v5h5M9 12h7M9 16h7" /></>,
  search: <><circle cx="10.8" cy="10.8" r="6.8" /><path d="m16 16 4.5 4.5" /></>,
  filter: <><path d="M4 5h16l-6.2 7.1v5.5l-3.6 1.8v-7.3z" /></>,
  refresh: <><path d="M20 7v5h-5M4 17v-5h5" /><path d="M5.5 9a7 7 0 0 1 11.8-2L20 12M4 12l2.7 5a7 7 0 0 0 11.8-2" /></>,
  download: <><path d="M12 3v12m-5-5 5 5 5-5" /><path d="M5 17v4h14v-4" /></>,
  chevron: <path d="m7 10 5 5 5-5" />,
  menu: <><path d="M4 6h16M4 12h16M4 18h16" /></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M7 3v4m10-4v4M3 10h18" /></>,
  sort: <><path d="M8 5v14m0 0-4-4m4 4 4-4M16 19V5m0 0-4 4m4-4 4 4" /></>,
  close: <><path d="m6 6 12 12M18 6 6 18" /></>,
  arrow: <><path d="M5 12h14m-6-6 6 6-6 6" /></>,
  shield: <><path d="M12 3 20 6v5c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6z" /><path d="m9 12 2 2 4-4" /></>,
  database: <><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v7c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12v7c0 1.7 3.6 3 8 3s8-1.3 8-3v-7" /></>,
  check: <path d="m5 12 4 4L19 6" />,
  external: <><path d="M14 4h6v6m-10 4L20 4" /><path d="M18 13v6H5V6h6" /></>,
  spark: <><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" /><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z" /></>,
}

export function Icon({
  name,
  size = 18,
  className,
}: {
  name: IconName
  size?: number
  className?: string
}) {
  return (
    <svg
      aria-hidden="true"
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {iconContent[name]}
    </svg>
  )
}

export function MetricCard({
  label,
  value,
  detail,
  icon,
  tone = 'teal',
}: {
  label: string
  value: number | string
  detail: string
  icon: IconName
  tone?: 'teal' | 'lime' | 'amber' | 'blue'
}) {
  return (
    <article className={`metric-card tone-${tone}`}>
      <div className="metric-card-top">
        <span className="metric-icon"><Icon name={icon} size={18} /></span>
        <span className="metric-label">{label}</span>
      </div>
      <strong>{typeof value === 'number' ? value.toLocaleString() : value}</strong>
      <small>{detail}</small>
    </article>
  )
}

export function StatusPill({
  children,
  tone = 'neutral',
}: {
  children: ReactNode
  tone?: 'neutral' | 'success' | 'warning' | 'danger' | 'info'
}) {
  return <span className={`status-pill pill-${tone}`}>{children}</span>
}

export function EmptyState({
  title,
  description,
  icon = 'search',
  action,
}: {
  title: string
  description?: string
  icon?: IconName
  action?: ReactNode
}) {
  return (
    <div className="empty-state">
      <span className="empty-icon"><Icon name={icon} size={22} /></span>
      <strong>{title}</strong>
      {description && <p>{description}</p>}
      {action}
    </div>
  )
}

export function PanelHeading({
  title,
  description,
  action,
  eyebrow,
}: {
  title: string
  description?: string
  action?: ReactNode
  eyebrow?: string
}) {
  return (
    <div className="panel-heading">
      <div>
        {eyebrow && <span className="section-eyebrow">{eyebrow}</span>}
        <h3>{title}</h3>
        {description && <p>{description}</p>}
      </div>
      {action && <div className="panel-heading-action">{action}</div>}
    </div>
  )
}

export function DistributionBars({
  title,
  items,
  valueFormatter = (value) => value.toLocaleString(),
}: {
  title: string
  items: Array<{ label: string; count: number }>
  valueFormatter?: (value: number) => string
}) {
  const maximum = Math.max(...items.map((item) => item.count), 1)

  if (items.length === 0) {
    return <EmptyState title={`${title} unavailable`} description="No verified distribution data was returned." />
  }

  return (
    <div className="distribution-list" aria-label={title}>
      {items.map((item) => (
        <div className="distribution-row" key={item.label}>
          <div className="distribution-meta">
            <span title={item.label}>{item.label}</span>
            <strong>{valueFormatter(item.count)}</strong>
          </div>
          <div
            className="distribution-track"
            role="img"
            aria-label={`${item.label}: ${valueFormatter(item.count)}`}
          >
            <span style={{ width: `${Math.max(3, (item.count / maximum) * 100)}%` }} />
          </div>
        </div>
      ))}
    </div>
  )
}
