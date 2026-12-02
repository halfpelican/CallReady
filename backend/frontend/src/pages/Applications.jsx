import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { createApplication, listApplications, TOO_MANY_APPLICATIONS_CODE } from '../api/applications.js'
import { ApiError } from '../api/client.js'
import { ActiveFilterList, SortHeader } from '../components/Browse.jsx'
import Button from '../components/Button.jsx'
import Notice from '../components/Notice.jsx'
import NotPermitted from '../components/NotPermitted.jsx'
import SelectInput from '../components/SelectInput.jsx'
import TextAreaInput from '../components/TextAreaInput.jsx'
import TextInput from '../components/TextInput.jsx'
import {
  APPLICATION_STATUS_VALUES,
  TEXT,
} from '../constants.js'
import useApiResource from '../hooks/useApiResource.js'
import useDocumentTitle from '../hooks/useDocumentTitle.js'
import {
  APPLICATION_STATUS_LIVE,
  applicationListParamsFromState,
  applicationListStateFromParams,
  applicationSourceOptions,
  applicationStatusClass,
  filterApplications,
  sortApplications,
  validateApplicationCreate,
} from '../utils/applications.js'
import { formatDate } from '../utils/dates.js'
import { extractFieldErrors } from '../utils/fieldErrors.js'
import { whenToRetry } from '../utils/retryAfter.js'
import './Repository.css'
import './Applications.css'

/** Editable create fields accepted by POST /api/applications (`status` is omitted). */
const CREATE_FIELDS = [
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

const EMPTY_FORM = {
  role_title: '',
  employer: '',
  role_type: '',
  source: '',
  source_url: '',
  applied_on: '',
  closes_on: '',
  next_step: '',
  next_step_due: '',
  resume_version_label: '',
  notes: '',
}

const SOURCE_OPTIONS = applicationSourceOptions()

const STATUS_FILTER_OPTIONS = [
  { value: '', label: TEXT.applicationsFilterStatusAll },
  { value: APPLICATION_STATUS_LIVE, label: TEXT.applicationsFilterStatusLive },
  ...APPLICATION_STATUS_VALUES.map((value) => ({ value, label: value })),
]

const COLUMNS = [
  { field: 'role_title', label: TEXT.applicationsColumnRole },
  { field: 'employer', label: TEXT.applicationsColumnEmployer },
  { field: 'status', label: TEXT.applicationsColumnStatus },
  { field: 'applied_on', label: TEXT.applicationsColumnApplied },
  { field: 'closes_on', label: TEXT.applicationsColumnCloses },
  { field: 'next_step_due', label: TEXT.applicationsColumnNextStep },
]

function formatOptionalDate(isoDate) {
  if (!isoDate) return ''
  return formatDate(isoDate)
}

function DateCell({ isoDate }) {
  const formatted = formatOptionalDate(isoDate)
  if (!formatted) return '—'
  return <time dateTime={isoDate}>{formatted}</time>
}

/**
 * Search-by-text filter form: held as a draft until submitted so typing never
 * pushes a browser history entry per keystroke. Syncs from the URL during render
 * when Back or "Clear filters" changes `applied`.
 */
function SearchFilterForm({ applied, onApply }) {
  const [draft, setDraft] = useState(applied)
  const [seen, setSeen] = useState(applied)
  if (applied !== seen) {
    setSeen(applied)
    setDraft(applied)
  }

  function handleSubmit(event) {
    event.preventDefault()
    onApply(draft)
  }

  return (
    <form
      className="applications-filters__search"
      aria-label={TEXT.applicationsFilterFormLabel}
      noValidate
      onSubmit={handleSubmit}
    >
      <TextInput
        label={TEXT.applicationsFilterQLabel}
        hint={TEXT.applicationsFilterQHint}
        type="search"
        name="q"
        value={draft}
        autoComplete="off"
        onChange={(event) => setDraft(event.target.value)}
        action={
          <Button type="submit" variant="secondary">
            {TEXT.repositoryFilterSubmit}
          </Button>
        }
      />
    </form>
  )
}

/**
 * The applications list table as a pure view. All values come from the caller's
 * own applications and are rendered strictly as text.
 */
export function ApplicationsTable({ applications, sort, onSort, linkState }) {
  return (
    <div className="table-scroll" role="region" aria-labelledby="applications-list-heading" tabIndex={0}>
      <table className="data-table">
        <caption className="visually-hidden">{TEXT.applicationsTableCaption}</caption>
        <thead>
          <tr>
            {COLUMNS.map((column) => (
              <SortHeader
                key={column.field}
                label={column.label}
                field={column.field}
                sort={sort}
                onSort={onSort}
              />
            ))}
          </tr>
        </thead>
        <tbody>
          {applications.map((application) => {
            const dueFormatted = formatOptionalDate(application.next_step_due)
            const hasStep = Boolean(application.next_step)
            const hasDue = Boolean(dueFormatted)
            return (
              <tr key={application.application_id}>
                <th scope="row" className="data-table__title">
                  <Link
                    to={`/applications/${encodeURIComponent(application.application_id)}`}
                    state={linkState}
                  >
                    {application.role_title}
                  </Link>
                </th>
                <td>{application.employer}</td>
                <td className="data-table__status">
                  <span className={applicationStatusClass(application.status)}>{application.status}</span>
                </td>
                <td className="data-table__meta">
                  <DateCell isoDate={application.applied_on} />
                </td>
                <td className="data-table__meta">
                  <DateCell isoDate={application.closes_on} />
                </td>
                <td className="applications-table__next-step">
                  {hasStep ? <span>{application.next_step}</span> : null}
                  {hasStep && hasDue ? ' ' : null}
                  {hasDue ? (
                    <span className="applications-table__due">
                      <time dateTime={application.next_step_due}>{TEXT.applicationsNextStepDue(dueFormatted)}</time>
                    </span>
                  ) : null}
                  {!hasStep && !hasDue ? '—' : null}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

/**
 * CR-01 / CR-08 applications list page, with adding a new application.
 *
 * Accessible to any signed-in user regardless of role (owner-only on the
 * server). Filtering and sorting run in the browser over `GET /api/applications`
 * and live in the URL (`?q=&status=&sort=`). By default (no `sort` parameter),
 * items remain in the exact order returned by the server.
 */
export default function Applications() {
  useDocumentTitle(TEXT.applicationsHeading)
  const location = useLocation()
  const [params, setParams] = useSearchParams()
  const applied = applicationListStateFromParams(params)
  const query = applicationListParamsFromState(applied).toString()
  const deletedTitle = typeof location.state?.deleted === 'string' ? location.state.deleted : null

  const applicationsResource = useApiResource(listApplications)
  const applications = applicationsResource.data ?? []

  const [formOpen, setFormOpen] = useState(false)
  const [values, setValues] = useState(EMPTY_FORM)
  const [fieldErrors, setFieldErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [createdNotice, setCreatedNotice] = useState(null)
  const [focusRequest, setFocusRequest] = useState(null)

  const inFlight = useRef(false)
  const headingRef = useRef(null)
  const addButtonRef = useRef(null)
  const roleTitleRef = useRef(null)
  const errorSummaryRef = useRef(null)
  const listHeadingRef = useRef(null)

  useEffect(() => {
    if (deletedTitle) headingRef.current?.focus()
  }, [deletedTitle])

  useEffect(() => {
    if (!focusRequest) return
    const targetRef = {
      heading: headingRef,
      addButton: addButtonRef,
      roleTitle: roleTitleRef,
      errorSummary: errorSummaryRef,
      listHeading: listHeadingRef,
    }[focusRequest.target]
    targetRef?.current?.focus()
  }, [focusRequest])

  function updateParams(changes) {
    const next = applicationListParamsFromState({ ...applied, ...changes })
    if (next.toString() === query) return
    setParams(next)
  }

  function openForm() {
    setCreatedNotice(null)
    setFormError(null)
    setFieldErrors({})
    setFormOpen(true)
    setFocusRequest({ target: 'roleTitle' })
  }

  function cancelForm() {
    if (submitting) return
    setValues(EMPTY_FORM)
    setFieldErrors({})
    setFormError(null)
    setFormOpen(false)
    setFocusRequest({ target: 'addButton' })
  }

  function handleChange(event) {
    const { name, value } = event.target
    setValues((current) => ({ ...current, [name]: value }))
    setFieldErrors((current) => (current[name] ? { ...current, [name]: undefined } : current))
  }

  function handleCreateFailure(error) {
    if (!(error instanceof ApiError)) {
      setFieldErrors({})
      setFormError(TEXT.applicationCreateRejected)
      setFocusRequest({ target: 'errorSummary' })
      return
    }
    if (error.status === 409) {
      setFieldErrors({})
      setFormError(error.code === TOO_MANY_APPLICATIONS_CODE ? TEXT.applicationsAtLimit : TEXT.applicationCreateRejected)
      setFocusRequest({ target: 'errorSummary' })
      return
    }
    if (error.status === 429) {
      setFieldErrors({})
      setFormError(TEXT.applicationRateLimited(whenToRetry(error.retryAfter)))
      setFocusRequest({ target: 'errorSummary' })
      return
    }
    if (error.status === 400) {
      const extracted = extractFieldErrors(error, CREATE_FIELDS)
      if (Object.keys(extracted.fieldErrors).length > 0) {
        setFieldErrors(extracted.fieldErrors)
        setFormError(TEXT.checkHighlightedFields)
      } else {
        setFieldErrors({})
        setFormError(TEXT.applicationCreateRejected)
      }
      setFocusRequest({ target: 'errorSummary' })
      return
    }
    setFieldErrors({})
    setFormError(error.message)
    setFocusRequest({ target: 'errorSummary' })
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (inFlight.current) return
    setCreatedNotice(null)

    const clientErrors = validateApplicationCreate(values)
    setFieldErrors(clientErrors)
    if (Object.keys(clientErrors).length > 0) {
      setFormError(TEXT.checkHighlightedFields)
      setFocusRequest({ target: 'errorSummary' })
      return
    }

    setFormError(null)
    inFlight.current = true
    setSubmitting(true)
    try {
      const created = await createApplication(values)
      const roleTitle = created?.role_title ?? values.role_title.trim()
      const employer = created?.employer ?? values.employer.trim()
      setValues(EMPTY_FORM)
      setFieldErrors({})
      setFormError(null)
      setFormOpen(false)
      setCreatedNotice({
        message: TEXT.applicationCreated(roleTitle, employer),
        applicationId: created?.application_id ?? null,
      })
      setFocusRequest({ target: 'heading' })
      applicationsResource.reload()
    } catch (error) {
      handleCreateFailure(error)
    } finally {
      inFlight.current = false
      setSubmitting(false)
    }
  }

  const activeFilters = [
    applied.q ? { key: 'q', name: TEXT.applicationsFilterNameQ, value: applied.q } : null,
    applied.status
      ? {
          key: 'status',
          name: TEXT.applicationsFilterNameStatus,
          value: applied.status === APPLICATION_STATUS_LIVE ? TEXT.applicationsFilterStatusLive : applied.status,
        }
      : null,
  ].filter(Boolean)

  const isFiltered = activeFilters.length > 0
  const filtered = filterApplications(applications, applied)
  const visible = sortApplications(filtered, applied.sort)

  let statusLine = ''
  let listContent = null
  if (applicationsResource.loading) {
    statusLine = TEXT.loadingApplications
  } else if (applicationsResource.error?.status === 403) {
    listContent = <NotPermitted />
  } else if (applicationsResource.error) {
    listContent = (
      <>
        <Notice variant="error" title={TEXT.applicationsLoadFailed}>
          {applicationsResource.error.message}
        </Notice>
        <div className="repository-page__actions">
          <Button variant="secondary" onClick={applicationsResource.reload}>
            {TEXT.uploadRetry}
          </Button>
        </div>
      </>
    )
  } else if (applications.length === 0) {
    listContent = <Notice variant="info">{TEXT.noApplications}</Notice>
  } else if (visible.length === 0) {
    statusLine = TEXT.applicationsCount(0, applications.length, isFiltered)
    listContent = (
      <Notice variant="info" title={TEXT.applicationsNoMatchTitle}>
        {TEXT.applicationsNoMatch}
      </Notice>
    )
  } else {
    statusLine = TEXT.applicationsCount(visible.length, applications.length, isFiltered)
    listContent = (
      <ApplicationsTable
        applications={visible}
        sort={applied.sort}
        linkState={{ from: location.search }}
        onSort={(next) => updateParams({ sort: next })}
      />
    )
  }

  return (
    <div className="repository-page">
      <h1 ref={headingRef} tabIndex={-1}>
        {TEXT.applicationsHeading}
      </h1>
      <p className="repository-page__intro">{TEXT.applicationsIntro}</p>

      {deletedTitle && !createdNotice ? (
        <Notice variant="info">
          <p>{TEXT.applicationsDeleted(deletedTitle)}</p>
        </Notice>
      ) : null}

      {createdNotice ? (
        <Notice variant="info" title={TEXT.applicationCreatedTitle}>
          <p>{createdNotice.message}</p>
          {createdNotice.applicationId ? (
            <p>
              <Link
                to={`/applications/${encodeURIComponent(createdNotice.applicationId)}`}
                state={{ from: location.search }}
              >
                {TEXT.applicationViewLink}
              </Link>
            </p>
          ) : null}
        </Notice>
      ) : null}

      {formOpen ? (
        <section aria-labelledby="application-form-heading" className="applications-form">
          <h2 id="application-form-heading">{TEXT.applicationFormHeading}</h2>
          <p className="applications-form__note">{TEXT.applicationFormDraftNote}</p>
          <form onSubmit={handleSubmit} noValidate>
            <div ref={errorSummaryRef} tabIndex={-1} className="applications-form__summary">
              {formError ? (
                <Notice variant="error" title={TEXT.applicationCreateFailedTitle}>
                  {formError}
                </Notice>
              ) : null}
            </div>

            <div className="applications-form__grid">
              <TextInput
                ref={roleTitleRef}
                label={TEXT.applicationRoleTitleLabel}
                name="role_title"
                value={values.role_title}
                error={fieldErrors.role_title}
                disabled={submitting}
                required
                onChange={handleChange}
              />
              <TextInput
                label={TEXT.applicationEmployerLabel}
                name="employer"
                value={values.employer}
                error={fieldErrors.employer}
                disabled={submitting}
                required
                onChange={handleChange}
              />
              <TextInput
                label={TEXT.applicationRoleTypeLabel}
                name="role_type"
                value={values.role_type}
                error={fieldErrors.role_type}
                disabled={submitting}
                onChange={handleChange}
              />
              <SelectInput
                label={TEXT.applicationSourceLabel}
                name="source"
                options={SOURCE_OPTIONS}
                value={values.source}
                error={fieldErrors.source}
                disabled={submitting}
                onChange={handleChange}
              />
              <TextInput
                className="applications-form__full"
                label={TEXT.applicationSourceUrlLabel}
                name="source_url"
                type="url"
                value={values.source_url}
                error={fieldErrors.source_url}
                disabled={submitting}
                onChange={handleChange}
              />
              <TextInput
                label={TEXT.applicationAppliedOnLabel}
                name="applied_on"
                type="date"
                value={values.applied_on}
                error={fieldErrors.applied_on}
                disabled={submitting}
                onChange={handleChange}
              />
              <TextInput
                label={TEXT.applicationClosesOnLabel}
                name="closes_on"
                type="date"
                value={values.closes_on}
                error={fieldErrors.closes_on}
                disabled={submitting}
                onChange={handleChange}
              />
              <TextInput
                label={TEXT.applicationNextStepDueLabel}
                name="next_step_due"
                type="date"
                value={values.next_step_due}
                error={fieldErrors.next_step_due}
                disabled={submitting}
                onChange={handleChange}
              />
              <TextInput
                label={TEXT.applicationResumeVersionLabel}
                name="resume_version_label"
                value={values.resume_version_label}
                error={fieldErrors.resume_version_label}
                disabled={submitting}
                onChange={handleChange}
              />
              <TextAreaInput
                className="applications-form__full"
                label={TEXT.applicationNextStepLabel}
                name="next_step"
                rows={3}
                hint={TEXT.applicationNextStepHint}
                value={values.next_step}
                error={fieldErrors.next_step}
                disabled={submitting}
                onChange={handleChange}
              />
              <TextAreaInput
                className="applications-form__full"
                label={TEXT.applicationNotesLabel}
                name="notes"
                rows={4}
                hint={TEXT.applicationNotesHint}
                value={values.notes}
                error={fieldErrors.notes}
                disabled={submitting}
                onChange={handleChange}
              />
            </div>

            <div className="repository-page__actions">
              <Button type="submit" loading={submitting} disabled={submitting}>
                {submitting ? TEXT.applicationSaving : TEXT.applicationSubmit}
              </Button>
              <Button variant="secondary" disabled={submitting} onClick={cancelForm}>
                {TEXT.applicationCancel}
              </Button>
            </div>
            <p role="status" aria-live="polite" className="applications-form__progress">
              {submitting ? TEXT.applicationSavingStatus : ''}
            </p>
          </form>
        </section>
      ) : (
        <div className="applications-actions">
          <Button ref={addButtonRef} onClick={openForm}>
            {TEXT.applicationAddOpen}
          </Button>
        </div>
      )}

      <div className="applications-filters">
        <SearchFilterForm applied={applied.q} onApply={(q) => updateParams({ q })} />
        <SelectInput
          className="applications-filters__status"
          label={TEXT.applicationsFilterStatusLabel}
          name="status"
          options={STATUS_FILTER_OPTIONS}
          value={applied.status}
          onChange={(event) => updateParams({ status: event.target.value })}
        />
      </div>

      <ActiveFilterList
        filters={activeFilters}
        onRemove={(key) => updateParams({ [key]: '' })}
        onClear={() => updateParams({ q: '', status: '' })}
      />

      <section aria-labelledby="applications-list-heading" aria-busy={applicationsResource.loading || undefined}>
        <div className="applications-results__bar">
          <h2 id="applications-list-heading" ref={listHeadingRef} tabIndex={-1} className="applications-results__heading">
            {TEXT.applicationsListHeading}
          </h2>
          {applied.sort && !applicationsResource.loading && !applicationsResource.error && visible.length > 0 ? (
            <Button
              variant="secondary"
              onClick={() => {
                updateParams({ sort: '' })
                setFocusRequest({ target: 'listHeading' })
              }}
            >
              {TEXT.applicationsResetSort}
            </Button>
          ) : null}
        </div>
        <p className="repository-results__status" role="status">
          {statusLine}
        </p>
        {listContent}
      </section>
    </div>
  )
}
