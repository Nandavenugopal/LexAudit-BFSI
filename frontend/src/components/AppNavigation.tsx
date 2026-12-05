import { Icon, type IconName } from './DesignSystem'

export type AppPage =
  | 'dashboard'
  | 'complaints'
  | 'predictions'
  | 'analysis'
  | 'reviews'
  | 'reports'
  | 'historical'
  | 'admin'

export type NavigationItem = {
  id: AppPage
  label: string
  icon: IconName
}

export function Sidebar({
  page,
  navigation,
  health,
  email,
  authRole,
  auditCount,
  open,
  onNavigate,
  onSessionAction,
}: {
  page: AppPage
  navigation: NavigationItem[]
  health: string
  email: string
  authRole: string
  auditCount: number
  open: boolean
  onNavigate: (page: AppPage) => void
  onSessionAction: () => void
}) {
  return (
    <>
      {open && (
        <button
          aria-label="Close navigation"
          className="sidebar-backdrop"
          onClick={() => onNavigate(page)}
          type="button"
        />
      )}
      <aside className={`sidebar ${open ? 'sidebar-open' : ''}`}>
        <a
          className="brand"
          href="#overview"
          onClick={(event) => {
            event.preventDefault()
            onNavigate('dashboard')
          }}
          aria-label="LexAudit overview"
        >
          <span className="brand-mark"><span>L</span><i /></span>
          <span className="brand-copy">
            <strong>LexAudit</strong>
            <span>FINANCIAL INTELLIGENCE</span>
          </span>
        </a>

        <div className="nav-label">WORKSPACE</div>
        <nav className="primary-nav" aria-label="Main navigation">
          {navigation.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${page === item.id ? 'active' : ''}`}
              aria-current={page === item.id ? 'page' : undefined}
              onClick={() => onNavigate(item.id)}
            >
              <Icon name={item.icon} size={18} />
              <span>{item.label}</span>
              {item.id === 'reviews' && auditCount > 0 && (
                <span className="nav-count">{auditCount.toLocaleString()}</span>
              )}
            </button>
          ))}
        </nav>

        <div className="sidebar-spacer" />
        <div className="sidebar-status">
          <div className="connection">
            <span className={`status-dot ${health === 'healthy' ? 'online' : ''}`} />
            <span>Database</span>
            <strong>{health}</strong>
          </div>
          <div className="connection">
            <span className="status-dot online" />
            <span>Signed in</span>
            <strong>{authRole || 'active'}</strong>
          </div>
          <div className="sidebar-account" title={email}>{email}</div>
          <button type="button" className="session-action" onClick={onSessionAction}>
            <Icon name="shield" size={16} />
            Sign out
            <Icon name="arrow" size={14} />
          </button>
        </div>
        <div className="sidebar-version">
          <span>LEXAUDIT BFSI</span>
          <span>LOCAL WORKSPACE · 0.4.0</span>
        </div>
      </aside>
    </>
  )
}

export function Topbar({
  title,
  description,
  health,
  onRefresh,
  onMenu,
  loading,
}: {
  title: string
  description: string
  health: string
  onRefresh: () => void
  onMenu: () => void
  loading: boolean
}) {
  return (
    <header className="topbar">
      <div className="topbar-title-wrap">
        <button
          className="icon-button mobile-menu-button"
          type="button"
          aria-label="Open navigation"
          onClick={onMenu}
        >
          <Icon name="menu" size={20} />
        </button>
        <div>
          <div className="eyebrow">FINANCIAL COMPLAINT RISK INTELLIGENCE</div>
          <h1>{title}</h1>
          <p>{description}</p>
        </div>
      </div>
      <div className="topbar-actions">
        <span className="api-indicator">
          <span className={`status-dot ${health === 'healthy' ? 'online' : ''}`} />
          <span>{health === 'healthy' ? 'API connected' : `API ${health.toLowerCase()}`}</span>
        </span>
        <button className="button secondary refresh-button" type="button" onClick={onRefresh} disabled={loading}>
          <Icon name="refresh" size={16} />
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>
    </header>
  )
}
