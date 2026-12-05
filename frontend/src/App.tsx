import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Icon, MetricCard, StatusPill, EmptyState, PanelHeading, DistributionBars } from './components/DesignSystem'
import { Sidebar, Topbar, type AppPage, type NavigationItem } from './components/AppNavigation'
import { PublicAuthPage, type AuthenticatedUser } from './components/PublicAuthPage'
import './App.css'
import './DesignSystem.css'

type Complaint = {
  id: number
  external_id?: string | null
  title?: string
  submitted_at?: string | null
  product?: string | null
  issue?: string | null
  company?: string | null
  state?: string | null
  organization_name?: string | null
  analysis_status?: string | null
}

type ComplaintDetail = Complaint & {
  details: string
  narrative?: string | null
  is_owner: boolean
  analysis_job_id?: string | null
  sub_product?: string | null
  sub_issue?: string | null
  submitted_via?: string | null
  timely_response?: string | null
  company_response?: string | null
}

type NarrativeFindings = {
  narrative_availability: 'available' | 'not_publicly_available' | 'available_not_in_local_sample' | 'not_in_source_snapshot'
  message: string
  source_product: string | null
  source_issue: string | null
  predicted_product: string | null
  predicted_issue: string | null
  important_keywords: string[]
  model_name: string
  model_version: string | null
  model_limitations: string[]
}

type ComplaintFilters = {
  q: string
  product: string
  issue: string
  company: string
  state: string
  date_from: string
  date_to: string
}

type ComplaintSearchResult = {
  items: Complaint[]
  total: number
  total_is_exact?: boolean
  skip: number
  limit: number
  sort_by: ComplaintSortBy
  sort_dir: 'asc' | 'desc'
}

type ComplaintSortBy = 'id' | 'submitted_at' | 'product' | 'issue' | 'company' | 'state'

type ComplaintFilterOptions = {
  products: string[]
  states: string[]
}

type ReviewStats = {
  total_audits: number
  completed_audits: number
  abstained_audits: number
  reviewed_audits: number
  pending_reviews: number
  decisions_breakdown: Record<string, number>
}

type Evidence = {
  document: string
  section: string
  citation_id: string
  relevance: string
  evidence_quote: string
  source_url?: string | null
  snapshot_date?: string | null
  effective_date?: string | null
  amendment_date?: string | null
  issue_date?: string | null
}

type RegulatorySearchResult = {
  chunk_id: string
  document?: string | null
  section?: string | null
  content: string
  source_url: string
  snapshot_date?: string | null
  effective_date?: string | null
}

type RegulatorySearchReport = {
  mode: 'retrieval_only'
  query: string
  disclaimer: string
  llm_analysis_performed: false
  human_review_required: true
  results: RegulatorySearchResult[]
}

type Report = {
  summary: string
  analysis_status: 'completed' | 'abstained'
  relevant_regulations: Evidence[]
  observations: string[]
  missing_information: string[]
  limitations: string[]
  human_review_required: boolean
  human_review_questions: string[]
  abstention_reason?: string | null
  workflow_status?: 'completed' | 'partial'
  complaint_summary?: {
    complaint_id: number
    date_received?: string | null
    title?: string | null
    details?: string | null
    product?: string | null
    sub_product?: string | null
    issue?: string | null
    sub_issue?: string | null
    company?: string | null
    state?: string | null
    submitted_via?: string | null
  }
  prediction?: RiskPrediction | null
  narrative_findings?: NarrativeFindings | null
  module_statuses?: {
    ml: { status: string; message: string }
    narrative: { status: string; message: string }
    regulatory: { status: string; message: string }
    citations: { status: string; message: string }
  }
  citation_validation_status?: 'validated' | 'failed' | 'not_applicable' | 'unavailable'
  human_review_recommendation?: string
}

type Audit = {
  id: number
  complaint_id?: number | null
  status: string
  provider?: string | null
  corpus_snapshot?: string | null
  created_at?: string | null
  report: Report
}

type Review = {
  id: number
  audit_run_id: number
  reviewer: string
  decision: string
  comments?: string | null
  created_at?: string | null
}

type PredictionInput = {
  date_received: string
  product: string
  sub_product: string
  issue: string
  sub_issue: string
  company: string
  state: string
  submitted_via: string
}

type RiskPrediction = {
  analysis_id?: number | null
  model_name: string
  model_version: string
  target: string
  score_label: string
  untimely_response_score: number
  predicted_outcome: string
  threshold: number
  operating_mode?: string
  calibration_applied: boolean
  explanation_method?: string | null
  explanation_status: 'available' | 'unavailable'
  explanation_message: string
  top_factors?: Array<{
    feature: string
    value: string
    shap_value: number
    direction: 'increases_risk' | 'decreases_risk'
  }>
  model_limitations: string[]
  interpretation: string
}

type TriageResult = {
  id: number
  complaint_id: number
  provider?: string | null
  report: Report
}

type TriageJobStatus = {
  job_id: string
  complaint_id: number
  status: 'queued' | 'running' | 'completed' | 'failed'
  stage: string
  error?: string | null
  result?: TriageResult | null
}

type LiveStats = {
  total_submitted_complaints: number
  pending_reviews: number
  high_risk_complaints: number
  completed_analyses: number
  monthly_trends: Array<{ label: string; count: number }>
  recent_activity: Complaint[]
}

type HistoricalStats = {
  data_label: string
  total_records: number
  total_is_exact: boolean
  min_date?: string | null
  max_date?: string | null
  top_products: Array<{ label: string; count: number }>
  top_issues: Array<{ label: string; count: number }>
  yearly_counts: Array<{ label: string; count: number }>
}

type HistoricalComplaint = {
  id: number
  external_id?: string | null
  date_received?: string | null
  product?: string | null
  issue?: string | null
  company?: string | null
  state?: string | null
}

type ProviderStatus = {
  provider: string
  model: string
  available: boolean
  status: 'available' | 'unavailable' | 'unconfigured'
  message: string
}

function emptyPredictionInput(): PredictionInput {
  return {
    date_received: '',
    product: '',
    sub_product: '',
    issue: '',
    sub_issue: '',
    company: '',
    state: '',
    submitted_via: '',
  }
}

const API = import.meta.env.VITE_API_BASE_URL || '/api'

const EMPTY_COMPLAINT_FILTERS: ComplaintFilters = {
  q: '',
  product: '',
  issue: '',
  company: '',
  state: '',
  date_from: '',
  date_to: '',
}

class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

async function api<T>(
  path: string,
  options: RequestInit = {},
  _sessionHint?: string,
): Promise<T> {
  const headers = new Headers(options.headers)
  if (options.body) headers.set('Content-Type', 'application/json')

  const response = await fetch(`${API}${path}`, {
    ...options,
    headers,
    credentials: 'include',
  })

  const body = await response.text()
  let data: unknown = null

  if (body) {
    try {
      data = JSON.parse(body)
    } catch {
      data = body
    }
  }

  if (!response.ok) {
    const detail =
      typeof data === 'object' && data !== null && 'detail' in data
        ? String((data as { detail: unknown }).detail)
        : `Request failed (${response.status})`
    throw new ApiError(detail, response.status)
  }

  return data as T
}

function dateText(value?: string | null) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function downloadFile(name: string, content: string, type: string) {
  const blob = new Blob([content], { type })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  URL.revokeObjectURL(url)
}

function App() {
  const [page, setPage] = useState<AppPage>('dashboard')
  const [complaints, setComplaints] = useState<Complaint[]>([])
  const [complaintPage, setComplaintPage] = useState<ComplaintSearchResult | null>(null)
  const [liveStats, setLiveStats] = useState<LiveStats | null>(null)
  const [historicalStats, setHistoricalStats] = useState<HistoricalStats | null>(null)
  const [historicalSearchQuery, setHistoricalSearchQuery] = useState('')
  const [historicalRows, setHistoricalRows] = useState<HistoricalComplaint[]>([])
  const [historicalSearchTotal, setHistoricalSearchTotal] = useState(0)
  const [historicalSearchLoading, setHistoricalSearchLoading] = useState(false)
  const [filterOptions, setFilterOptions] = useState<ComplaintFilterOptions>({ products: [], states: [] })
  const [complaintFilters, setComplaintFilters] = useState<ComplaintFilters>(EMPTY_COMPLAINT_FILTERS)
  const [appliedComplaintFilters, setAppliedComplaintFilters] = useState<ComplaintFilters>(EMPTY_COMPLAINT_FILTERS)
  const [complaintSkip, setComplaintSkip] = useState(0)
  const [complaintLimit, setComplaintLimit] = useState(50)
  const [complaintSortBy, setComplaintSortBy] = useState<ComplaintSortBy>('submitted_at')
  const [complaintSortDir, setComplaintSortDir] = useState<'asc' | 'desc'>('desc')
  const [complaintLoading, setComplaintLoading] = useState(false)
  const [advancedFiltersOpen, setAdvancedFiltersOpen] = useState(true)
  const [selectedComplaintIds, setSelectedComplaintIds] = useState<number[]>([])
  const [selectedComplaintDetails, setSelectedComplaintDetails] = useState<ComplaintDetail | null>(null)
  const [selectedComplaintAnalyses, setSelectedComplaintAnalyses] = useState<TriageResult[]>([])
  const [detailLoading, setDetailLoading] = useState(false)
  const detailRequest = useRef(0)
  const complaintSearchRequest = useRef(0)
  const [audits, setAudits] = useState<Audit[]>([])
  const [reviewStats, setReviewStats] = useState<ReviewStats | null>(null)
  const [auditSkip, setAuditSkip] = useState(0)
  const [auditPageSize, setAuditPageSize] = useState(50)
  const [authUser, setAuthUser] = useState<AuthenticatedUser | null>(null)
  const [authInitializing, setAuthInitializing] = useState(true)
  const [authError, setAuthError] = useState('')
  const token = authUser ? 'cookie-session' : ''
  const authRole = authUser?.role || ''
  const [health, setHealth] = useState('Checking')
  const [providerStatus, setProviderStatus] = useState<ProviderStatus | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [reviewSearch, setReviewSearch] = useState('')
  const [reviewFilter, setReviewFilter] = useState<'all' | 'pending' | 'completed' | 'abstained'>('all')
  const [reviewSortBy, setReviewSortBy] = useState<'newest' | 'oldest' | 'status'>('newest')
  const [selectedReviewIds, setSelectedReviewIds] = useState<number[]>([])
  const [reviewColumnsOpen, setReviewColumnsOpen] = useState(false)
  const [reviewColumns, setReviewColumns] = useState({
    complaint: true,
    summary: true,
    status: true,
    citations: true,
    decision: true,
    created: true,
  })
  const [reportSearch, setReportSearch] = useState('')
  const [reportStatusFilter, setReportStatusFilter] = useState<'all' | 'completed' | 'abstained'>('all')
  const [reportDetailId, setReportDetailId] = useState<number | null>(null)
  const [reviewDetailId, setReviewDetailId] = useState<number | null>(null)
  const [selectedComplaint, setSelectedComplaint] = useState('')
  const [complaintText, setComplaintText] = useState('')
  const [product, setProduct] = useState('')
  const [issue, setIssue] = useState('')
  const [searchResults, setSearchResults] = useState<RegulatorySearchReport | null>(null)
  const [triageResult, setTriageResult] = useState<TriageResult | null>(null)
  const [triageStage, setTriageStage] = useState('')
  const [reviewComments, setReviewComments] = useState<Record<number, string>>({})
  const [reviewDecisions, setReviewDecisions] = useState<Record<number, string>>({})
  const [reviews, setReviews] = useState<Review[]>([])
  const [predictionComplaintId, setPredictionComplaintId] = useState('')
  const [predictionInput, setPredictionInput] = useState<PredictionInput>(
    emptyPredictionInput,
  )
  const [predictionMode, setPredictionMode] = useState<'balanced_f1' | 'high_recall_triage'>('balanced_f1')
  const [prediction, setPrediction] = useState<RiskPrediction | null>(null)
  const [newComplaint, setNewComplaint] = useState({
    title: '',
    details: '',
    narrative: '',
    product: '',
    issue: '',
    company: '',
    state: '',
  })
  const [adminUsers, setAdminUsers] = useState<Array<{ email: string; full_name: string | null; role: string; is_active: boolean }>>([])
  const [organizations, setOrganizations] = useState<Array<{ name: string; is_active: boolean }>>([])
  const [organizationName, setOrganizationName] = useState('')
  const [memberEmail, setMemberEmail] = useState('')
  const [memberOrganizationName, setMemberOrganizationName] = useState('')
  const [roleEmail, setRoleEmail] = useState('')
  const [roleToAssign, setRoleToAssign] = useState<'analyst' | 'reviewer'>('reviewer')
  const [assignmentComplaintId, setAssignmentComplaintId] = useState('')
  const [assignmentReviewerEmail, setAssignmentReviewerEmail] = useState('')

  useEffect(() => {
    let active = true
    void api<AuthenticatedUser>('/auth/me')
      .then((user) => {
        if (active) setAuthUser(user)
      })
      .catch((authFailure) => {
        if (active && !(authFailure instanceof ApiError && authFailure.status === 401)) {
          setAuthError(authFailure instanceof Error ? authFailure.message : 'Session status is unavailable.')
        }
      })
      .finally(() => {
        if (active) setAuthInitializing(false)
      })
    return () => { active = false }
  }, [])

  const loadData = useCallback(async () => {
    if (!authUser) return
    try {
      const [statsResult, healthResult, filterResult] = await Promise.all([
        api<LiveStats>('/complaints/stats'),
        api<{ status: string }>('/health/database'),
        api<ComplaintFilterOptions>('/complaints/filters'),
      ])
      setLiveStats(statsResult)
      setFilterOptions(filterResult)
      setHealth(healthResult.status)
      setError('')

      if (token.trim() && authRole !== 'analyst') {
        try {
          const [auditRows, reviewRows, stats] = await Promise.all([
            api<Audit[]>(
              `/reviews/audits?skip=${auditSkip}&limit=${auditPageSize}`,
              {},
              token.trim(),
            ),
            api<Review[]>(
              '/reviews/decisions?skip=0&limit=200',
              {},
              token.trim(),
            ),
            api<ReviewStats>('/reviews/stats', {}, token.trim()),
          ])
          setAudits(auditRows)
          setReviews(reviewRows)
          setReviewStats(stats)
        } catch (reviewError) {
          setAudits([])
          setReviews([])
          setReviewStats(null)
          setError(
            `Dashboard loaded, but review access failed: ${
              reviewError instanceof Error ? reviewError.message : 'Authentication error'
            }`,
          )
        }
      } else {
        setAudits([])
        setReviews([])
        setReviewStats(null)
      }
    } catch (loadError) {
      setHealth('Unavailable')
      setError(loadError instanceof Error ? loadError.message : 'API connection failed')
    }
  }, [auditPageSize, auditSkip, authRole, authUser, token])

  const loadComplaints = useCallback(async () => {
    if (!authUser) return
    const requestId = ++complaintSearchRequest.current
    const params = new URLSearchParams({
      skip: String(complaintSkip),
      limit: String(complaintLimit),
      sort_by: complaintSortBy,
      sort_dir: complaintSortDir,
    })
    Object.entries(appliedComplaintFilters).forEach(([key, value]) => {
      if (value.trim()) params.set(key, value.trim())
    })

    setComplaintLoading(true)
    try {
      const result = await api<ComplaintSearchResult>(`/complaints/search?${params}`)
      if (requestId === complaintSearchRequest.current) {
        setComplaintPage(result)
        setComplaints(result.items)
        setSelectedComplaintIds([])
      }
    } catch (loadError) {
      if (requestId === complaintSearchRequest.current) {
        setError(loadError instanceof Error ? loadError.message : 'Complaint search failed')
      }
    } finally {
      if (requestId === complaintSearchRequest.current) setComplaintLoading(false)
    }
  }, [appliedComplaintFilters, authUser, complaintLimit, complaintSkip, complaintSortBy, complaintSortDir])

  useEffect(() => {
    let active = true
    void Promise.resolve().then(() => {
      if (active) void loadData()
    })
    return () => {
      active = false
    }
  }, [loadData])

  useEffect(() => {
    void Promise.resolve().then(() => loadComplaints())
  }, [loadComplaints])

  useEffect(() => {
    if (!token.trim()) return

    let active = true
    void api<ProviderStatus>(
      '/regulatory/provider-status',
      {},
      token.trim(),
    ).then((status) => {
      if (active) setProviderStatus(status)
    }).catch((statusError: unknown) => {
      if (active) {
        setProviderStatus({
          provider: 'local',
          model: '',
          available: false,
          status: 'unavailable',
          message: statusError instanceof Error
            ? statusError.message
            : 'Could not check the local model status.',
        })
      }
    })

    return () => {
      active = false
    }
  }, [token])

  useEffect(() => {
    if (!authUser || page !== 'historical') return
    let active = true
    void api<HistoricalStats>('/historical/analytics')
      .then((stats) => { if (active) setHistoricalStats(stats) })
      .catch((historyError) => {
        if (active) setError(historyError instanceof Error ? historyError.message : 'Historical analytics unavailable.')
      })
    return () => { active = false }
  }, [authUser, page])

  useEffect(() => {
    if (!authUser || authRole !== 'admin' || page !== 'admin') return
    let active = true
    void Promise.all([
      api<Array<{ email: string; full_name: string | null; role: string; is_active: boolean }>>('/admin/users'),
      api<Array<{ name: string; is_active: boolean }>>('/admin/organizations'),
    ]).then(([users, organizationRows]) => {
      if (active) {
        setAdminUsers(users)
        setOrganizations(organizationRows)
      }
    }).catch((adminError) => {
      if (active) setError(adminError instanceof Error ? adminError.message : 'Administrative data unavailable.')
    })
    return () => { active = false }
  }, [authRole, authUser, page])

  const completedAudits = reviewStats?.completed_audits ?? audits.filter((item) => item.status === 'completed').length
  const abstainedAudits = reviewStats?.abstained_audits ?? audits.filter((item) => item.status === 'abstained').length
  const pendingReviews = reviewStats?.pending_reviews ?? audits.filter(
    (item) => !reviews.some((review) => review.audit_run_id === item.id),
  ).length
  const filteredAudits = useMemo(() => {
    const term = reviewSearch.trim().toLowerCase()
    const rows = audits.filter((audit) => {
      const decision = reviews.find((review) => review.audit_run_id === audit.id)
      const matchesStatus =
        reviewFilter === 'all' ||
        (reviewFilter === 'pending' && !decision) ||
        audit.status === reviewFilter
      const matchesSearch =
        !term ||
        [audit.id, audit.complaint_id, audit.status, audit.report?.summary]
          .filter(Boolean)
          .join(' ')
          .toLowerCase()
          .includes(term)
      return matchesStatus && matchesSearch
    })

    return rows.sort((a, b) => {
      if (reviewSortBy === 'status') return a.status.localeCompare(b.status)
      const delta = new Date(a.created_at || 0).getTime() - new Date(b.created_at || 0).getTime()
      return reviewSortBy === 'oldest' ? delta : -delta
    })
  }, [audits, reviewFilter, reviewSearch, reviewSortBy, reviews])
  const filteredReportAudits = useMemo(() => {
    const term = reportSearch.trim().toLowerCase()
    return audits.filter((audit) => {
      const matchesStatus = reportStatusFilter === 'all' || audit.status === reportStatusFilter
      const matchesSearch =
        !term ||
        [audit.id, audit.complaint_id, audit.status, audit.report?.summary]
          .filter(Boolean)
          .join(' ')
          .toLowerCase()
          .includes(term)
      return matchesStatus && matchesSearch
    })
  }, [audits, reportSearch, reportStatusFilter])

  const complaintHasFilters = Object.values(appliedComplaintFilters).some((value) => value.trim())
  const complaintTotal = complaintHasFilters
    ? complaintPage?.total ?? 0
    : liveStats?.total_submitted_complaints ?? complaintPage?.total ?? 0
  const complaintTotalExact = complaintHasFilters
    ? complaintPage?.total_is_exact ?? true
    : complaintPage?.total_is_exact ?? true
  const complaintLastPage = Math.max(0, Math.ceil(complaintTotal / complaintLimit) - 1)

  function navigateTo(target: AppPage) {
    setPage(target)
    setMobileNavOpen(false)
    setError('')
  }

  function refreshWorkspace() {
    void Promise.all([loadData(), loadComplaints()])
  }

  function applyComplaintFilters() {
    setComplaintSkip(0)
    setAppliedComplaintFilters({ ...complaintFilters })
  }

  function clearComplaintFilters() {
    setComplaintFilters(EMPTY_COMPLAINT_FILTERS)
    setComplaintSkip(0)
    setAppliedComplaintFilters(EMPTY_COMPLAINT_FILTERS)
  }

  function removeComplaintFilter(key: keyof ComplaintFilters) {
    const updated = { ...appliedComplaintFilters, [key]: '' }
    setComplaintFilters((current) => ({ ...current, [key]: '' }))
    setComplaintSkip(0)
    setAppliedComplaintFilters(updated)
  }

  function changeComplaintSort(sortBy: ComplaintSortBy) {
    if (sortBy === complaintSortBy) {
      setComplaintSortDir((direction) => direction === 'asc' ? 'desc' : 'asc')
    } else {
      setComplaintSortBy(sortBy)
      setComplaintSortDir(sortBy === 'submitted_at' || sortBy === 'id' ? 'desc' : 'asc')
    }
  }

  async function loadComplaintDetails(id: number) {
    const requestId = ++detailRequest.current
    setDetailLoading(true)
    setSelectedComplaintDetails(null)
    setSelectedComplaintAnalyses([])
    setError('')
    try {
      const [detail, analyses] = await Promise.all([
        api<ComplaintDetail>(`/complaints/${id}`),
        api<TriageResult[]>(`/complaints/${id}/analyses`),
      ])
      if (requestId === detailRequest.current) {
        setSelectedComplaintDetails(detail)
        setSelectedComplaintAnalyses(analyses)
      }
    } catch (detailError) {
      if (requestId === detailRequest.current) {
        setError(detailError instanceof Error ? detailError.message : 'Complaint details could not be loaded')
      }
    } finally {
      if (requestId === detailRequest.current) setDetailLoading(false)
    }
  }

  function toggleComplaintSelection(id: number) {
    setSelectedComplaintIds((previous) =>
      previous.includes(id) ? previous.filter((selected) => selected !== id) : [...previous, id],
    )
  }

  function toggleCurrentPageSelection() {
    const pageIds = complaints.map((item) => item.id)
    const allSelected = pageIds.length > 0 && pageIds.every((id) => selectedComplaintIds.includes(id))
    setSelectedComplaintIds((previous) =>
      allSelected
        ? previous.filter((id) => !pageIds.includes(id))
        : [...new Set([...previous, ...pageIds])],
    )
  }

  function toggleReviewSelection(id: number) {
    setSelectedReviewIds((previous) =>
      previous.includes(id) ? previous.filter((selected) => selected !== id) : [...previous, id],
    )
  }

  function toggleAllReviewSelection() {
    const pageIds = filteredAudits.map((audit) => audit.id)
    const allSelected = pageIds.length > 0 && pageIds.every((id) => selectedReviewIds.includes(id))
    setSelectedReviewIds((previous) =>
      allSelected
        ? previous.filter((id) => !pageIds.includes(id))
        : [...new Set([...previous, ...pageIds])],
    )
  }

  function exportSelectedComplaints() {
    const selected = complaints.filter((item) => selectedComplaintIds.includes(item.id))
    if (selected.length === 0) return
    const quote = (value: unknown) => {
      const text = String(value ?? '')
      const safeText = /^[\t\r\n ]*[=+\-@]/.test(text) ? `'${text}` : text
      return `"${safeText.replace(/"/g, '""')}"`
    }
    const columns: Array<keyof Complaint> = [
      'id', 'title', 'submitted_at', 'product', 'issue', 'company', 'state',
    ]
    const csv = [
      columns.map(quote).join(','),
      ...selected.map((item) => columns.map((column) => quote(item[column])).join(',')),
    ].join('\n')
    downloadFile('lexaudit-selected-complaints.csv', csv, 'text/csv;charset=utf-8')
  }

  async function logout() {
    setLoading(true)
    setError('')
    setNotice('')
    let logoutError = ''
    try {
      await api<void>('/auth/logout', { method: 'POST' })
    } catch (authError) {
      logoutError = authError instanceof Error ? authError.message : 'Server logout failed'
    } finally {
      setAuthUser(null)
      setProviderStatus(null)
      setAudits([])
      setReviews([])
      setReviewStats(null)
      setLiveStats(null)
      setPage('dashboard')
      setLoading(false)
    }
    if (logoutError) {
      setError(`Local session cleared, but server logout failed: ${logoutError}`)
    } else {
      setNotice('Signed out.')
    }
  }

  function selectComplaint(value: string) {
    setSelectedComplaint(value)
    setTriageResult(null)
    setTriageStage('')
    const item = complaints.find((row) => String(row.id) === value)
    if (!item) return
    setProduct(item.product || '')
    setIssue(item.issue || '')
    setComplaintText('')
  }

  function selectPredictionComplaint(value: string) {
    setPredictionComplaintId(value)
    setPrediction(null)
    const item = complaints.find((row) => String(row.id) === value)
    if (!item) {
      setPredictionInput(emptyPredictionInput())
      return
    }
    setPredictionInput({
      ...emptyPredictionInput(),
      date_received: item.submitted_at?.slice(0, 10) || '',
      product: item.product || '',
      issue: item.issue || '',
      company: item.company || '',
      state: item.state || '',
    })
  }

  function updatePredictionField(field: keyof PredictionInput, value: string) {
    setPredictionInput((current) => ({ ...current, [field]: value }))
    setPrediction(null)
  }

  async function runPrediction(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setNotice('')
    setPrediction(null)

    try {
      const payload: Record<string, unknown> = Object.fromEntries(
        Object.entries(predictionInput).map(([field, value]) => [
          field,
          value.trim() || null,
        ]),
      )
      payload.operating_mode = predictionMode
      if (predictionComplaintId) payload.complaint_id = Number(predictionComplaintId)
      const result = await api<RiskPrediction>('/predictions/', {
        method: 'POST',
        body: JSON.stringify(payload),
      }, token.trim())
      setPrediction(result)
      setNotice('Outcome estimate generated from the supplied metadata. Human review is required.')
    } catch (predictionError) {
      setError(
        predictionError instanceof Error
          ? predictionError.message
          : 'Prediction request failed',
      )
    } finally {
      setLoading(false)
    }
  }

  async function pollLiveAnalysis(jobId: string): Promise<TriageResult> {
    const deadline = Date.now() + 180_000
    let job = await api<TriageJobStatus>(`/complaints/analysis/jobs/${encodeURIComponent(jobId)}`)
    while (job.status === 'queued' || job.status === 'running') {
      setTriageStage(job.stage)
      if (Date.now() >= deadline) {
        throw new Error('Analysis is still running. You can reopen this complaint and check its saved analysis.')
      }
      await new Promise((resolve) => window.setTimeout(resolve, 1000))
      job = await api<TriageJobStatus>(`/complaints/analysis/jobs/${encodeURIComponent(jobId)}`)
    }
    if (job.status === 'failed') {
      throw new Error(job.error || 'Complaint analysis failed.')
    }
    if (!job.result) {
      throw new Error('Analysis completed without a saved result.')
    }
    setTriageResult(job.result)
    setTriageStage('Analysis saved for human review.')
    setNotice(`Integrated analysis #${job.result.id} was saved for human review.`)
    return job.result
  }

  async function submitNewComplaint(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setNotice('')
    setTriageResult(null)
    setTriageStage('Saving complaint and starting analysis…')
    try {
      const created = await api<ComplaintDetail>('/complaints/', {
        method: 'POST',
        body: JSON.stringify({
          ...newComplaint,
          narrative: newComplaint.narrative.trim() || null,
          product: newComplaint.product.trim() || null,
          issue: newComplaint.issue.trim() || null,
          company: newComplaint.company.trim() || null,
          state: newComplaint.state.trim() || null,
        }),
      })
      setNewComplaint({
        title: '',
        details: '',
        narrative: '',
        product: '',
        issue: '',
        company: '',
        state: '',
      })
      setSelectedComplaint(String(created.id))
      setNotice(`Complaint #${created.id} was submitted. Analysis is running.`)
      await Promise.all([loadComplaints(), loadData()])
      if (created.analysis_job_id) {
        await pollLiveAnalysis(created.analysis_job_id)
        navigateTo('analysis')
      } else {
        setTriageStage('')
      }
    } catch (submissionError) {
      setError(submissionError instanceof Error ? submissionError.message : 'Complaint submission failed.')
      setTriageStage('')
    } finally {
      setLoading(false)
    }
  }

  async function searchHistoricalComplaints(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const term = historicalSearchQuery.trim()
    if (!term) {
      setError('Enter a search term to explicitly retrieve historical CFPB records.')
      return
    }
    setHistoricalSearchLoading(true)
    setError('')
    try {
      const result = await api<{
        items: HistoricalComplaint[]
        total: number
        skip: number
        limit: number
        sort_by: string
        sort_dir: string
      }>(`/historical/complaints/search?q=${encodeURIComponent(term)}&limit=25`)
      setHistoricalRows(result.items)
      setHistoricalSearchTotal(result.total)
    } catch (historyError) {
      setError(historyError instanceof Error ? historyError.message : 'Historical complaint search failed.')
    } finally {
      setHistoricalSearchLoading(false)
    }
  }

  async function runIntegratedAnalysis(complaintId: string | number = selectedComplaint) {
    if (!complaintId) {
      setError('Select one of your authorized live complaints before running the integrated workflow.')
      return
    }

    setSelectedComplaint(String(complaintId))
    setLoading(true)
    setError('')
    setNotice('')
    setSearchResults(null)
    setTriageResult(null)
    setTriageStage('Starting the integrated workflow…')

    try {
      const request = await api<TriageJobStatus>(
        `/complaints/${encodeURIComponent(complaintId)}/analysis/jobs`,
        {
          method: 'POST',
          body: JSON.stringify({
            operating_mode: predictionMode,
          }),
        },
        token.trim(),
      )

      await pollLiveAnalysis(request.job_id)
      await loadData()
    } catch (triageError) {
      setError(
        triageError instanceof Error
          ? triageError.message
          : 'Integrated complaint analysis failed',
      )
    } finally {
      setLoading(false)
    }
  }

  async function runRetrievalOnly() {
    const query = [complaintText, product, issue]
      .map((value) => value.trim())
      .filter(Boolean)
      .join(' ')
    setLoading(true)
    setError('')
    setNotice('')
    setSearchResults(null)
    setTriageResult(null)

    try {
      const result = await api<RegulatorySearchReport>('/regulatory/search', {
        method: 'POST',
        body: JSON.stringify({ query }),
      }, token.trim())
      setSearchResults(result)
      setNotice('Retrieved official source passages only. No AI analysis was performed.')
    } catch (searchError) {
      setError(
        searchError instanceof Error
          ? searchError.message
          : 'Regulatory search failed',
      )
    } finally {
      setLoading(false)
    }
  }

  async function submitReview(auditId: number) {
    if (!token.trim()) {
      setError('Sign in with an authorized reviewer or administrator account before submitting a decision.')
      return
    }

    const decision = reviewDecisions[auditId] || 'needs_information'
    setLoading(true)
    setError('')
    setNotice('')

    try {
      const result = await api<{
        id: number
        message: string
        audit_run_id: number
        reviewer: string
        decision: string
        comments?: string
        created_at?: string | null
      }>(
        `/reviews/audits/${auditId}/decision`,
        {
          method: 'POST',
          body: JSON.stringify({
            decision,
            comments: reviewComments[auditId] || null,
          }),
        },
        token.trim(),
      )

      setReviews((previous) => [
        ...previous.filter((item) => item.id !== result.id),
        result,
      ])
      setNotice(result.message)
      await loadData()
    } catch (reviewError) {
      setError(reviewError instanceof Error ? reviewError.message : 'Review failed')
    } finally {
      setLoading(false)
    }
  }

  async function updateUserRole(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setNotice('')
    try {
      await api('/admin/users/role', {
        method: 'PATCH',
        body: JSON.stringify({ email: roleEmail, role: roleToAssign }),
      })
      setNotice(`Updated access role for ${roleEmail}.`)
      setAdminUsers(await api('/admin/users'))
    } catch (adminError) {
      setError(adminError instanceof Error ? adminError.message : 'Role update failed.')
    } finally {
      setLoading(false)
    }
  }

  async function createOrganization(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setNotice('')
    try {
      await api('/admin/organizations', {
        method: 'POST',
        body: JSON.stringify({ name: organizationName }),
      })
      setOrganizationName('')
      setOrganizations(await api('/admin/organizations'))
      setNotice('Organization created.')
    } catch (adminError) {
      setError(adminError instanceof Error ? adminError.message : 'Organization creation failed.')
    } finally {
      setLoading(false)
    }
  }

  async function addOrganizationMember(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setNotice('')
    try {
      await api('/admin/organizations/members', {
        method: 'POST',
        body: JSON.stringify({ email: memberEmail, organization_name: memberOrganizationName }),
      })
      setNotice(`Added ${memberEmail} to ${memberOrganizationName}.`)
      setMemberEmail('')
    } catch (adminError) {
      setError(adminError instanceof Error ? adminError.message : 'Organization membership update failed.')
    } finally {
      setLoading(false)
    }
  }

  async function assignReviewer(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setNotice('')
    try {
      await api(`/admin/complaints/${encodeURIComponent(assignmentComplaintId)}/assignments`, {
        method: 'POST',
        body: JSON.stringify({ reviewer_email: assignmentReviewerEmail }),
      })
      setNotice(`Assigned ${assignmentReviewerEmail} to live complaint #${assignmentComplaintId}.`)
      setAssignmentReviewerEmail('')
    } catch (adminError) {
      setError(adminError instanceof Error ? adminError.message : 'Reviewer assignment failed.')
    } finally {
      setLoading(false)
    }
  }

  function exportJSON() {
    const exportRows = filteredReportAudits.map((audit) => ({
      ...audit,
      reviews: reviews.filter((review) => review.audit_run_id === audit.id),
    }))
    downloadFile(
      'lexaudit-audit-reports.json',
      JSON.stringify(exportRows, null, 2),
      'application/json',
    )
  }

  function exportSelectedReviewReports() {
    const exportRows = audits
      .filter((audit) => selectedReviewIds.includes(audit.id))
      .map((audit) => ({
        ...audit,
        reviews: reviews.filter((review) => review.audit_run_id === audit.id),
      }))
    if (exportRows.length === 0) return
    downloadFile(
      'lexaudit-selected-audits.json',
      JSON.stringify(exportRows, null, 2),
      'application/json',
    )
  }

  function exportCSV() {
    const quote = (value: unknown) => {
      const text = String(value ?? '')
      const safeText = /^[\t\r\n ]*[=+\-@]/.test(text) ? `'${text}` : text
      return `"${safeText.replace(/"/g, '""')}"`
    }
    const rows = [
      [
        'Audit ID',
        'Complaint ID',
        'Status',
        'Created',
        'Summary',
        'Citation Count',
        'Corpus Snapshot',
        'Latest Review Decision',
        'Reviewer',
        'Review Comments',
        'Reviewed At',
      ],
      ...filteredReportAudits.map((audit) => {
        const latestReview = reviews.find(
          (review) => review.audit_run_id === audit.id,
        )
        return [
          audit.id,
          audit.complaint_id,
          audit.status,
          audit.created_at,
          audit.report?.summary,
          audit.report?.relevant_regulations?.length || 0,
          audit.corpus_snapshot,
          latestReview?.decision,
          latestReview?.reviewer,
          latestReview?.comments,
          latestReview?.created_at,
        ]
      }),
    ]
    downloadFile(
      'lexaudit-audit-reports.csv',
      rows.map((row) => row.map(quote).join(',')).join('\n'),
      'text/csv;charset=utf-8',
    )
  }

  const navigation: NavigationItem[] = [
    { id: 'dashboard', label: 'Overview', icon: 'overview' },
    { id: 'complaints', label: 'Live complaints', icon: 'complaints' },
    { id: 'historical', label: 'Historical analytics', icon: 'database' },
    { id: 'predictions', label: 'Outcome estimate', icon: 'prediction' },
    { id: 'analysis', label: 'Regulatory analysis', icon: 'regulation' },
  ]
  if (authRole === 'reviewer' || authRole === 'admin') {
    navigation.push(
      { id: 'reviews', label: 'Review queue', icon: 'review' },
      { id: 'reports', label: 'Reports', icon: 'reports' },
    )
  }
  if (authRole === 'admin') navigation.push({ id: 'admin', label: 'Administration', icon: 'shield' })
  const pageDescriptions: Record<AppPage, string> = {
    dashboard: 'Live operational activity from complaints you are authorized to access.',
    complaints: 'Submit, search and analyze live complaints within your access scope.',
    historical: 'A separately labeled historical CFPB reference dataset; not operational user data.',
    predictions: 'Estimate response timeliness from supplied complaint metadata.',
    analysis: 'Retrieve official eCFR evidence and review local-model analysis.',
    reviews: 'Inspect assigned live analyses and record auditable human decisions.',
    reports: 'Review and export authorized live analysis records.',
    admin: 'Manage user roles, organizations and reviewer assignments.',
  }
  const title = navigation.find((item) => item.id === page)?.label || 'Overview'

  if (authInitializing) {
    return <main className="auth-loading" role="status">Checking your secure session…</main>
  }
  if (!authUser) {
    return (
      <PublicAuthPage
        initialError={authError}
        onAuthenticated={(user) => {
          setAuthUser(user)
          setAuthError('')
          setError('')
        }}
      />
    )
  }

  return (
    <div className="app-shell">
      <Sidebar
        page={page}
        navigation={navigation}
        health={health}
        email={authUser.email}
        authRole={authRole}
        auditCount={reviewStats?.pending_reviews ?? 0}
        open={mobileNavOpen}
        onNavigate={navigateTo}
        onSessionAction={() => void logout()}
      />

      <main className="main-area">
        <Topbar
          title={title}
          description={pageDescriptions[page]}
          health={health}
          onRefresh={refreshWorkspace}
          onMenu={() => setMobileNavOpen(true)}
          loading={loading || complaintLoading}
        />

        {error && <div className="alert error" role="alert">{error}</div>}
        {notice && <div className="alert success" role="status">{notice}</div>}

        {page === 'dashboard' && (
          <>
            <section className="dashboard-hero">
              <div className="hero-copy">
                <span className="hero-kicker"><Icon name="shield" size={15} /> EVIDENCE-FIRST OPERATIONS</span>
                <h2>Turn complaint signals<br />into reviewable evidence.</h2>
                <p>
                  Submit a live complaint to connect model signals, narrative insights
                  and official regulatory evidence under human review.
                </p>
                <div className="hero-actions">
                  <button className="button hero-primary" onClick={() => navigateTo('complaints')}>
                    Submit a complaint <Icon name="arrow" size={16} />
                  </button>
                  <button className="button hero-secondary" onClick={() => navigateTo('historical')}>
                    View historical reference data
                  </button>
                </div>
              </div>
              <div className="hero-graphic" aria-hidden="true">
                <div className="hero-orbit orbit-one" />
                <div className="hero-orbit orbit-two" />
                <div className="hero-core"><Icon name="database" size={38} /></div>
                <span className="hero-float hero-float-top">LIVE CASES</span>
                <span className="hero-float hero-float-bottom">OFFICIAL eCFR</span>
              </div>
            </section>

            <section className="metric-grid">
              <MetricCard
                label="Total submitted complaints"
                value={liveStats?.total_submitted_complaints ?? '—'}
                detail="Authorized live complaint records"
                icon="complaints"
                tone="teal"
              />
              <MetricCard
                label="Pending human review"
                value={liveStats?.pending_reviews ?? '—'}
                detail="Live analyses without a reviewer decision"
                icon="review"
                tone="amber"
              />
              <MetricCard
                label="High-risk complaints"
                value={liveStats?.high_risk_complaints ?? '—'}
                detail="Latest live model score at or above its threshold"
                icon="prediction"
                tone="blue"
              />
              <MetricCard
                label="Completed analyses"
                value={liveStats?.completed_analyses ?? '—'}
                detail="Persisted live workflow results"
                icon="check"
                tone="lime"
              />
            </section>

            <div className="dashboard-charts">
              <section className="panel">
                <PanelHeading
                  title="Complaint activity"
                  description="Monthly submissions from the live records you are authorized to access."
                  eyebrow="LIVE OPERATIONS"
                />
                <DistributionBars title="Monthly submissions" items={liveStats?.monthly_trends || []} />
                <p className="data-caption">Historical CFPB data is not included in operational totals.</p>
              </section>
            </div>

            <div className="dashboard-bottom">
              <section className="panel">
                <PanelHeading
                  title="Recent complaints"
                  description="Most recent live submissions within your access scope."
                  action={<button className="text-button" onClick={() => navigateTo('complaints')}>Open explorer <Icon name="arrow" size={14} /></button>}
                />
                <ComplaintTable
                  complaints={liveStats?.recent_activity || []}
                  compact
                  onView={(item) => {
                    navigateTo('complaints')
                    void loadComplaintDetails(item.id)
                  }}
                  onAnalyze={(item) => {
                    void runIntegratedAnalysis(item.id)
                  }}
                  onPredict={(item) => {
                    selectPredictionComplaint(String(item.id))
                    navigateTo('predictions')
                  }}
                />
                {(liveStats?.recent_activity.length ?? 0) === 0 && (
                  <EmptyState title="No live complaints yet" description="Submit a complaint to begin the complaint-to-evidence workflow." />
                )}
              </section>
              {(authRole === 'admin' || authRole === 'reviewer') && <section className="panel">
                <PanelHeading
                  title="Recent audit activity"
                  description="Persisted analysis records available to your session."
                  action={<button className="text-button" onClick={() => navigateTo('reviews')}>Review queue <Icon name="arrow" size={14} /></button>}
                />
                {audits.length > 0 ? <AuditTable audits={audits.slice(0, 5)} /> : (
                  <EmptyState
                    title="No live review activity yet"
                    description="Assigned live analyses and reviewer decisions will appear here."
                    icon="review"
                  />
                )}
              </section>}
            </div>
          </>
        )}

        {page === 'historical' && (
          <>
            <section className="historical-banner" role="note">
              <strong>Historical reference data only</strong>
              <span>CFPB records are separate from live submissions, operational counts, review queues and user insights.</span>
            </section>
            <section className="metric-grid">
              <MetricCard
                label="Historical CFPB records"
                value={historicalStats?.total_records ?? '—'}
                detail="Reference dataset; excluded from live operations"
                icon="database"
                tone="blue"
              />
              <MetricCard label="Coverage start" value={historicalStats?.min_date || '—'} detail="Historical source range" icon="reports" tone="teal" />
              <MetricCard label="Coverage end" value={historicalStats?.max_date || '—'} detail="Historical source range" icon="reports" tone="lime" />
            </section>
            <div className="dashboard-charts">
              <section className="panel">
                <PanelHeading title="Historical annual trends" description="Counts from the pinned CFPB reference dataset." eyebrow="HISTORICAL ONLY" />
                <DistributionBars title="Annual historical complaints" items={historicalStats?.yearly_counts || []} />
              </section>
              <section className="panel">
                <PanelHeading title="Historical product distribution" description="Reference-data categories; not user submissions." eyebrow="CFPB REFERENCE" />
                <DistributionBars title="Historical products" items={(historicalStats?.top_products || []).slice(0, 6)} />
              </section>
            </div>
            <section className="panel">
              <PanelHeading
                title="Explicit historical complaint lookup"
                description="Historical records are not searched unless you submit a query here."
                eyebrow="OPTIONAL HISTORICAL RETRIEVAL"
              />
              <form className="complaint-search-form" onSubmit={searchHistoricalComplaints}>
                <div className="search-row">
                  <label className="search-box">
                    <Icon name="search" size={18} />
                    <input
                      value={historicalSearchQuery}
                      onChange={(event) => setHistoricalSearchQuery(event.target.value)}
                      placeholder="Search a historical complaint ID, product, issue, company or state"
                      aria-label="Search historical CFPB complaints"
                      maxLength={200}
                    />
                  </label>
                  <button className="button primary" type="submit" disabled={historicalSearchLoading}>
                    {historicalSearchLoading ? 'Searching…' : 'Search historical records'}
                  </button>
                </div>
              </form>
              {historicalRows.length > 0 ? (
                <>
                  <p className="data-caption">{historicalSearchTotal.toLocaleString()} matching historical records · first {historicalRows.length} shown</p>
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Historical ID</th><th>Date received</th><th>Product</th><th>Issue</th><th>Company</th><th>State</th></tr></thead>
                      <tbody>
                        {historicalRows.map((row) => (
                          <tr key={row.id}>
                            <td>#{row.id}</td><td>{row.date_received || '—'}</td><td>{row.product || '—'}</td><td>{row.issue || '—'}</td><td>{row.company || '—'}</td><td>{row.state || '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : (
                <EmptyState
                  title={historicalSearchLoading ? 'Searching historical reference data' : 'No historical lookup submitted'}
                  description={historicalSearchLoading ? 'The explicit CFPB reference lookup is running.' : 'Enter a query to retrieve historical records on demand.'}
                  icon="database"
                />
              )}
            </section>
          </>
        )}

        {page === 'complaints' && (
          <>
            <section className="panel intake-panel">
              <PanelHeading
                title="Submit a live complaint"
                description="New submissions are private to your account or organization and start the existing analysis workflow automatically."
                eyebrow="LIVE INTAKE"
              />
              <form className="analysis-form" onSubmit={submitNewComplaint}>
                <label>
                  Complaint title
                  <input
                    required
                    minLength={3}
                    maxLength={240}
                    value={newComplaint.title}
                    onChange={(event) => setNewComplaint((current) => ({ ...current, title: event.target.value }))}
                  />
                </label>
                <label>
                  Complaint details
                  <textarea
                    required
                    minLength={5}
                    maxLength={12000}
                    rows={4}
                    value={newComplaint.details}
                    onChange={(event) => setNewComplaint((current) => ({ ...current, details: event.target.value }))}
                    placeholder="Describe the reported issue and relevant context."
                  />
                </label>
                <label>
                  Narrative, if available
                  <textarea
                    maxLength={12000}
                    rows={4}
                    value={newComplaint.narrative}
                    onChange={(event) => setNewComplaint((current) => ({ ...current, narrative: event.target.value }))}
                    placeholder="Optional. Avoid unnecessary personal or account information."
                  />
                </label>
                <div className="form-grid">
                  <label>Product<input maxLength={255} value={newComplaint.product} onChange={(event) => setNewComplaint((current) => ({ ...current, product: event.target.value }))} /></label>
                  <label>Issue<input maxLength={500} value={newComplaint.issue} onChange={(event) => setNewComplaint((current) => ({ ...current, issue: event.target.value }))} /></label>
                  <label>Company<input maxLength={500} value={newComplaint.company} onChange={(event) => setNewComplaint((current) => ({ ...current, company: event.target.value }))} /></label>
                  <label>State<input maxLength={20} value={newComplaint.state} onChange={(event) => setNewComplaint((current) => ({ ...current, state: event.target.value }))} /></label>
                </div>
                <button className="button primary" type="submit" disabled={loading}>
                  {loading ? (triageStage || 'Submitting…') : 'Submit and analyze complaint'}
                </button>
                {loading && triageStage && <p role="status">{triageStage}</p>}
              </form>
            </section>

            <section className="panel explorer-panel">
              <PanelHeading
                title="Live complaint explorer"
                description="Search only live complaint records you own or are authorized to review."
                eyebrow="OPERATIONAL COMPLAINTS"
                action={
                  <div className="explorer-total">
                    <strong>{complaintTotal.toLocaleString()}{complaintTotalExact ? '' : '+'}</strong>
                    <span>{complaintTotalExact ? 'records matched' : 'estimated records'}</span>
                  </div>
                }
              />
              <form className="complaint-search-form" onSubmit={(event) => { event.preventDefault(); applyComplaintFilters() }}>
                <div className="search-row">
                  <label className="search-box">
                    <Icon name="search" size={18} />
                    <input
                      value={complaintFilters.q}
                      onChange={(event) => setComplaintFilters((current) => ({ ...current, q: event.target.value }))}
                      placeholder="Search title, product, issue, company or complaint ID..."
                      aria-label="Search complaints"
                      maxLength={200}
                    />
                    {complaintFilters.q && (
                      <button type="button" className="icon-button subtle-icon" aria-label="Clear search" onClick={() => setComplaintFilters((current) => ({ ...current, q: '' }))}>
                        <Icon name="close" size={16} />
                      </button>
                    )}
                  </label>
                  <button className="button primary" type="submit" disabled={complaintLoading}>
                    {complaintLoading ? 'Searching…' : 'Search records'}
                  </button>
                  <button
                    className={`button secondary filter-toggle ${advancedFiltersOpen ? 'selected' : ''}`}
                    type="button"
                    aria-expanded={advancedFiltersOpen}
                    onClick={() => setAdvancedFiltersOpen((open) => !open)}
                  >
                    <Icon name="filter" size={16} /> Filters
                    {Object.values(appliedComplaintFilters).filter((value) => value.trim()).length > 0 && (
                      <span className="filter-count">{Object.values(appliedComplaintFilters).filter((value) => value.trim()).length}</span>
                    )}
                  </button>
                </div>
                {advancedFiltersOpen && (
                  <div className="filter-panel">
                    <div className="filter-grid">
                      <label>
                        Product
                        <select
                          value={complaintFilters.product}
                          onChange={(event) => setComplaintFilters((current) => ({ ...current, product: event.target.value }))}
                        >
                          <option value="">All products</option>
                          {filterOptions.products.map((item) => <option key={item} value={item}>{item}</option>)}
                        </select>
                      </label>
                      <label>
                        Issue contains
                        <input value={complaintFilters.issue} maxLength={500} onChange={(event) => setComplaintFilters((current) => ({ ...current, issue: event.target.value }))} placeholder="Any issue" />
                      </label>
                      <label>
                        Company contains
                        <input value={complaintFilters.company} maxLength={500} onChange={(event) => setComplaintFilters((current) => ({ ...current, company: event.target.value }))} placeholder="Any company" />
                      </label>
                      <label>
                        State
                        <select value={complaintFilters.state} onChange={(event) => setComplaintFilters((current) => ({ ...current, state: event.target.value }))}>
                          <option value="">All states</option>
                          {filterOptions.states.map((item) => <option key={item} value={item}>{item}</option>)}
                        </select>
                      </label>
                      <label>
                        Submitted from
                        <input type="date" value={complaintFilters.date_from} onChange={(event) => setComplaintFilters((current) => ({ ...current, date_from: event.target.value }))} />
                      </label>
                      <label>
                        Submitted to
                        <input type="date" value={complaintFilters.date_to} onChange={(event) => setComplaintFilters((current) => ({ ...current, date_to: event.target.value }))} />
                      </label>
                    </div>
                  </div>
                )}
              </form>

              {Object.entries(appliedComplaintFilters).filter(([, value]) => value.trim()).length > 0 && (
                <div className="filter-chips" aria-label="Active filters">
                  {Object.entries(appliedComplaintFilters).filter(([, value]) => value.trim()).map(([key, value]) => (
                    <button className="filter-chip" key={key} type="button" onClick={() => removeComplaintFilter(key as keyof ComplaintFilters)}>
                      <span>{key === 'q' ? 'Search' : key.replace('_', ' ')}: {value}</span><Icon name="close" size={13} />
                    </button>
                  ))}
                  <button className="text-button" type="button" onClick={clearComplaintFilters}>Clear all</button>
                </div>
              )}
            </section>

            <section className="panel table-panel">
              <div className="table-toolbar">
                <div>
                  <strong>Authorized live complaints</strong>
                  <span>{complaintLoading ? 'Updating results…' : `${complaints.length.toLocaleString()} rows on this page`}</span>
                </div>
                <div className="table-actions">
                  <button className="button secondary" onClick={exportSelectedComplaints} disabled={selectedComplaintIds.length === 0} title="Exports only selected rows on the current page">
                    <Icon name="download" size={15} /> Export selected ({selectedComplaintIds.length})
                  </button>
                  <button className="button secondary" disabled title="Bulk analysis is not supported by the current API" aria-label="Bulk analysis unavailable">
                    Bulk analysis
                  </button>
                </div>
              </div>
              {complaints.length > 0 ? (
                <ComplaintTable
                  complaints={complaints}
                  selectable
                  selectedIds={selectedComplaintIds}
                  onToggle={toggleComplaintSelection}
                  onTogglePage={toggleCurrentPageSelection}
                  onView={(item) => void loadComplaintDetails(item.id)}
                  onAnalyze={(item) => {
                    selectComplaint(String(item.id))
                    navigateTo('analysis')
                    void runIntegratedAnalysis(item.id)
                  }}
                  onPredict={(item) => {
                    selectPredictionComplaint(String(item.id))
                    navigateTo('predictions')
                  }}
                  sortBy={complaintSortBy}
                  sortDir={complaintSortDir}
                  onSort={changeComplaintSort}
                />
              ) : (
                <EmptyState
                  title={complaintLoading ? 'Searching live complaints' : 'No live complaints match these filters'}
                  description={complaintLoading ? 'The authorized live-record search is in progress.' : 'Submit a complaint or try a broader search.'}
                  icon={complaintLoading ? 'search' : 'complaints'}
                />
              )}
              <div className="pagination">
                <span>
                  Showing {complaintTotal === 0 ? 0 : (complaintSkip + 1).toLocaleString()}–{Math.min(complaintSkip + complaints.length, complaintTotal).toLocaleString()} of {complaintTotal.toLocaleString()}{complaintTotalExact ? '' : ' estimated'}
                </span>
                <div className="pagination-controls">
                  <label className="page-size">
                    Rows
                    <select
                      value={complaintLimit}
                      onChange={(event) => { setComplaintLimit(Number(event.target.value)); setComplaintSkip(0) }}
                    >
                      {[25, 50, 100, 200].map((size) => <option key={size} value={size}>{size}</option>)}
                    </select>
                  </label>
                  <button className="button secondary" onClick={() => setComplaintSkip((skip) => Math.max(0, skip - complaintLimit))} disabled={complaintSkip === 0 || complaintLoading}>Previous</button>
                  <button className="button secondary" onClick={() => setComplaintSkip((skip) => Math.min(complaintLastPage * complaintLimit, skip + complaintLimit))} disabled={complaintSkip >= complaintLastPage * complaintLimit || complaintLoading}>Next</button>
                </div>
              </div>
              <p className="footnote">
                Results and counts are limited to live complaints you are authorized to access. Historical CFPB records are available separately under Historical analytics.
              </p>
            </section>
            {(selectedComplaintDetails || detailLoading) && (
              <ComplaintDetailPanel
                complaint={selectedComplaintDetails}
                analyses={selectedComplaintAnalyses}
                canReview={authRole === 'reviewer' || authRole === 'admin'}
                onOpenReview={(analysisId) => {
                  setReviewDetailId(analysisId)
                  navigateTo('reviews')
                  setSelectedComplaintDetails(null)
                  setSelectedComplaintAnalyses([])
                }}
                loading={detailLoading}
                onClose={() => {
                  detailRequest.current += 1
                  setDetailLoading(false)
                  setSelectedComplaintDetails(null)
                  setSelectedComplaintAnalyses([])
                }}
                onAnalyze={() => {
                  if (!selectedComplaintDetails) return
                  navigateTo('analysis')
                  void runIntegratedAnalysis(selectedComplaintDetails.id)
                  setSelectedComplaintDetails(null)
                }}
                onPredict={() => {
                  if (!selectedComplaintDetails) return
                  selectPredictionComplaint(String(selectedComplaintDetails.id))
                  navigateTo('predictions')
                  setSelectedComplaintDetails(null)
                }}
              />
            )}
          </>
        )}

        {page === 'analysis' && (
          <div className="content-grid analysis-layout">
            <section className="panel">
              <PanelHeading
                title="Regulatory analysis"
                description="Manual retrieval and analysis use the existing regulatory services. Live complaint analysis is saved to its case."
                eyebrow="EVIDENCE WORKSPACE"
              />
              <div className={`model-status-card ${providerStatus?.available ? 'model-available' : 'model-unavailable'}`}>
                <span className="model-status-icon"><Icon name={providerStatus?.available ? 'spark' : 'shield'} size={19} /></span>
                <div>
                  <strong>
                    {providerStatus
                      ? `${providerStatus.provider} · ${providerStatus.status}`
                      : token ? 'Checking local model…' : 'Sign in to check model availability'}
                  </strong>
                  <p>{providerStatus
                    ? `${providerStatus.model ? `${providerStatus.model} · ` : ''}${providerStatus.message}`
                    : 'Local analysis requires an authenticated analyst, reviewer, or administrator session.'}
                  </p>
                </div>
                <StatusPill tone={providerStatus?.available ? 'success' : 'warning'}>
                  {providerStatus?.available ? 'READY' : 'STATUS'}
                </StatusPill>
              </div>
              <div className="analysis-safeguard">
                <Icon name="shield" size={16} />
                <span>Decision support only · Verify every citation · Human review required</span>
              </div>

              <div className="analysis-form">
                <label>
                  Live complaint
                  <select
                    required
                    value={selectedComplaint}
                    onChange={(event) => selectComplaint(event.target.value)}
                  >
                    <option value="">Select a live complaint</option>
                    {complaints.map((item) => (
                      <option key={item.id} value={item.id}>
                        #{item.id} · {item.product || 'Unspecified product'} · {item.issue || 'Unspecified issue'}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Optional regulatory retrieval query
                  <textarea
                    rows={3}
                    maxLength={2000}
                    value={complaintText}
                    onChange={(event) => setComplaintText(event.target.value)}
                    placeholder="Add a focused search query for official eCFR passages only."
                  />
                </label>
                <button
                  type="button"
                  className="button primary full"
                  onClick={() => void runIntegratedAnalysis()}
                  disabled={loading || !selectedComplaint}
                >
                  {loading && triageStage ? triageStage : 'Run unified complaint-to-evidence analysis'}
                </button>
                {loading && triageStage && <p role="status">{triageStage}</p>}
                <button
                  type="button"
                  className="button secondary full"
                  onClick={() => void runRetrievalOnly()}
                  disabled={loading || (!selectedComplaint && !complaintText.trim())}
                >
                  <Icon name="search" size={16} /> Retrieve official sources only (no AI analysis)
                </button>
                <p className="footnote">
                  Analysis is decision support, not a legal determination.
                  Retrieval-only mode does not produce legal analysis. Verify
                  every cited provision and retain human oversight.
                </p>
              </div>
            </section>

            <section className="panel result-panel">
              <PanelHeading title="Evidence and analysis" description="Source passages and analysis output are kept distinct." eyebrow="RESULTS" />
              {triageResult ? (
                <UnifiedAnalysisView
                  result={triageResult}
                  showReviewAction={authRole !== 'analyst'}
                  onOpenReview={() => {
                    setReviewDetailId(triageResult.id)
                    navigateTo('reviews')
                  }}
                />
              ) : searchResults ? (
                <RetrievalView report={searchResults} />
              ) : (
                <EmptyState title="No analysis submitted" description="Select an authorized live complaint and run the complete workflow, or retrieve official passages only." icon="regulation" />
              )}
            </section>
          </div>
        )}

        {page === 'predictions' && (
          <div className="content-grid prediction-layout">
            <section className="panel">
              <PanelHeading
                title="Response timeliness estimate"
                description="The existing M5 V2 model uses complaint metadata to estimate untimely response risk."
                eyebrow="MACHINE LEARNING · M5 V2"
                action={<StatusPill tone="warning">HUMAN REVIEW</StatusPill>}
              />
              <div className="model-note"><Icon name="shield" size={16} /><span>Decision support only: this uncalibrated score is not proof of fraud, misconduct, or a legal violation. The model was trained on historical CFPB records.</span></div>
              <form onSubmit={runPrediction} className="analysis-form">
                <label>
                  Live complaint record (optional)
                  <select
                    value={predictionComplaintId}
                    onChange={(event) => selectPredictionComplaint(event.target.value)}
                  >
                    <option value="">Manual metadata entry</option>
                    {complaints.map((item) => (
                      <option key={item.id} value={item.id}>
                        #{item.id} · {item.product || 'Unspecified product'} · {item.issue || 'Unspecified issue'}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="form-grid">
                  <label>
                    Date received
                    <input
                      type="date"
                      required
                      value={predictionInput.date_received}
                      onChange={(event) => updatePredictionField('date_received', event.target.value)}
                    />
                  </label>
                  <label>
                    Product
                    <input
                      value={predictionInput.product}
                      maxLength={255}
                      onChange={(event) => updatePredictionField('product', event.target.value)}
                    />
                  </label>
                  <label>
                    Sub-product
                    <input
                      value={predictionInput.sub_product}
                      maxLength={255}
                      onChange={(event) => updatePredictionField('sub_product', event.target.value)}
                    />
                  </label>
                  <label>
                    Issue
                    <input
                      value={predictionInput.issue}
                      maxLength={500}
                      onChange={(event) => updatePredictionField('issue', event.target.value)}
                    />
                  </label>
                  <label>
                    Sub-issue
                    <input
                      value={predictionInput.sub_issue}
                      maxLength={500}
                      onChange={(event) => updatePredictionField('sub_issue', event.target.value)}
                    />
                  </label>
                  <label>
                    Company
                    <input
                      value={predictionInput.company}
                      maxLength={500}
                      onChange={(event) => updatePredictionField('company', event.target.value)}
                    />
                  </label>
                  <label>
                    State
                    <input
                      value={predictionInput.state}
                      maxLength={20}
                      onChange={(event) => updatePredictionField('state', event.target.value)}
                    />
                  </label>
                  <label>
                    Submission channel
                    <input
                      value={predictionInput.submitted_via}
                      maxLength={100}
                      onChange={(event) => updatePredictionField('submitted_via', event.target.value)}
                    />
                  </label>
                </div>
                <label>
                  Operating mode
                  <select value={predictionMode} onChange={(event) => setPredictionMode(event.target.value as 'balanced_f1' | 'high_recall_triage')}>
                    <option value="balanced_f1">Balanced F1</option>
                    <option value="high_recall_triage">High-recall triage</option>
                  </select>
                </label>
                <button className="button primary full" disabled={loading || !token}>
                  {loading ? 'Estimating...' : 'Estimate response timeliness'}
                </button>
                <p className="footnote">
                  The historical training target is response timeliness. Feature contributions describe model behavior, not causation.
                </p>
              </form>
            </section>

            <section className="panel result-panel">
              <PanelHeading title="Prediction result" description="Output from the selected operating mode." eyebrow="MODEL OUTPUT" />
              {!prediction ? (
                <EmptyState title="Awaiting complaint metadata" description="Select a record or enter the received date and at least one metadata field to get an estimate." icon="prediction" />
              ) : (
                <PredictionExplanation prediction={prediction} />
              )}
            </section>
          </div>
        )}

        {page === 'reviews' && (
          <>
            <section className="panel token-panel">
              <div className="token-intro">
                <span className="section-eyebrow">ACCESS CONTROL</span>
                <h3>Reviewer workspace</h3>
                <p>Only analyses for complaints assigned to you, or otherwise authorized to your role, are shown.</p>
              </div>
              <div className="token-controls"><StatusPill tone="success">SIGNED IN · {authRole.toUpperCase()}</StatusPill></div>
            </section>

            {authRole === 'analyst' && (
              <section className="panel">
                <EmptyState title="Reviewer access required" description="Your account can submit complaints and view only its authorized cases. A reviewer or administrator role is required for the review queue." icon="shield" />
              </section>
            )}

            {(authRole === 'reviewer' || authRole === 'admin') && (
              <>
                <section className="metric-grid review-metrics">
                  <MetricCard label="Total audit runs" value={reviewStats?.total_audits ?? audits.length} detail="Persisted audit records" icon="reports" tone="blue" />
                  <MetricCard label="Pending review" value={reviewStats?.pending_reviews ?? pendingReviews} detail="No decision recorded yet" icon="review" tone="amber" />
                  <MetricCard label="Reviewed audits" value={reviewStats?.reviewed_audits ?? reviews.length} detail="At least one persisted decision" icon="check" tone="teal" />
                  <MetricCard label="Abstained analyses" value={abstainedAudits} detail="Insufficient evidence or context" icon="shield" tone="lime" />
                </section>

                <section className="panel review-queue-panel">
                  <PanelHeading
                    title="Human review queue"
                    description="Inspect the report, citations, and limits before recording a persistent decision."
                    eyebrow="CASE MANAGEMENT"
                    action={<StatusPill tone="info">{reviewStats?.pending_reviews ?? pendingReviews} PENDING</StatusPill>}
                  />
                  <div className="queue-tabs" role="tablist" aria-label="Review status filters">
                    {([
                      ['all', 'All cases', reviewStats?.total_audits ?? audits.length],
                      ['pending', 'Pending', reviewStats?.pending_reviews ?? pendingReviews],
                      ['completed', 'Completed', completedAudits],
                      ['abstained', 'Abstained', abstainedAudits],
                    ] as const).map(([id, label, count]) => (
                      <button key={id} role="tab" aria-selected={reviewFilter === id} className={reviewFilter === id ? 'active' : ''} onClick={() => setReviewFilter(id)}>
                        {label}<span>{count.toLocaleString()}</span>
                      </button>
                    ))}
                    <span className="queue-scope-label">{authRole === 'reviewer' ? 'Assigned to me' : 'All authorized live cases'}</span>
                    <button className="unsupported-tab" disabled title="The current API does not expose priority metadata">High priority</button>
                  </div>

                  <div className="queue-toolbar">
                    <label className="search-box queue-search">
                      <Icon name="search" size={17} />
                      <input value={reviewSearch} onChange={(event) => setReviewSearch(event.target.value)} placeholder="Search audit, complaint ID or summary…" aria-label="Search current review page" />
                    </label>
                    <label className="select-control">
                      Sort by
                      <select value={reviewSortBy} onChange={(event) => setReviewSortBy(event.target.value as 'newest' | 'oldest' | 'status')}>
                        <option value="newest">Newest first</option>
                        <option value="oldest">Oldest first</option>
                        <option value="status">Analysis status</option>
                      </select>
                    </label>
                    <div className="column-control">
                      <button className="button secondary" type="button" aria-expanded={reviewColumnsOpen} onClick={() => setReviewColumnsOpen((open) => !open)}>Columns <Icon name="chevron" size={14} /></button>
                      {reviewColumnsOpen && (
                        <div className="column-menu">
                          {(Object.keys(reviewColumns) as Array<keyof typeof reviewColumns>).map((column) => (
                            <label key={column}><input type="checkbox" checked={reviewColumns[column]} onChange={(event) => setReviewColumns((current) => ({ ...current, [column]: event.target.checked }))} />{column[0].toUpperCase() + column.slice(1)}</label>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                  <div className="bulk-toolbar">
                    <label className="select-all-label"><input type="checkbox" checked={filteredAudits.length > 0 && filteredAudits.every((audit) => selectedReviewIds.includes(audit.id))} onChange={toggleAllReviewSelection} /> Select visible</label>
                    <div className="table-actions">
                      <button className="button secondary" onClick={exportSelectedReviewReports} disabled={selectedReviewIds.length === 0} title="Exports selected reports from the current API page">
                        <Icon name="download" size={15} /> Export selected ({selectedReviewIds.length})
                      </button>
                    </div>
                  </div>

                  {filteredAudits.length > 0 ? (
                    <div className="table-wrap">
                      <table className="review-table">
                        <thead><tr>
                          <th aria-label="Select" />
                          <th>Audit</th>
                          {reviewColumns.complaint && <th>Complaint</th>}
                          {reviewColumns.summary && <th>Analysis summary</th>}
                          {reviewColumns.status && <th>Status</th>}
                          {reviewColumns.citations && <th>Citations</th>}
                          {reviewColumns.decision && <th>Review decision</th>}
                          {reviewColumns.created && <th>Created</th>}
                          <th>Action</th>
                        </tr></thead>
                        <tbody>
                          {filteredAudits.map((audit) => {
                            const latestReview = reviews.find((review) => review.audit_run_id === audit.id)
                            const expanded = reviewDetailId === audit.id
                            return (
                              <Fragment key={`audit-fragment-${audit.id}`}>
                                <tr className="review-row" key={`audit-${audit.id}`} data-audit-row={audit.id}>
                                  <td><input type="checkbox" aria-label={`Select audit ${audit.id}`} checked={selectedReviewIds.includes(audit.id)} onChange={() => toggleReviewSelection(audit.id)} /></td>
                                  <td><strong>Audit #{audit.id}</strong><span className="cell-caption">{audit.provider || 'Provider not recorded'}</span></td>
                                  {reviewColumns.complaint && <td>{audit.complaint_id ? `#${audit.complaint_id}` : 'Manual'}</td>}
                                  {reviewColumns.summary && <td className="summary-cell">{audit.report?.summary || 'No summary available.'}</td>}
                                  {reviewColumns.status && <td><StatusPill tone={audit.status === 'completed' ? 'success' : 'warning'}>{audit.status}</StatusPill></td>}
                                  {reviewColumns.citations && <td>{audit.report?.relevant_regulations?.length || 0}</td>}
                                  {reviewColumns.decision && <td><span className={latestReview ? 'decision-recorded' : 'decision-pending'}>Decision: {latestReview?.decision || 'Pending'}</span></td>}
                                  {reviewColumns.created && <td>{dateText(audit.created_at)}</td>}
                                  <td><button className="table-link" onClick={() => setReviewDetailId(expanded ? null : audit.id)} aria-expanded={expanded}>{expanded ? 'Close' : 'Review'} <Icon name={expanded ? 'close' : 'arrow'} size={13} /></button></td>
                                </tr>
                                {expanded && (
                                  <tr className="review-detail-row" key={`detail-${audit.id}`} data-review-details={audit.id}>
                                    <td colSpan={3 + Object.values(reviewColumns).filter(Boolean).length}>
                                      <div className="review-detail-grid">
                                        <div className="review-evidence">
                                          <div className="detail-subhead"><strong>Report and evidence</strong><span>Snapshot: {audit.corpus_snapshot || 'Not specified'}</span></div>
                                          {audit.report && <ReportView report={audit.report} />}
                                        </div>
                                        <div className="decision-panel">
                                          <span className="section-eyebrow">HUMAN DECISION</span>
                                          <label>Decision
                                            <select
                                              value={reviewDecisions[audit.id] || latestReview?.decision || 'needs_information'}
                                              onChange={(event) => setReviewDecisions((old) => ({ ...old, [audit.id]: event.target.value }))}
                                            >
                                              <option value="approved">Approved</option>
                                              <option value="rejected">Rejected</option>
                                              <option value="escalated">Escalated</option>
                                              <option value="needs_information">Needs information</option>
                                            </select>
                                          </label>
                                          <label>Reviewer comments
                                            <textarea
                                              value={reviewComments[audit.id] || ''}
                                              onChange={(event) => setReviewComments((old) => ({ ...old, [audit.id]: event.target.value }))}
                                              placeholder="Reviewer comments (optional)"
                                              maxLength={5000}
                                              rows={5}
                                            />
                                          </label>
                                          <p className="footnote">Submitting creates a new, persistent review decision attributed to your authenticated session.</p>
                                          <button className="button primary" disabled={loading} onClick={() => void submitReview(audit.id)}>
                                            {loading ? 'Saving…' : 'Record decision'}
                                          </button>
                                        </div>
                                      </div>
                                    </td>
                                  </tr>
                                )}
                              </Fragment>
                            )
                          })}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <EmptyState title={audits.length ? 'No cases match this view' : 'No audit records returned'} description={audits.length ? 'Try another status or search term. Filters apply to the currently loaded API page.' : 'Run a regulatory analysis to create a persisted audit record.'} icon="review" />
                  )}
                  <div className="pagination">
                    <span>Showing {reviewStats?.total_audits ? (auditSkip + 1).toLocaleString() : 0}–{Math.min(auditSkip + audits.length, reviewStats?.total_audits ?? audits.length).toLocaleString()} of {(reviewStats?.total_audits ?? audits.length).toLocaleString()} audits. Search/status filters apply to this page.</span>
                    <div className="pagination-controls">
                      <label className="page-size">Rows<select value={auditPageSize} onChange={(event) => { setAuditPageSize(Number(event.target.value)); setAuditSkip(0) }}>{[25, 50, 100, 200].map((size) => <option key={size} value={size}>{size}</option>)}</select></label>
                      <button className="button secondary" onClick={() => setAuditSkip((skip) => Math.max(0, skip - auditPageSize))} disabled={auditSkip === 0 || loading}>Previous</button>
                      <button className="button secondary" onClick={() => setAuditSkip((skip) => skip + auditPageSize)} disabled={auditSkip + audits.length >= (reviewStats?.total_audits ?? audits.length) || loading}>Next</button>
                    </div>
                  </div>
                </section>
              </>
            )}
          </>
        )}

        {page === 'admin' && authRole === 'admin' && (
          <>
            <section className="panel">
              <PanelHeading title="User access" description="Public sign-up creates analyst accounts. Assign reviewer access only to trusted existing users." eyebrow="ADMINISTRATION" />
              <form className="export-actions" onSubmit={updateUserRole}>
                <label>Email
                  <input type="email" required value={roleEmail} onChange={(event) => setRoleEmail(event.target.value)} />
                </label>
                <label>Role
                  <select value={roleToAssign} onChange={(event) => setRoleToAssign(event.target.value as 'analyst' | 'reviewer')}>
                    <option value="analyst">Analyst</option>
                    <option value="reviewer">Reviewer</option>
                  </select>
                </label>
                <button className="button primary" type="submit" disabled={loading}>Update role</button>
              </form>
              {adminUsers.length > 0 ? (
                <div className="table-wrap">
                  <table><thead><tr><th>User</th><th>Name</th><th>Role</th><th>Status</th></tr></thead>
                    <tbody>{adminUsers.map((user) => <tr key={user.email}><td>{user.email}</td><td>{user.full_name || '—'}</td><td>{user.role}</td><td>{user.is_active ? 'Active' : 'Inactive'}</td></tr>)}</tbody>
                  </table>
                </div>
              ) : <EmptyState title="No user records available" description="User access records will appear here when available." icon="shield" />}
            </section>

            <section className="panel">
              <PanelHeading title="Organizations" description="Manage organization records and analyst memberships." eyebrow="TENANT MANAGEMENT" />
              <div className="form-grid">
                <form className="analysis-form" onSubmit={createOrganization}>
                  <label>Organization name
                    <input required maxLength={200} value={organizationName} onChange={(event) => setOrganizationName(event.target.value)} />
                  </label>
                  <button className="button primary" type="submit" disabled={loading}>Create organization</button>
                </form>
                <form className="analysis-form" onSubmit={addOrganizationMember}>
                  <label>User email
                    <input required type="email" value={memberEmail} onChange={(event) => setMemberEmail(event.target.value)} />
                  </label>
                  <label>Organization
                    <select required value={memberOrganizationName} onChange={(event) => setMemberOrganizationName(event.target.value)}>
                      <option value="">Select an organization</option>
                      {organizations.filter((organization) => organization.is_active).map((organization) => <option key={organization.name} value={organization.name}>{organization.name}</option>)}
                    </select>
                  </label>
                  <button className="button secondary" type="submit" disabled={loading || organizations.length === 0}>Add membership</button>
                </form>
              </div>
              {organizations.length > 0 ? (
                <div className="table-wrap">
                  <table><thead><tr><th>Organization</th><th>Status</th></tr></thead>
                    <tbody>{organizations.map((organization) => <tr key={organization.name}><td>{organization.name}</td><td>{organization.is_active ? 'Active' : 'Inactive'}</td></tr>)}</tbody>
                  </table>
                </div>
              ) : <EmptyState title="No organizations configured" description="Create an organization before adding memberships." icon="database" />}
            </section>

            <section className="panel">
              <PanelHeading title="Reviewer assignments" description="Assign a reviewer to an existing live complaint." eyebrow="REVIEW WORKFLOW" />
              <form className="export-actions" onSubmit={assignReviewer}>
                <label>Live complaint ID
                  <input required inputMode="numeric" pattern="[0-9]+" value={assignmentComplaintId} onChange={(event) => setAssignmentComplaintId(event.target.value)} />
                </label>
                <label>Reviewer email
                  <input required type="email" value={assignmentReviewerEmail} onChange={(event) => setAssignmentReviewerEmail(event.target.value)} />
                </label>
                <button className="button primary" type="submit" disabled={loading}>Assign reviewer</button>
              </form>
            </section>
          </>
        )}

        {page === 'reports' && (
          <>
            <section className="metric-grid">
              <MetricCard label="Total audit records" value={reviewStats?.total_audits ?? audits.length} detail="Protected API total" icon="reports" tone="blue" />
              <MetricCard label="Completed" value={completedAudits} detail="Analysis status" icon="check" tone="teal" />
              <MetricCard label="Abstained" value={abstainedAudits} detail="Analysis status" icon="shield" tone="amber" />
              <MetricCard label="Pending review" value={reviewStats?.pending_reviews ?? pendingReviews} detail="Audit runs without a decision" icon="review" tone="lime" />
            </section>
            <section className="panel report-workspace">
              <PanelHeading title="Audit report exports" description="Filter persisted analyses and download evidence with associated reviewer decisions." eyebrow="REPORTING" />
              <div className="export-actions">
                <label className="search-box report-search"><Icon name="search" size={17} /><input value={reportSearch} onChange={(event) => setReportSearch(event.target.value)} placeholder="Search audit, complaint ID or summary…" aria-label="Search reports" /></label>
                <label className="select-control">Analysis status
                  <select value={reportStatusFilter} onChange={(event) => setReportStatusFilter(event.target.value as 'all' | 'completed' | 'abstained')}>
                    <option value="all">All statuses</option><option value="completed">Completed</option><option value="abstained">Abstained</option>
                  </select>
                </label>
                <button className="button primary" onClick={exportJSON} disabled={filteredReportAudits.length === 0}><Icon name="download" size={15} /> Export JSON</button>
                <button className="button secondary" onClick={exportCSV} disabled={filteredReportAudits.length === 0}><Icon name="download" size={15} /> Export CSV</button>
              </div>
              <p className="footnote">
                Exports include only the filtered audits on the current API page ({audits.length} loaded of {(reviewStats?.total_audits ?? audits.length).toLocaleString()} total). Review decisions are included when returned by the protected history endpoint.
              </p>
              {authRole === 'analyst' ? (
                <EmptyState title="Reviewer access required" description="A reviewer or administrator role is required to access the global audit report archive." icon="shield" action={<button className="button secondary" onClick={() => navigateTo('reviews')}>Open reviewer workspace</button>} />
              ) : filteredReportAudits.length > 0 ? (
                <AuditTable audits={filteredReportAudits} onInspect={(id) => setReportDetailId(reportDetailId === id ? null : id)} />
              ) : (
                <EmptyState title={audits.length ? 'No reports match your filters' : 'No persisted reports yet'} description={audits.length ? 'Adjust the search term or status filter.' : 'Run a regulatory analysis to create an audit report.'} icon="reports" />
              )}
              {reportDetailId !== null && audits.find((audit) => audit.id === reportDetailId)?.report && (
                <div className="report-detail-panel">
                  <PanelHeading title={`Audit #${reportDetailId}`} description="Persisted report evidence and limitations." action={<button className="icon-button" aria-label="Close report details" onClick={() => setReportDetailId(null)}><Icon name="close" size={18} /></button>} />
                  <ReportView report={audits.find((audit) => audit.id === reportDetailId)!.report} />
                </div>
              )}
              <div className="pagination">
                <span>Page contains {audits.length} records · total audit count {reviewStats?.total_audits ?? audits.length}</span>
                <div className="pagination-controls">
                  <button className="button secondary" onClick={() => setAuditSkip((skip) => Math.max(0, skip - auditPageSize))} disabled={auditSkip === 0 || loading}>Previous</button>
                  <button className="button secondary" onClick={() => setAuditSkip((skip) => skip + auditPageSize)} disabled={auditSkip + audits.length >= (reviewStats?.total_audits ?? audits.length) || loading}>Next</button>
                </div>
              </div>
            </section>
          </>
        )}

        <footer className="footer">
          <span>LexAudit-BFSI · Financial Complaint Risk Intelligence</span>
          <span>Evidence-grounded decision support · Human oversight required</span>
        </footer>
      </main>
    </div>
  )
}

function ComplaintTable({
  complaints,
  compact = false,
  selectable = false,
  selectedIds = [],
  onToggle,
  onTogglePage,
  onView,
  onAnalyze,
  onPredict,
  sortBy,
  sortDir,
  onSort,
}: {
  complaints: Complaint[]
  compact?: boolean
  selectable?: boolean
  selectedIds?: number[]
  onToggle?: (id: number) => void
  onTogglePage?: () => void
  onView: (complaint: Complaint) => void
  onAnalyze: (complaint: Complaint) => void
  onPredict: (complaint: Complaint) => void
  sortBy?: ComplaintSortBy
  sortDir?: 'asc' | 'desc'
  onSort?: (column: ComplaintSortBy) => void
}) {
  const allSelected = complaints.length > 0 && complaints.every((item) => selectedIds.includes(item.id))
  const header = (label: string, key: ComplaintSortBy) => (
    <button
      type="button"
      className={`sort-button ${sortBy === key ? 'sort-active' : ''}`}
      onClick={() => onSort?.(key)}
      aria-label={`Sort by ${label}${sortBy === key ? `, currently ${sortDir === 'asc' ? 'ascending' : 'descending'}` : ''}`}
    >
      {label}<Icon name="sort" size={13} />
    </button>
  )

  return (
    <div className={`table-wrap ${compact ? 'compact-table-wrap' : ''}`}>
      <table className="complaint-table">
        <thead>
          <tr>
            {selectable && (
              <th className="select-cell">
                <input type="checkbox" aria-label="Select all complaints on this page" checked={allSelected} onChange={onTogglePage} />
              </th>
            )}
            <th>{header('Complaint ID', 'id')}</th>
            <th>{header('Submitted', 'submitted_at')}</th>
            <th>Title</th>
            <th>{header('Product', 'product')}</th>
            <th>{header('Issue', 'issue')}</th>
            <th>{header('Company', 'company')}</th>
            <th>{header('State', 'state')}</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {complaints.map((item) => (
            <tr key={item.id}>
              {selectable && (
                <td className="select-cell">
                  <input type="checkbox" aria-label={`Select complaint ${item.id}`} checked={selectedIds.includes(item.id)} onChange={() => onToggle?.(item.id)} />
                </td>
              )}
              <td><strong className="complaint-id">#{item.id}</strong></td>
              <td>{item.submitted_at ? item.submitted_at.slice(0, 10) : '—'}</td>
              <td><span className="issue-cell">{item.title || '—'}</span></td>
              <td><span className="product-cell">{item.product || '—'}</span></td>
              <td><span className="issue-cell">{item.issue || '—'}</span></td>
              <td><span className="company-cell">{item.company || '—'}</span></td>
              <td>{item.state || '—'}</td>
              <td>
                <div className="row-actions">
                  <button type="button" className="icon-button row-action" aria-label={`View complaint ${item.id}`} title="View details" onClick={() => onView(item)}><Icon name="reports" size={15} /></button>
                  <button type="button" className="icon-button row-action" aria-label={`Analyze complaint ${item.id}`} title="Regulatory analysis" onClick={() => onAnalyze(item)}><Icon name="regulation" size={15} /></button>
                  <button type="button" className="icon-button row-action" aria-label={`Estimate outcome for complaint ${item.id}`} title="Outcome estimate" onClick={() => onPredict(item)}><Icon name="prediction" size={15} /></button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ComplaintDetailPanel({
  complaint,
  analyses,
  canReview,
  onOpenReview,
  loading,
  onClose,
  onAnalyze,
  onPredict,
}: {
  complaint: ComplaintDetail | null
  analyses: TriageResult[]
  canReview: boolean
  onOpenReview: (analysisId: number) => void
  loading: boolean
  onClose: () => void
  onAnalyze: () => void
  onPredict: () => void
}) {
  return (
    <div className="drawer-layer">
      <button className="drawer-backdrop" type="button" aria-label="Close complaint details" onClick={onClose} />
      <aside className="detail-drawer" role="dialog" aria-modal="true" aria-labelledby="complaint-detail-title">
        <div className="drawer-heading">
          <div><span className="section-eyebrow">COMPLAINT RECORD</span><h2 id="complaint-detail-title">{complaint ? `#${complaint.id}` : 'Loading details'}</h2></div>
          <button className="icon-button" aria-label="Close complaint details" onClick={onClose}><Icon name="close" size={20} /></button>
        </div>
        {loading || !complaint ? (
          <EmptyState title="Loading complaint detail" description="Fetching available complaint attributes from the API." icon="database" />
        ) : (
          <>
            <div className="detail-summary">
              <span>{complaint.title || 'Complaint'}</span>
              <span>{complaint.product || 'Product not specified'}</span>
              <strong>{complaint.issue || 'Issue not specified'}</strong>
              <small>Submitted {dateText(complaint.submitted_at)}</small>
            </div>
            <dl className="detail-fields">
              <div><dt>Company</dt><dd>{complaint.company || '—'}</dd></div>
              <div><dt>State</dt><dd>{complaint.state || '—'}</dd></div>
              <div><dt>Access</dt><dd>{complaint.is_owner ? 'Submitted by you' : 'Assigned or authorized'}</dd></div>
              <div><dt>Organization</dt><dd>{complaint.organization_name || '—'}</dd></div>
              <div className="detail-wide"><dt>Details</dt><dd>{complaint.details}</dd></div>
              {complaint.narrative && <div className="detail-wide"><dt>Submitted narrative</dt><dd>{complaint.narrative}</dd></div>}
            </dl>
            <div className="drawer-actions">
              <button className="button primary" onClick={onAnalyze}><Icon name="regulation" size={15} /> Run complete analysis</button>
              <button className="button secondary" onClick={onPredict}><Icon name="prediction" size={15} /> Estimate outcome</button>
            </div>
            <section className="saved-analysis-history" aria-labelledby="saved-analysis-title">
              <div className="detail-subhead">
                <div>
                  <span className="section-eyebrow">PERSISTED HISTORY</span>
                  <h3 id="saved-analysis-title">Saved analyses</h3>
                </div>
              </div>
              {analyses.length === 0 ? (
                <p className="narrative-notice">No saved analyses are available for this complaint yet.</p>
              ) : analyses.map((analysis) => (
                <details key={analysis.id} className="saved-analysis-item">
                  <summary>
                    Integrated analysis #{analysis.id} · {analysis.report.workflow_status}
                  </summary>
                  <ReportView report={analysis.report} />
                  {canReview && (
                    <button className="button secondary" onClick={() => onOpenReview(analysis.id)}>
                      Open reviewer decision
                    </button>
                  )}
                </details>
              ))}
            </section>
            <p className="footnote">Complaint text is visible only to authorized users. Model and NLP outputs are decision-support signals, not factual or legal findings.</p>
          </>
        )}
      </aside>
    </div>
  )
}

function AuditTable({ audits, onInspect }: { audits: Audit[]; onInspect?: (id: number) => void }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr><th>Audit</th><th>Complaint</th><th>Status</th><th>Citations</th><th>Created</th>{onInspect && <th>Report</th>}</tr>
        </thead>
        <tbody>
          {audits.map((audit) => (
            <tr key={audit.id}>
              <td><strong>Audit #{audit.id}</strong></td>
              <td>{audit.complaint_id ?? 'Manual'}</td>
              <td><StatusPill tone={audit.status === 'completed' ? 'success' : 'warning'}>{audit.status}</StatusPill></td>
              <td>{audit.report?.relevant_regulations?.length || 0}</td>
              <td>{dateText(audit.created_at)}</td>
              {onInspect && <td><button className="table-link" onClick={() => onInspect(audit.id)}>Inspect <Icon name="arrow" size={13} /></button></td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function UnifiedAnalysisView({
  result,
  showReviewAction,
  onOpenReview,
}: {
  result: TriageResult
  showReviewAction: boolean
  onOpenReview: () => void
}) {
  return (
    <div className="unified-analysis">
      <div className="unified-workflow-header">
        <div>
          <strong>Integrated analysis #{result.id}</strong>
          <span>Provider: {result.provider || 'local'} · Complaint #{result.complaint_id}</span>
        </div>
        {showReviewAction && (
          <button className="button secondary" onClick={onOpenReview}>
            Open reviewer decision
          </button>
        )}
      </div>
      <ReportView report={result.report} />
    </div>
  )
}

function PredictionExplanation({ prediction }: { prediction: RiskPrediction }) {
  const featureLabels: Record<string, string> = {
    product: 'Product category',
    sub_product: 'Sub-product category',
    issue: 'Issue category',
    sub_issue: 'Sub-issue category',
    company: 'Company',
    state: 'State',
    submitted_via: 'Submission channel',
    received_year: 'Year received',
    received_month: 'Month received',
  }

  return (
    <div className="prediction-explanation">
      <div className="prediction-result-top">
        <div>
          <span className="section-eyebrow">{prediction.model_name} · {prediction.model_version}</span>
          <strong className="prediction-score">{prediction.untimely_response_score.toFixed(4)}</strong>
          <span className="score-caption">{prediction.score_label} · not a calibrated probability</span>
        </div>
        <StatusPill tone={prediction.untimely_response_score >= prediction.threshold ? 'warning' : 'success'}>
          {prediction.predicted_outcome}
        </StatusPill>
      </div>
      <div
        className="score-scale"
        role="img"
        aria-label={`Uncalibrated model score ${prediction.untimely_response_score.toFixed(4)}; decision threshold ${prediction.threshold.toFixed(4)}`}
      >
        <div className="score-track">
          <span className="score-fill" style={{ width: `${Math.min(100, Math.max(0, prediction.untimely_response_score * 100))}%` }} />
          <span className="threshold-marker" style={{ left: `${Math.min(100, Math.max(0, prediction.threshold * 100))}%` }} />
        </div>
        <div className="score-scale-labels">
          <span>0</span><span>Threshold {prediction.threshold.toFixed(4)}</span><span>1</span>
        </div>
      </div>
      <p>Decision threshold: <strong>{prediction.threshold.toFixed(4)}</strong> · Operating mode: {prediction.operating_mode || 'balanced_f1'}</p>
      <p>Target: {prediction.target}</p>
      <div className="prediction-facts">
        <div><span>Calibration</span><strong>{prediction.calibration_applied ? 'Applied' : 'Not applied'}</strong></div>
        {prediction.analysis_id && <div><span>Persisted analysis</span><strong>#{prediction.analysis_id}</strong></div>}
      </div>
      <p className="prediction-interpretation">{prediction.interpretation}</p>
      <div className="explanation-status" role="status">
        <strong>SHAP explanation: {prediction.explanation_status}</strong>
        <p>{prediction.explanation_message}</p>
      </div>
      {prediction.explanation_status === 'available' && prediction.top_factors?.length ? (
        <div className="factor-list">
          <h4>Factors contributing most to this estimate</h4>
          {prediction.top_factors.map((factor) => (
            <div className="factor-row" key={`${factor.feature}-${factor.value}`}>
              <span className={`factor-direction ${factor.direction}`}>
                <Icon name={factor.direction === 'increases_risk' ? 'arrow' : 'check'} size={14} />
              </span>
              <div>
                <strong>{featureLabels[factor.feature] || factor.feature}</strong>
                <span>{factor.value} · {factor.direction === 'increases_risk' ? 'pushes toward the untimely-response class' : 'pushes away from the untimely-response class'}</span>
              </div>
              <b>{factor.shap_value > 0 ? '+' : ''}{factor.shap_value.toFixed(3)}</b>
            </div>
          ))}
        </div>
      ) : prediction.explanation_status === 'available' ? (
        <p>No supported complaint-feature contributions were returned.</p>
      ) : null}
      <p className="subtle">Positive and negative SHAP values explain raw model output, not probability-point changes or causation.</p>
      <ReportList title="Model limitations" items={prediction.model_limitations} />
      <div className="caution-box"><Icon name="shield" size={16} /><span>This is decision support for historical CFPB response timeliness, not evidence of fraud, misconduct, or a legal violation.</span></div>
    </div>
  )
}

function ReportView({ report }: { report: Report }) {
  return (
    <div className="report-view">
      <div className="report-status">
        <span className={`status-pill ${report.analysis_status === 'completed' ? 'pill-green' : 'pill-amber'}`}>
          {report.analysis_status}
        </span>
        {report.human_review_required && <span className="tag">HUMAN REVIEW REQUIRED</span>}
        {report.workflow_status && (
          <span className={`status-pill ${report.workflow_status === 'completed' ? 'pill-green' : 'pill-amber'}`}>
            Workflow {report.workflow_status}
          </span>
        )}
        {report.citation_validation_status && (
          <span className="status-pill">Citations {report.citation_validation_status}</span>
        )}
      </div>
      {report.complaint_summary && (
        <>
          <h4>Complaint details · #{report.complaint_summary.complaint_id}</h4>
          <div className="workflow-complaint">
            {([
              ['Received', report.complaint_summary.date_received],
              ['Product', report.complaint_summary.product],
              ['Sub-product', report.complaint_summary.sub_product],
              ['Issue', report.complaint_summary.issue],
              ['Sub-issue', report.complaint_summary.sub_issue],
              ['Company', report.complaint_summary.company],
              ['State', report.complaint_summary.state],
              ['Submitted via', report.complaint_summary.submitted_via],
            ] as const).map(([label, value]) => (
              <div key={label}><span>{label}</span><strong>{value || 'Not recorded'}</strong></div>
            ))}
          </div>
        </>
      )}
      {report.module_statuses && (
        <>
          <h4>Workflow modules</h4>
          <div className="workflow-modules">
            {([
              ['M5 V2 prediction', report.module_statuses.ml],
              ['Narrative NLP', report.module_statuses.narrative],
              ['Regulatory analysis', report.module_statuses.regulatory],
              ['Citation validation', report.module_statuses.citations],
            ] as const).map(([label, module]) => (
              <div key={label}>
                <strong>{label} · {module.status}</strong>
                <span>{module.message}</span>
              </div>
            ))}
          </div>
        </>
      )}
      {report.prediction && (
        <>
          <h4>Explainable ML estimate</h4>
          <PredictionExplanation prediction={report.prediction} />
        </>
      )}
      {report.narrative_findings && (
        <>
          <h4>Narrative NLP findings</h4>
          <p>Availability: <strong>{report.narrative_findings.narrative_availability}</strong>. {report.narrative_findings.message}</p>
          <p>
            Published labels: {report.narrative_findings.source_product || 'not recorded'} / {report.narrative_findings.source_issue || 'not recorded'}.
            {' '}Predicted labels: {report.narrative_findings.predicted_product || 'unavailable'} / {report.narrative_findings.predicted_issue || 'unavailable'}.
          </p>
          <p>Important terms: {report.narrative_findings.important_keywords.join(', ') || 'none available'}.</p>
          <p className="subtle">Narrative text is not included in this persisted analysis. Classifications are exploratory and require human review. Model: {report.narrative_findings.model_name} · {report.narrative_findings.model_version || 'version unavailable'}.</p>
          <ReportList title="Narrative model limitations" items={report.narrative_findings.model_limitations} />
        </>
      )}
      <h4>Summary</h4>
      <p>{report.summary}</p>

      {report.abstention_reason && (
        <>
          <h4>Abstention reason</h4>
          <p>{report.abstention_reason}</p>
        </>
      )}

      <h4>Potentially relevant regulations ({report.relevant_regulations?.length || 0})</h4>
      {(report.relevant_regulations || []).map((item) => (
        <div className="evidence-card" key={item.citation_id}>
          <strong>{item.document} · {item.section}</strong>
          <span className="subtle">Citation ID: {item.citation_id}</span>
          {item.source_url && (
            <a href={item.source_url} target="_blank" rel="noopener noreferrer">
              View official eCFR source
            </a>
          )}
          {(item.snapshot_date || item.effective_date) && (
            <span className="subtle">
              Snapshot: {item.snapshot_date || '—'} · Effective: {item.effective_date || '—'}
            </span>
          )}
          <p>{item.relevance}</p>
          <blockquote>{item.evidence_quote}</blockquote>
        </div>
      ))}
      {(!report.relevant_regulations || report.relevant_regulations.length === 0) && (
        <p className="subtle">No regulatory citations returned.</p>
      )}

      <ReportList title="Observations" items={report.observations} />
      <ReportList title="Missing information" items={report.missing_information} />
      <ReportList title="Limitations" items={report.limitations} />
      <ReportList title="Human review questions" items={report.human_review_questions} />
      {report.human_review_recommendation && (
        <>
          <h4>Human-review recommendation</h4>
          <p>{report.human_review_recommendation}</p>
        </>
      )}
    </div>
  )
}

function RetrievalView({ report }: { report: RegulatorySearchReport }) {
  return (
    <div className="report-view">
      <div className="report-status">
        <span className="status-pill">RETRIEVAL ONLY</span>
        <span className="tag">HUMAN REVIEW REQUIRED</span>
      </div>
      <p>{report.disclaimer}</p>
      <p className="subtle">Query: {report.query}</p>
      <h4>Retrieved official eCFR passages ({report.results.length})</h4>
      {report.results.map((item) => (
        <div className="evidence-card" key={item.chunk_id}>
          <strong>{item.document || 'Regulatory source'}{item.section ? ` · ${item.section}` : ''}</strong>
          <span className="subtle">Source chunk: {item.chunk_id}</span>
          <a href={item.source_url} target="_blank" rel="noopener noreferrer">
            View official eCFR source
          </a>
          <span className="subtle">
            Snapshot: {item.snapshot_date || '—'} · Effective: {item.effective_date || '—'}
          </span>
          <blockquote>{item.content}</blockquote>
        </div>
      ))}
      {report.results.length === 0 && (
        <p className="subtle">No official regulatory passages were retrieved.</p>
      )}
    </div>
  )
}

function ReportList({ title, items }: { title: string; items?: string[] }) {
  if (!items?.length) return null
  return (
    <>
      <h4>{title}</h4>
      <ul>{items.map((item, index) => <li key={`${title}-${index}`}>{item}</li>)}</ul>
    </>
  )
}

export default App
