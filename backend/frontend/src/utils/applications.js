import {
  APPLICATION_NEXT_STEP_MAX_LENGTH,
  APPLICATION_NOTES_MAX_LENGTH,
  APPLICATION_STATUS_VALUES,
  LIVE_APPLICATION_STATUSES,
  VALIDATION,
} from '../constants.js'

/** Query value for filtering to active pipeline stages (Applied, Contacted, Interview). */
export const APPLICATION_STATUS_LIVE = 'live'

/** Columns the list table can sort by, in table order (`-<field>` for descending). */
export const APPLICATION_SORT_FIELDS = [
  'role_title',
  'employer',
  'status',
  'applied_on',
  'closes_on',
  'next_step_due',
]

const SORT_FIELD_SET = new Set(APPLICATION_SORT_FIELDS)
const TEXT_SORT_FIELDS = new Set(['role_title', 'employer'])

function isValidStatusFilter(value) {
  return value === APPLICATION_STATUS_LIVE || APPLICATION_STATUS_VALUES.includes(value)
}

function isValidSort(value) {
  if (!value) return false
  const field = value.startsWith('-') ? value.slice(1) : value
  return SORT_FIELD_SET.has(field)
}

/**
 * Reads the list controls' state from URL search params. Unknown status or
 * sort values fall back safely to unfiltered / server order so a hand-edited
 * address never breaks the table or desynchronises controls.
 */
export function applicationListStateFromParams(params) {
  const q = (params.get('q') ?? '').trim()
  const rawStatus = (params.get('status') ?? '').trim()
  const rawSort = (params.get('sort') ?? '').trim()
  return {
    q,
    status: isValidStatusFilter(rawStatus) ? rawStatus : '',
    sort: isValidSort(rawSort) ? rawSort : '',
  }
}

/**
 * Serialises list filter and sort state back into URLSearchParams in fixed key
 * order (`q`, `status`, `sort`), omitting empty values and default order.
 */
export function applicationListParamsFromState({ q = '', status = '', sort = '' }) {
  const params = new URLSearchParams()
  const trimmedQ = String(q).trim()
  const trimmedStatus = String(status).trim()
  const trimmedSort = String(sort).trim()
  if (trimmedQ) params.set('q', trimmedQ)
  if (isValidStatusFilter(trimmedStatus)) params.set('status', trimmedStatus)
  if (isValidSort(trimmedSort)) params.set('sort', trimmedSort)
  return params
}

/**
 * Filters applications in the browser while preserving the order returned by
 * the server.
 */
export function filterApplications(applications, { q = '', status = '' } = {}) {
  const list = Array.isArray(applications) ? applications : []
  const needle = String(q ?? '').trim().toLocaleLowerCase('en-AU')

  return list.filter((application) => {
    if (status === APPLICATION_STATUS_LIVE) {
      if (!LIVE_APPLICATION_STATUSES.includes(application.status)) return false
    } else if (status && application.status !== status) {
      return false
    }

    if (needle) {
      const role = String(application.role_title ?? '').toLocaleLowerCase('en-AU')
      const employer = String(application.employer ?? '').toLocaleLowerCase('en-AU')
      if (!role.includes(needle) && !employer.includes(needle)) return false
    }

    return true
  })
}

function compareText(a, b, descending) {
  const result = String(a ?? '').localeCompare(String(b ?? ''), 'en-AU', { sensitivity: 'base' })
  return descending ? -result : result
}

function compareStatus(a, b, descending) {
  const rankOf = (value) => {
    const idx = APPLICATION_STATUS_VALUES.indexOf(value)
    return idx === -1 ? APPLICATION_STATUS_VALUES.length : idx
  }
  const rankA = rankOf(a)
  const rankB = rankOf(b)
  if (rankA !== rankB) {
    if (rankA === APPLICATION_STATUS_VALUES.length) return 1
    if (rankB === APPLICATION_STATUS_VALUES.length) return -1
    return descending ? rankB - rankA : rankA - rankB
  }
  return compareText(a, b, descending)
}

function compareDatesBlankLast(a, b, descending) {
  const hasA = Boolean(a)
  const hasB = Boolean(b)
  if (!hasA && !hasB) return 0
  if (!hasA) return 1
  if (!hasB) return -1
  if (a === b) return 0
  return descending ? (b > a ? 1 : -1) : (a > b ? 1 : -1)
}

function compareApplicationPair(a, b, field, descending) {
  if (TEXT_SORT_FIELDS.has(field)) {
    return compareText(a[field], b[field], descending)
  }
  if (field === 'status') {
    return compareStatus(a.status, b.status, descending)
  }
  const dateResult = compareDatesBlankLast(a[field], b[field], descending)
  if (dateResult !== 0) return dateResult
  if (field === 'next_step_due') {
    const stepA = String(a.next_step ?? '').trim()
    const stepB = String(b.next_step ?? '').trim()
    if (Boolean(stepA) !== Boolean(stepB)) return stepA ? -1 : 1
    if (stepA && stepB) return compareText(stepA, stepB, descending)
  }
  return 0
}

/**
 * Sorts applications in the browser when a column sort is chosen.
 *
 * When `sort` is empty (the default), the input array's server-provided order is
 * returned untouched — never re-sorted by `created_at` on the client.
 */
export function sortApplications(applications, sort = '') {
  const list = Array.isArray(applications) ? applications : []
  if (!isValidSort(sort)) return list

  const descending = sort.startsWith('-')
  const field = descending ? sort.slice(1) : sort

  return list
    .map((item, index) => ({ item, index }))
    .sort((a, b) => compareApplicationPair(a.item, b.item, field, descending) || a.index - b.index)
    .map(({ item }) => item)
}

/**
 * Client-side validation for creating an application. Keyed by API field names
 * so a server 400's `details` overwrites them consistently. Only checks required
 * fields and the documented long-text ceilings (code points match Python `len()`).
 */
export function validateApplicationCreate(values) {
  const errors = {}
  if (!String(values.role_title ?? '').trim()) {
    errors.role_title = VALIDATION.applicationRoleTitleRequired
  }
  if (!String(values.employer ?? '').trim()) {
    errors.employer = VALIDATION.applicationEmployerRequired
  }
  if ([...String(values.next_step ?? '')].length > APPLICATION_NEXT_STEP_MAX_LENGTH) {
    errors.next_step = VALIDATION.applicationNextStepTooLong
  }
  if ([...String(values.notes ?? '')].length > APPLICATION_NOTES_MAX_LENGTH) {
    errors.notes = VALIDATION.applicationNotesTooLong
  }
  return errors
}
