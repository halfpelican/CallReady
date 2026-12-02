import {
  COVER_LETTER_ALREADY_LINKED_CODE,
  DOCUMENT_ALREADY_LINKED_CODE,
  JOB_AD_ALREADY_LINKED_CODE,
  RESUME_ALREADY_LINKED_CODE,
  TOO_MANY_DOCUMENTS_CODE,
} from '../api/applications.js'
import { ApiError } from '../api/client.js'
import { INGESTION_IN_FLIGHT_CODE } from '../api/ingestion.js'
import {
  APPLICATION_DOCUMENT_KINDS,
  APPLICATION_DRAFT,
  APPLICATION_NEXT_STEP_MAX_LENGTH,
  APPLICATION_NOTES_MAX_LENGTH,
  APPLICATION_SOURCE_VALUES,
  APPLICATION_STATUS_VALUES,
  DOCUMENT_STATUS,
  LIVE_APPLICATION_STATUSES,
  SNAPSHOT_DOCUMENT_KINDS,
  TEXT,
  VALIDATION,
} from '../constants.js'
import { extractFieldErrors } from './fieldErrors.js'
import { whenToRetry } from './retryAfter.js'
import { failureFor } from './uploadFailure.js'
import { screenFile } from './uploads.js'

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

const DOCUMENT_TEXT_STATUSES = new Set([
  DOCUMENT_STATUS.indexed,
  DOCUMENT_STATUS.partiallyIndexed,
  DOCUMENT_STATUS.indexingFailed,
])

const DOCUMENT_KIND_RANK = Object.fromEntries(
  APPLICATION_DOCUMENT_KINDS.map((kind, index) => [kind, index]),
)

function documentKindRank(kind) {
  return Object.hasOwn(DOCUMENT_KIND_RANK, kind) ? DOCUMENT_KIND_RANK[kind] : APPLICATION_DOCUMENT_KINDS.length
}

function instantMillis(isoTimestamp) {
  if (!isoTimestamp) return 0
  const parsed = Date.parse(isoTimestamp)
  return Number.isNaN(parsed) ? 0 : parsed
}

function compareCodePoints(a, b) {
  const left = String(a ?? '')
  const right = String(b ?? '')
  if (left < right) return -1
  if (left > right) return 1
  return 0
}

/** True when a document status holds stored extracted text usable for Applied. */
export function documentHasExtractedText(status) {
  return DOCUMENT_TEXT_STATUSES.has(status)
}

/** True when `kind` is one of the snapshot kinds locked outside Draft. */
export function isSnapshotKind(kind) {
  return SNAPSHOT_DOCUMENT_KINDS.includes(kind)
}

/** Whether removing a document link of `kind` is permitted at `applicationStatus`. */
export function canUnlinkDocument(kind, applicationStatus) {
  return applicationStatus === APPLICATION_DRAFT || !isSnapshotKind(kind)
}

/** Display label for a document link kind; blank or unknown kinds fall back to Other. */
export function documentKindLabel(kind) {
  return Object.hasOwn(TEXT.applicationDocumentKinds, kind)
    ? TEXT.applicationDocumentKinds[kind]
    : TEXT.applicationDocumentKinds.other
}

/** Select options for document link kinds in fixed server order. */
export function applicationDocumentKindOptions() {
  return APPLICATION_DOCUMENT_KINDS.map((value) => ({
    value,
    label: documentKindLabel(value),
  }))
}

/**
 * Sorts linked documents in exact contract order: kind (`job_ad`, `resume`,
 * `cover_letter`, `other`, then any blank or unknown kind), then `linked_at`
 * compared as instants, then `document_id` by code point.
 */
export function sortLinkedDocuments(documents) {
  const list = Array.isArray(documents) ? documents : []
  return [...list].sort((a, b) => {
    const rankDiff = documentKindRank(a?.kind) - documentKindRank(b?.kind)
    if (rankDiff !== 0) return rankDiff
    const timeDiff = instantMillis(a?.linked_at) - instantMillis(b?.linked_at)
    if (timeDiff !== 0) return timeDiff
    return compareCodePoints(a?.document_id, b?.document_id)
  })
}

/**
 * Sorts linked meetings in exact contract order: oldest `meeting_date` first,
 * then `linked_at` compared as instants, then `meeting_id` by code point.
 */
export function sortLinkedMeetings(meetings) {
  const list = Array.isArray(meetings) ? meetings : []
  return [...list].sort((a, b) => {
    const dateDiff = compareDatesBlankLast(a?.meeting_date, b?.meeting_date, false)
    if (dateDiff !== 0) return dateDiff
    const timeDiff = instantMillis(a?.linked_at) - instantMillis(b?.linked_at)
    if (timeDiff !== 0) return timeDiff
    return compareCodePoints(a?.meeting_id, b?.meeting_id)
  })
}

/** Source modes supported by the document and job-ad picker UI. */
export const DOCUMENT_SOURCE = {
  existing: 'existing',
  upload: 'upload',
  paste: 'paste',
}

/** Builds a safe `.txt` filename for uploaded pasted job-ad text. */
export function safeJobAdFilename(title) {
  const slug = String(title ?? '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60)
    .replace(/-+$/, '')
  return slug ? `job-ad-${slug}.txt` : 'job-ad.txt'
}

/**
 * Picks the first snapshot kind not yet present on `documents`, falling back to
 * `other` so opening "Link a document" offers a non-conflicting default.
 */
export function defaultDocumentKindFor(documents) {
  const existingKinds = new Set((Array.isArray(documents) ? documents : []).map((doc) => doc?.kind))
  for (const kind of SNAPSHOT_DOCUMENT_KINDS) {
    if (!existingKinds.has(kind)) return kind
  }
  return APPLICATION_DOCUMENT_KINDS[APPLICATION_DOCUMENT_KINDS.length - 1]
}

const SNAPSHOT_ALREADY_LINKED_MESSAGES = {
  [SNAPSHOT_DOCUMENT_KINDS[0]]: TEXT.applicationJobAdAlreadyLinked,
  [SNAPSHOT_DOCUMENT_KINDS[1]]: TEXT.applicationResumeAlreadyLinked,
  [SNAPSHOT_DOCUMENT_KINDS[2]]: TEXT.applicationCoverLetterAlreadyLinked,
}

/** Returns the single-holder refusal sentence for a snapshot document kind, or null. */
export function snapshotKindAlreadyLinkedMessage(kind) {
  return SNAPSHOT_ALREADY_LINKED_MESSAGES[kind] ?? null
}

/**
 * Maps a `POST /api/applications/{id}/documents` failure into safe display state,
 * always checking HTTP `status` before `code`. Returns `null` on `401`.
 */
export function documentLinkFailure(error) {
  if (error instanceof ApiError && error.status === 401) return null

  if (error instanceof ApiError && error.status === 404) {
    return {
      message: TEXT.applicationDocumentNotFound,
      notFound: true,
      fieldErrors: {},
      addNothingChanged: false,
    }
  }
  if (error instanceof ApiError && error.status === 403) {
    return {
      message: TEXT.applicationDocumentLinkNotPermitted,
      notFound: false,
      fieldErrors: {},
      addNothingChanged: true,
    }
  }
  if (error instanceof ApiError && error.status === 409) {
    let message = TEXT.applicationDocumentLinkRejected
    let addNothingChanged = false
    if (error.code === JOB_AD_ALREADY_LINKED_CODE) {
      message = TEXT.applicationJobAdAlreadyLinked
      addNothingChanged = true
    } else if (error.code === RESUME_ALREADY_LINKED_CODE) {
      message = TEXT.applicationResumeAlreadyLinked
      addNothingChanged = true
    } else if (error.code === COVER_LETTER_ALREADY_LINKED_CODE) {
      message = TEXT.applicationCoverLetterAlreadyLinked
      addNothingChanged = true
    } else if (error.code === DOCUMENT_ALREADY_LINKED_CODE) {
      message = TEXT.applicationDocumentAlreadyLinked
      addNothingChanged = true
    } else if (error.code === TOO_MANY_DOCUMENTS_CODE) {
      message = TEXT.applicationTooManyDocuments
    }
    return { message, notFound: false, fieldErrors: {}, addNothingChanged }
  }
  if (error instanceof ApiError && error.status === 429) {
    return {
      message: TEXT.applicationDocumentLinkRateLimited(whenToRetry(error.retryAfter)),
      notFound: false,
      fieldErrors: {},
      addNothingChanged: false,
    }
  }
  if (error instanceof ApiError && error.status === 400) {
    const extracted = extractFieldErrors(error, ['document', 'kind'])
    const hasFieldErrors = Object.keys(extracted.fieldErrors).length > 0
    return {
      message: hasFieldErrors ? TEXT.checkHighlightedFields : TEXT.applicationDocumentLinkRejected,
      notFound: false,
      fieldErrors: extracted.fieldErrors,
      addNothingChanged: false,
    }
  }
  if (error instanceof ApiError) {
    return {
      message: error.message || TEXT.applicationDocumentLinkRejected,
      notFound: false,
      fieldErrors: {},
      addNothingChanged: false,
    }
  }
  return {
    message: TEXT.applicationDocumentLinkRejected,
    notFound: false,
    fieldErrors: {},
    addNothingChanged: false,
  }
}

/**
 * Maps a `POST /api/documents` upload failure during application linking or
 * "Mark as applied", reading `failureFor(error).document` on `422`.
 */
export function documentUploadFailure(error, fallbackTitle) {
  if (error instanceof ApiError && error.status === 401) return null

  if (error instanceof ApiError && error.status === 429) {
    return {
      message:
        error.code === INGESTION_IN_FLIGHT_CODE
          ? TEXT.applicationUploadInFlight
          : TEXT.applicationUploadRateLimited(whenToRetry(error.retryAfter)),
      detailMessage: null,
      storedDoc: null,
      canContinueLinking: false,
      titleError: null,
      duplicateHint: false,
    }
  }

  const failure = failureFor(error)
  if (error instanceof ApiError && error.status === 422) {
    const stored = failure.document
    const docId = stored?.doc_id ?? null
    const status = stored?.status ?? null
    const title = stored?.title || fallbackTitle

    if (status === DOCUMENT_STATUS.indexingFailed && docId) {
      return {
        message: TEXT.applicationUpload422IndexingFailed(title),
        detailMessage: null,
        storedDoc: { doc_id: docId, title, status },
        canContinueLinking: true,
        titleError: null,
        duplicateHint: false,
      }
    }

    return {
      message: TEXT.applicationUpload422NoText(title),
      detailMessage: failure.message ?? null,
      storedDoc: docId ? { doc_id: docId, title, status } : null,
      canContinueLinking: false,
      titleError: null,
      duplicateHint: false,
    }
  }

  return {
    message: failure.message || TEXT.uploadRejected,
    detailMessage:
      failure.titleError && failure.message && failure.message !== TEXT.uploadRejected
        ? failure.message
        : null,
    storedDoc: null,
    canContinueLinking: false,
    titleError: failure.titleError ?? null,
    duplicateHint: error instanceof ApiError && error.status === 409,
  }
}

/**
 * Validates fields for one of the three document sources (`existing`, `upload`,
 * `paste`) before any request is sent.
 */
export function validateDocumentSourceInputs({
  source,
  selectedDocId,
  selectableDocs,
  requireExtractedText,
  file,
  uploadTitle,
  pasteTitle,
  pasteText,
}) {
  const fieldErrors = {}

  if (source === DOCUMENT_SOURCE.existing) {
    if (!selectedDocId) {
      fieldErrors.document = VALIDATION.applicationDocumentRequired
    } else if (requireExtractedText) {
      const match = (selectableDocs ?? []).find((doc) => doc.doc_id === selectedDocId)
      if (!match || !documentHasExtractedText(match.status)) {
        fieldErrors.document = VALIDATION.applicationDocumentRequired
      }
    }
  } else if (source === DOCUMENT_SOURCE.upload) {
    if (!file) {
      fieldErrors.file = VALIDATION.applicationFileRequired
    } else {
      const fileError = screenFile(file)
      if (fileError) fieldErrors.file = fileError
    }
    if (!String(uploadTitle ?? '').trim()) {
      fieldErrors.uploadTitle = VALIDATION.documentTitleRequired
    }
  } else {
    if (!String(pasteTitle ?? '').trim()) {
      fieldErrors.pasteTitle = VALIDATION.applicationJobAdTitleRequired
    }
    if (!String(pasteText ?? '').trim()) {
      fieldErrors.pasteText = VALIDATION.applicationJobAdTextRequired
    }
  }

  return fieldErrors
}

/**
 * Builds the `uploadDocument` payload for `upload` or `paste`, failing closed if
 * `ownerRole` is missing (C-15: never omit `visible_to_roles` or fall back to null).
 */
export function buildApplicationUploadPayload({
  source,
  file,
  uploadTitle,
  pasteTitle,
  pasteText,
  ownerRole,
}) {
  const role = typeof ownerRole === 'string' ? ownerRole.trim() : ''
  if (!role) {
    return { errorMessage: TEXT.applicationUploadRoleMissing, fieldErrors: {}, payload: null }
  }

  if (source === DOCUMENT_SOURCE.paste) {
    const title = String(pasteTitle ?? '').trim()
    const txtFile = new File([String(pasteText ?? '')], safeJobAdFilename(title), { type: 'text/plain' })
    const fileError = screenFile(txtFile)
    if (fileError) {
      return { errorMessage: TEXT.checkHighlightedFields, fieldErrors: { pasteText: fileError }, payload: null }
    }
    return {
      errorMessage: null,
      fieldErrors: {},
      payload: { file: txtFile, title, visibleToRoles: [role] },
    }
  }

  return {
    errorMessage: null,
    fieldErrors: {},
    payload: { file, title: String(uploadTitle ?? '').trim(), visibleToRoles: [role] },
  }
}
