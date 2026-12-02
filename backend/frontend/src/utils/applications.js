import { ApiError } from '../api/client.js'
import {
  APPLICATION_NEXT_STEP_MAX_LENGTH,
  APPLICATION_NOTES_MAX_LENGTH,
  APPLICATION_SOURCE_VALUES,
  APPLICATION_STATUS_VALUES,
  LIVE_APPLICATION_STATUSES,
  TEXT,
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

/** Editable application fields accepted by PATCH /api/applications/{id} (never status). */
export const APPLICATION_EDITABLE_FIELDS = [
  'role_title',
  'employer',
  'role_type',
  'source',
  'source_url',
  'applied_on',
  'closes_on',
  'next_step',
  'next_step_due',
  'resume_version_label',
  'notes',
]

function normaliseDateValue(value) {
  return value ? String(value).trim() || null : null
}

/**
 * Normalises application form values with the exact trimming rules shared by
 * createApplication and PATCH change detection.
 */
export function normaliseApplicationFields(values) {
  const input = values ?? {}
  return {
    role_title: String(input.role_title ?? '').trim(),
    employer: String(input.employer ?? '').trim(),
    role_type: String(input.role_type ?? '').trim(),
    source: typeof input.source === 'string' ? input.source : '',
    source_url: String(input.source_url ?? '').trim(),
    applied_on: normaliseDateValue(input.applied_on),
    closes_on: normaliseDateValue(input.closes_on),
    next_step: typeof input.next_step === 'string' ? input.next_step : '',
    next_step_due: normaliseDateValue(input.next_step_due),
    resume_version_label: String(input.resume_version_label ?? '').trim(),
    notes: typeof input.notes === 'string' ? input.notes : '',
  }
}

/**
 * Returns only the editable application fields whose post-normalisation value
 * differs between the loaded record and the draft form.
 */
export function diffApplicationFields(loaded, draft) {
  const before = normaliseApplicationFields(loaded)
  const after = normaliseApplicationFields(draft)
  const changes = {}
  for (const field of APPLICATION_EDITABLE_FIELDS) {
    if (before[field] !== after[field]) {
      changes[field] = after[field]
    }
  }
  return changes
}

/**
 * Returns true only when `value` parses as an `http:` or `https:` URL (C-13 S7-1).
 * Any other scheme (`ftp:`, `ftps:`, `javascript:`, etc.) or malformed string renders as plain text.
 */
export function isSafeHttpUrl(value) {
  const trimmed = String(value ?? '').trim()
  if (!trimmed) return false
  try {
    const parsed = new URL(trimmed)
    return parsed.protocol === 'http:' || parsed.protocol === 'https:'
  } catch {
    return false
  }
}

/** Sorts application status events strictly by server `sequence` ascending. */
export function sortStatusEvents(events) {
  const list = Array.isArray(events) ? events : []
  return [...list].sort((a, b) => Number(a?.sequence ?? 0) - Number(b?.sequence ?? 0))
}

/** Editable contact text fields. */
export const CONTACT_SCALAR_FIELDS = ['name', 'organisation', 'role', 'email']

/** Trims contact scalar fields consistently across create and PATCH diffing. */
export function normaliseContactScalarFields(values) {
  const input = values ?? {}
  return {
    name: String(input.name ?? '').trim(),
    organisation: String(input.organisation ?? '').trim(),
    role: String(input.role ?? '').trim(),
    email: String(input.email ?? '').trim(),
  }
}

/** Converts loaded server phone objects (`e164`, `label`) into form row shape. */
export function loadedPhoneRows(phoneNumbers) {
  const list = Array.isArray(phoneNumbers) ? phoneNumbers : []
  return list.map((row) => ({
    number: String(row?.e164 ?? row?.number ?? '').trim(),
    label: String(row?.label ?? '').trim(),
  }))
}

/**
 * Normalises editable phone rows for submission, keeping rows 1-to-1 with the
 * screen (including blank rows) so 0-based server errors land on the right row.
 */
export function normalisePhoneRows(rows) {
  const list = Array.isArray(rows) ? rows : []
  return list.map((row) => ({
    number: String(row?.number ?? '').trim(),
    label: String(row?.label ?? '').trim(),
  }))
}

/**
 * Compares normalised draft phone rows against the loaded contact's phone numbers
 * by value so editing and reverting a row leaves `phone_numbers` out of PATCH.
 */
export function phoneRowsChanged(loadedPhoneNumbers, draftRows) {
  const before = loadedPhoneRows(loadedPhoneNumbers)
  const after = normalisePhoneRows(draftRows)
  if (before.length !== after.length) return true
  for (let index = 0; index < before.length; index += 1) {
    if (before[index].number !== after[index].number || before[index].label !== after[index].label) {
      return true
    }
  }
  return false
}

/** Computes changed contact fields, omitting `phone_numbers` when unchanged. */
export function diffContactFields(loadedContact, draftScalars, draftPhoneRows) {
  const before = normaliseContactScalarFields(loadedContact)
  const after = normaliseContactScalarFields(draftScalars)
  const changes = {}
  for (const field of CONTACT_SCALAR_FIELDS) {
    if (before[field] !== after[field]) {
      changes[field] = after[field]
    }
  }
  if (phoneRowsChanged(loadedContact?.phone_numbers, draftPhoneRows)) {
    changes.phone_numbers = normalisePhoneRows(draftPhoneRows)
  }
  return changes
}

function firstString(value) {
  if (!Array.isArray(value)) return null
  return value.find((item) => typeof item === 'string' && item.length > 0) ?? null
}

/**
 * Extracts `phone_numbers` validation errors across all three DRF shapes in the contract:
 * 1. Top-level array (`["This field may not be null."]`) -> `groupError`
 * 2. Object with `non_field_errors` (`{"non_field_errors": [...]}`) -> `groupError`
 * 3. Index-keyed object (`{"0": {"number": [...]}, "1": {"label": [...]}}`) -> `rowErrors[index]`
 */
export function extractPhoneNumberErrors(error) {
  const empty = { groupError: null, rowErrors: {}, hasErrors: false }
  if (!(error instanceof ApiError) || error.status !== 400) return empty

  const raw = error.details?.phone_numbers
  if (!raw) return empty

  let groupError = null
  const rowErrors = {}

  if (Array.isArray(raw)) {
    groupError = firstString(raw)
  } else if (typeof raw === 'object') {
    groupError = firstString(raw.non_field_errors)
    for (const [key, entry] of Object.entries(raw)) {
      if (!/^\d+$/.test(key) || !entry || typeof entry !== 'object' || Array.isArray(entry)) continue
      const numberError = firstString(entry.number)
      const labelError = firstString(entry.label)
      if (numberError || labelError) {
        rowErrors[Number(key)] = {
          ...(numberError ? { number: numberError } : {}),
          ...(labelError ? { label: labelError } : {}),
        }
      }
    }
  }

  return {
    groupError,
    rowErrors,
    hasErrors: Boolean(groupError) || Object.keys(rowErrors).length > 0,
  }
}

/** Shared status pill class names for the applications list and detail pages. */
export function applicationStatusClass(status) {
  if (LIVE_APPLICATION_STATUSES.includes(status)) return 'application-status application-status--live'
  if (status === 'Offer') return 'application-status application-status--offer'
  return 'application-status application-status--neutral'
}

/** Shared select options for application source choices. */
export function applicationSourceOptions() {
  return [
    { value: '', label: TEXT.applicationSourceNone },
    ...APPLICATION_SOURCE_VALUES.map((value) => ({
      value,
      label: TEXT.applicationSourceLabels[value] ?? value,
    })),
  ]
}
