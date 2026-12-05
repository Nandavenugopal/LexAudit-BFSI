import { useState, type FormEvent } from 'react'
import './PublicAuthPage.css'

const API = import.meta.env.VITE_API_BASE_URL || '/api'

export type AuthenticatedUser = {
  email: string
  full_name: string | null
  role: 'admin' | 'reviewer' | 'analyst'
}

type AuthMode = 'landing' | 'signin' | 'signup'

export function PublicAuthPage({
  onAuthenticated,
  initialError = '',
}: {
  onAuthenticated: (user: AuthenticatedUser) => void
  initialError?: string
}) {
  const [mode, setMode] = useState<AuthMode>('landing')
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(initialError)
  const [notice, setNotice] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setNotice('')
    const signingUp = mode === 'signup'
    try {
      const response = await fetch(`${API}/auth/${signingUp ? 'signup' : 'login'}`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(
          signingUp
            ? { email, password, full_name: fullName }
            : { email, password },
        ),
      })
      const result = await response.json().catch(() => null) as
        | AuthenticatedUser
        | { detail?: string }
        | null
      if (!response.ok) {
        const detail = result && 'detail' in result ? result.detail : null
        throw new Error(detail || `Request failed (${response.status})`)
      }
      if (signingUp) {
        setPassword('')
        setMode('signin')
        setNotice('Account created. Sign in to open your workspace.')
        return
      }
      onAuthenticated(result as AuthenticatedUser)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Authentication failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="public-shell">
      <header className="public-header">
        <a className="brand" href="#home" onClick={(event) => { event.preventDefault(); setMode('landing') }}>
          <span className="brand-mark"><span>L</span><i /></span>
          <span className="brand-copy"><strong>LexAudit</strong><span>FINANCIAL INTELLIGENCE</span></span>
        </a>
        <div className="public-header-actions">
          <button className="button secondary" type="button" onClick={() => { setMode('signin'); setError('') }}>
            Sign in
          </button>
          <button className="button primary" type="button" onClick={() => { setMode('signup'); setError('') }}>
            Create account
          </button>
        </div>
      </header>

      {mode === 'landing' ? (
        <section className="public-hero">
          <div className="public-hero-copy">
            <span className="hero-kicker">FINANCIAL COMPLAINT RISK INTELLIGENCE</span>
            <h1>From complaint signals<br />to reviewable evidence.</h1>
            <p>
              Keep live customer submissions separate from historical CFPB reference data.
              Connect model signals to official regulatory sources, with human review at every step.
            </p>
            <div className="hero-actions">
              <button className="button primary" type="button" onClick={() => { setMode('signup'); setError('') }}>
                Create an analyst account
              </button>
              <button className="button secondary" type="button" onClick={() => { setMode('signin'); setError('') }}>
                Sign in to LexAudit
              </button>
            </div>
            <div className="public-assurances">
              <span>Role-controlled access</span>
              <span>Source-grounded evidence</span>
              <span>Human review required</span>
            </div>
          </div>
          <div className="public-hero-card" aria-label="LexAudit evidence workflow">
            <div><span>01</span><strong>Live complaint</strong><small>Private, access-scoped record</small></div>
            <i />
            <div><span>02</span><strong>Decision support</strong><small>Existing model and local NLP</small></div>
            <i />
            <div><span>03</span><strong>Verified evidence</strong><small>Official regulatory sources</small></div>
            <i />
            <div><span>04</span><strong>Human review</strong><small>Auditable reviewer decision</small></div>
          </div>
        </section>
      ) : (
        <section className="auth-card" aria-labelledby="auth-title">
          <span className="section-eyebrow">{mode === 'signup' ? 'ANALYST ACCESS' : 'SECURE WORKSPACE'}</span>
          <h1 id="auth-title">{mode === 'signup' ? 'Create your account' : 'Welcome back'}</h1>
          <p>{mode === 'signup'
            ? 'Public registration creates a standard analyst account. Privileged roles are assigned by an administrator.'
            : 'Sign in with your email and password to access authorized complaint records.'}</p>
          {error && <div className="alert error" role="alert">{error}</div>}
          {notice && <div className="alert success" role="status">{notice}</div>}
          <form onSubmit={submit} className="auth-form">
            {mode === 'signup' && (
              <label>
                Name
                <input
                  autoComplete="name"
                  value={fullName}
                  onChange={(event) => setFullName(event.target.value)}
                  maxLength={120}
                />
              </label>
            )}
            <label>
              Work email
              <input
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                maxLength={255}
              />
            </label>
            <label>
              Password
              <input
                type="password"
                autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                minLength={mode === 'signup' ? 12 : 1}
                maxLength={128}
              />
              {mode === 'signup' && <small>Use at least 12 characters.</small>}
            </label>
            <button className="button primary full" type="submit" disabled={busy}>
              {busy ? 'Please wait…' : mode === 'signup' ? 'Create analyst account' : 'Sign in'}
            </button>
          </form>
          <div className="auth-switch">
            {mode === 'signup' ? 'Already have an account?' : 'New to LexAudit?'}
            <button type="button" onClick={() => {
              setMode(mode === 'signup' ? 'signin' : 'signup')
              setError('')
              setNotice('')
            }}>
              {mode === 'signup' ? 'Sign in' : 'Create an account'}
            </button>
          </div>
        </section>
      )}
      <footer className="public-footer">
        <span>LexAudit-BFSI · Financial Complaint Risk Intelligence</span>
        <span>Decision support only · Human oversight required</span>
      </footer>
    </main>
  )
}
