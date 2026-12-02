import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import {
  deleteApplication,
  fetchApplication,
  STATUS_ROUTE_CODE,
  updateApplication,
} from '../api/applications.js'
import { ApiError } from '../api/client.js'
import ApplicationContactsSection from '../components/ApplicationContactsSection.jsx'
import ApplicationDocumentsSection from '../components/ApplicationDocumentsSection.jsx'
import ApplicationMeetingsSection from '../components/ApplicationMeetingsSection.jsx'
import ApplicationStatusSection from '../components/ApplicationStatusSection.jsx'
import Button from '../components/Button.jsx'
import Dialog from '../components/Dialog.jsx'
import Notice from '../components/Notice.jsx'
import NotPermitted from '../components/NotPermitted.jsx'
import SelectInput from '../components/SelectInput.jsx'
import TextAreaInput from '../components/TextAreaInput.jsx'
import TextInput from '../components/TextInput.jsx'
import { TEXT } from '../constants.js'
import useApiResource from '../hooks/useApiResource.js'
import useDocumentTitle from '../hooks/useDocumentTitle.js'
import {
  APPLICATION_EDITABLE_FIELDS,
  applicationSourceOptions,
  applicationStatusClass,
  diffApplicationFields,
  isSafeHttpUrl,
  validateApplicationCreate,
} from '../utils/applications.js'
import { formatDate } from '../utils/dates.js'
import { extractFieldErrors } from '../utils/fieldErrors.js'
import { whenToRetry } from '../utils/retryAfter.js'
import './Repository.css'
import './Applications.css'
import './ApplicationDetail.css'

function applicationsPathFrom(state) {
  const from = state?.from
  return typeof from === 'string' && from.startsWith('?') ? `/applications${from}` : '/applications'
}

function editableDraftFrom(application) {
  return {
    role_title: application.role_title ?? '',
    employer: application.employer ?? '',
    role_type: application.role_type ?? '',
    source: application.source ?? '',
    source_url: application.source_url ?? '',
    applied_on: application.applied_on ?? '',
    closes_on: application.closes_on ?? '',
    next_step: application.next_step ?? '',
    next_step_due: application.next_step_due ?? '',
    resume_version_label: application.resume_version_label ?? '',
    notes: application.notes ?? '',
  }
}

function formatOptionalDate(isoValue) {
  if (!isoValue) return '—'
  return <time dateTime={isoValue}>{formatDate(isoValue)}</time>
}

function formatSourceLabel(source) {
  if (!source) return '—'
  return TEXT.applicationSourceLabels[source] ?? source
}

function ApplicationDetailsSection({ application, onUpdated, backPath }) {
  const sourceOptions = useMemo(() => applicationSourceOptions(), [])

  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(() => editableDraftFrom(application))
  const [submitting, setSubmitting] = useState(false)
  const [fieldErrors, setFieldErrors] = useState({})
  const [summaryNotice, setSummaryNotice] = useState(null)
  const [focusRequest, setFocusRequest] = useState(null)

  const inFlightRef = useRef(false)
  const focusNonceRef = useRef(0)
  const headingRef = useRef(null)
  const editButtonRef = useRef(null)
  const roleTitleInputRef = useRef(null)
  const errorSummaryRef = useRef(null)

  useEffect(() => {
    if (!focusRequest) return
    if (focusRequest.target === 'roleTitle') {
      roleTitleInputRef.current?.focus()
    } else if (focusRequest.target === 'editButton') {
      editButtonRef.current?.focus()
    } else if (focusRequest.target === 'heading') {
      headingRef.current?.focus()
    } else if (focusRequest.target === 'summary') {
      errorSummaryRef.current?.focus()
    }
  }, [focusRequest])

  function nextFocus(target) {
    focusNonceRef.current += 1
    setFocusRequest({ target, nonce: focusNonceRef.current })
  }

  function handleOpenEdit() {
    setDraft(editableDraftFrom(application))
    setFieldErrors({})
    setSummaryNotice(null)
    setEditing(true)
    nextFocus('roleTitle')
  }

  function handleCancelEdit() {
    if (submitting) return
    setFieldErrors({})
    setSummaryNotice(null)
    setEditing(false)
    nextFocus('editButton')
  }

  function handleFieldChange(event) {
    const { name, value } = event.target
    setDraft((current) => ({ ...current, [name]: value }))
    if (fieldErrors[name]) {
      setFieldErrors((current) => ({ ...current, [name]: undefined }))
    }
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (inFlightRef.current) return

    const clientErrors = validateApplicationCreate(draft)
    setFieldErrors(clientErrors)
    if (Object.keys(clientErrors).length > 0) {
      setSummaryNotice({
        variant: 'error',
        title: TEXT.applicationSaveFailedTitle,
        message: TEXT.checkHighlightedFields,
        notFound: false,
      })
      nextFocus('summary')
      return
    }

    const changes = diffApplicationFields(application, draft)
    if (Object.keys(changes).length === 0) {
      setFieldErrors({})
      setEditing(false)
      setSummaryNotice({
        variant: 'info',
        message: TEXT.applicationUnchanged,
        notFound: false,
      })
      nextFocus('heading')
      return
    }

    inFlightRef.current = true
    setSubmitting(true)
    setSummaryNotice(null)

    try {
      const updated = await updateApplication(application.application_id, changes)
      if (updated) onUpdated(updated)
      setFieldErrors({})
      setEditing(false)
      setSummaryNotice({
        variant: 'info',
        message: TEXT.applicationSaved,
        notFound: false,
      })
      nextFocus('heading')
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return

      if (error instanceof ApiError && error.status === 404) {
        setSummaryNotice({
          variant: 'error',
          title: TEXT.applicationSaveFailedTitle,
          message: TEXT.applicationNotFound,
          notFound: true,
        })
      } else if (error instanceof ApiError && error.status === 429) {
        setSummaryNotice({
          variant: 'error',
          title: TEXT.applicationSaveFailedTitle,
          message: TEXT.applicationRateLimited(whenToRetry(error.retryAfter)),
          notFound: false,
        })
      } else if (error instanceof ApiError && error.status === 400) {
        if (error.code === STATUS_ROUTE_CODE) {
          setSummaryNotice({
            variant: 'error',
            title: TEXT.applicationSaveFailedTitle,
            message: TEXT.applicationUseStatusRoute,
            notFound: false,
          })
        } else {
          const extracted = extractFieldErrors(error, APPLICATION_EDITABLE_FIELDS)
          if (Object.keys(extracted.fieldErrors).length > 0) {
            setFieldErrors(extracted.fieldErrors)
            setSummaryNotice({
              variant: 'error',
              title: TEXT.applicationSaveFailedTitle,
              message: TEXT.checkHighlightedFields,
              notFound: false,
            })
          } else {
            setSummaryNotice({
              variant: 'error',
              title: TEXT.applicationSaveFailedTitle,
              message: TEXT.applicationSaveRejected,
              notFound: false,
            })
          }
        }
      } else if (error instanceof ApiError) {
        setSummaryNotice({
          variant: 'error',
          title: TEXT.applicationSaveFailedTitle,
          message: error.message || TEXT.applicationSaveRejected,
          notFound: false,
        })
      } else {
        setSummaryNotice({
          variant: 'error',
          title: TEXT.applicationSaveFailedTitle,
          message: TEXT.applicationSaveRejected,
          notFound: false,
        })
      }
      nextFocus('summary')
    } finally {
      inFlightRef.current = false
      setSubmitting(false)
    }
  }

  return (
    <section aria-labelledby="application-details-heading" className="application-detail__section">
      <div className="application-detail__section-bar">
        <h2 ref={headingRef} id="application-details-heading" tabIndex={-1} className="applications-results__heading">
          {TEXT.applicationEditHeading}
        </h2>
        {!editing ? (
          <Button ref={editButtonRef} type="button" variant="secondary" onClick={handleOpenEdit}>
            {TEXT.applicationEditOpen}
          </Button>
        ) : null}
      </div>

      {summaryNotice ? (
        <div
          ref={summaryNotice.variant === 'error' ? errorSummaryRef : null}
          tabIndex={summaryNotice.variant === 'error' ? -1 : undefined}
          className={summaryNotice.variant === 'error' ? 'applications-form__summary' : undefined}
        >
          <Notice variant={summaryNotice.variant} title={summaryNotice.title}>
            <p>{summaryNotice.message}</p>
            {summaryNotice.notFound ? (
              <p>
                <Link to={backPath}>{TEXT.applicationBackToList}</Link>
              </p>
            ) : null}
          </Notice>
        </div>
      ) : null}

      {editing ? (
        <form onSubmit={handleSubmit} noValidate>
          <p className="applications-form__note">{TEXT.applicationEditNote}</p>
          <div className="applications-form__grid">
            <TextInput
              ref={roleTitleInputRef}
              label={TEXT.applicationRoleTitleLabel}
              name="role_title"
              value={draft.role_title}
              error={fieldErrors.role_title}
              disabled={submitting}
              required
              onChange={handleFieldChange}
            />
            <TextInput
              label={TEXT.applicationEmployerLabel}
              name="employer"
              value={draft.employer}
              error={fieldErrors.employer}
              disabled={submitting}
              required
              onChange={handleFieldChange}
            />
            <TextInput
              label={TEXT.applicationRoleTypeLabel}
              name="role_type"
              value={draft.role_type}
              error={fieldErrors.role_type}
              disabled={submitting}
              onChange={handleFieldChange}
            />
            <SelectInput
              label={TEXT.applicationSourceLabel}
              name="source"
              options={sourceOptions}
              value={draft.source}
              error={fieldErrors.source}
              disabled={submitting}
              onChange={handleFieldChange}
            />
            <TextInput
              className="applications-form__full"
              label={TEXT.applicationSourceUrlLabel}
              name="source_url"
              type="url"
              value={draft.source_url}
              error={fieldErrors.source_url}
              disabled={submitting}
              onChange={handleFieldChange}
            />
            <TextInput
              label={TEXT.applicationAppliedOnLabel}
              name="applied_on"
              type="date"
              value={draft.applied_on}
              error={fieldErrors.applied_on}
              disabled={submitting}
              onChange={handleFieldChange}
            />
            <TextInput
              label={TEXT.applicationClosesOnLabel}
              name="closes_on"
              type="date"
              value={draft.closes_on}
              error={fieldErrors.closes_on}
              disabled={submitting}
              onChange={handleFieldChange}
            />
            <TextInput
              label={TEXT.applicationNextStepDueLabel}
              name="next_step_due"
              type="date"
              value={draft.next_step_due}
              error={fieldErrors.next_step_due}
              disabled={submitting}
              onChange={handleFieldChange}
            />
            <TextInput
              label={TEXT.applicationResumeVersionLabel}
              name="resume_version_label"
              value={draft.resume_version_label}
              error={fieldErrors.resume_version_label}
              disabled={submitting}
              onChange={handleFieldChange}
            />
            <TextAreaInput
              className="applications-form__full"
              label={TEXT.applicationNextStepLabel}
              name="next_step"
              rows={3}
              hint={TEXT.applicationNextStepHint}
              value={draft.next_step}
              error={fieldErrors.next_step}
              disabled={submitting}
              onChange={handleFieldChange}
            />
            <TextAreaInput
              className="applications-form__full"
              label={TEXT.applicationNotesLabel}
              name="notes"
              rows={4}
              hint={TEXT.applicationNotesHint}
              value={draft.notes}
              error={fieldErrors.notes}
              disabled={submitting}
              onChange={handleFieldChange}
            />
          </div>

          <div className="repository-page__actions">
            <Button type="submit" loading={submitting} disabled={submitting}>
              {submitting ? TEXT.applicationSaving : TEXT.applicationSave}
            </Button>
            <Button type="button" variant="secondary" disabled={submitting} onClick={handleCancelEdit}>
              {TEXT.applicationEditCancel}
            </Button>
          </div>
          <p role="status" aria-live="polite" className="applications-form__progress">
            {submitting ? TEXT.applicationSavingStatus : ''}
          </p>
        </form>
      ) : (
        <dl className="application-details__list">
          <div className="application-details__item">
            <dt>{TEXT.applicationFieldEmployer}</dt>
            <dd>{application.employer || '—'}</dd>
          </div>
          <div className="application-details__item">
            <dt>{TEXT.applicationFieldRoleType}</dt>
            <dd>{application.role_type || '—'}</dd>
          </div>
          <div className="application-details__item">
            <dt>{TEXT.applicationFieldSource}</dt>
            <dd>{formatSourceLabel(application.source)}</dd>
          </div>
          <div className="application-details__item">
            <dt>{TEXT.applicationFieldSourceUrl}</dt>
            <dd>
              {!application.source_url ? (
                '—'
              ) : isSafeHttpUrl(application.source_url) ? (
                <a href={application.source_url} target="_blank" rel="noopener noreferrer">
                  {application.source_url}
                </a>
              ) : (
                application.source_url
              )}
            </dd>
          </div>
          <div className="application-details__item">
            <dt>{TEXT.applicationFieldAppliedOn}</dt>
            <dd>{formatOptionalDate(application.applied_on)}</dd>
          </div>
          <div className="application-details__item">
            <dt>{TEXT.applicationFieldClosesOn}</dt>
            <dd>{formatOptionalDate(application.closes_on)}</dd>
          </div>
          <div className="application-details__item">
            <dt>{TEXT.applicationFieldNextStepDue}</dt>
            <dd>{formatOptionalDate(application.next_step_due)}</dd>
          </div>
          <div className="application-details__item">
            <dt>{TEXT.applicationFieldResumeVersion}</dt>
            <dd>{application.resume_version_label || '—'}</dd>
          </div>
          <div className="application-details__item application-details__item--full">
            <dt>{TEXT.applicationFieldNextStep}</dt>
            <dd>{application.next_step || '—'}</dd>
          </div>
          <div className="application-details__item application-details__item--full">
            <dt>{TEXT.applicationFieldNotes}</dt>
            <dd>
              {application.notes ? (
                <span className="application-details__notes">{application.notes}</span>
              ) : (
                '—'
              )}
            </dd>
          </div>
        </dl>
      )}
    </section>
  )
}

/**
 * Full application detail page (/applications/:applicationId): read/edit view,
 * status change and history, linked documents, linked calls and interviews,
 * contacts and phone numbers, and delete action. Never branches on user roles.
 */
export default function ApplicationDetail() {
  const { applicationId } = useParams()
  const location = useLocation()
  const navigate = useNavigate()
  const listPath = applicationsPathFrom(location.state)

  const loadApplication = useCallback(
    ({ signal }) => fetchApplication(applicationId, { signal }),
    [applicationId],
  )
  const { data: application, loading, error, reload, setData } = useApiResource(loadApplication)

  useDocumentTitle(application?.role_title ?? TEXT.applicationDetailHeading)

  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState(null)

  const deleteInFlightRef = useRef(false)
  const headingRef = useRef(null)
  const deleteErrorRef = useRef(null)

  useEffect(() => {
    if (deleteError) {
      deleteErrorRef.current?.focus()
    }
  }, [deleteError])

  const handleDocumentsChange = useCallback(
    (updater) => {
      setData((current) => {
        if (!current) return current
        const existing = current.documents ?? []
        const nextDocuments = typeof updater === 'function' ? updater(existing) : updater
        return { ...current, documents: nextDocuments }
      })
    },
    [setData],
  )

  async function handleConfirmDelete() {
    if (!application || deleteInFlightRef.current) return
    deleteInFlightRef.current = true
    setDeleting(true)
    setDeleteError(null)

    try {
      await deleteApplication(application.application_id)
      navigate(listPath, { replace: true, state: { deleted: application.role_title } })
    } catch (err) {
      setConfirmDelete(false)
      if (err instanceof ApiError && err.status === 401) return

      if (err instanceof ApiError && err.status === 404) {
        setDeleteError({ message: TEXT.applicationNotFound, notFound: true })
      } else if (err instanceof ApiError && err.status === 429) {
        setDeleteError({ message: TEXT.applicationDeleteRateLimited(whenToRetry(err.retryAfter)), notFound: false })
      } else if (err instanceof ApiError) {
        setDeleteError({ message: err.message || TEXT.applicationDeleteFailed, notFound: false })
      } else {
        setDeleteError({ message: TEXT.applicationDeleteFailed, notFound: false })
      }
    } finally {
      deleteInFlightRef.current = false
      setDeleting(false)
    }
  }

  if (loading) {
    return (
      <div className="repository-page">
        <h1>{TEXT.applicationDetailHeading}</h1>
        <p role="status">{TEXT.loadingApplication}</p>
      </div>
    )
  }

  if (error?.status === 403) {
    return (
      <div className="repository-page">
        <NotPermitted />
      </div>
    )
  }

  if (error?.status === 404 || (!error && !application)) {
    return (
      <div className="repository-page">
        <h1>{TEXT.applicationDetailHeading}</h1>
        <Notice variant="error" title={TEXT.applicationNotFoundTitle}>
          <p>{TEXT.applicationNotFound}</p>
        </Notice>
        <p>
          <Link to={listPath}>{TEXT.applicationBackToList}</Link>
        </p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="repository-page">
        <h1>{TEXT.applicationDetailHeading}</h1>
        <Notice variant="error" title={TEXT.applicationLoadFailed}>
          <p>{error.message}</p>
        </Notice>
        <div className="application-detail__error-actions">
          <Button type="button" variant="secondary" onClick={reload}>
            {TEXT.uploadRetry}
          </Button>
          <Link to={listPath}>{TEXT.applicationBackToList}</Link>
        </div>
      </div>
    )
  }

  return (
    <div className="repository-page">
      <div className="application-detail__header">
        <div>
          <h1 ref={headingRef} tabIndex={-1} className="applications-results__heading">
            {application.role_title}
          </h1>
          <p className="application-detail__header-meta">
            <span>{application.employer}</span>
            <span className={applicationStatusClass(application.status)}>{application.status}</span>
          </p>
          {(application.created_at || application.updated_at) ? (
            <p className="application-detail__timestamps">
              {application.created_at ? (
                <span>
                  {TEXT.applicationFieldCreated}:{' '}
                  <time dateTime={application.created_at}>{formatDate(application.created_at)}</time>
                </span>
              ) : null}
              {application.updated_at ? (
                <span>
                  {TEXT.applicationFieldUpdated}:{' '}
                  <time dateTime={application.updated_at}>{formatDate(application.updated_at)}</time>
                </span>
              ) : null}
            </p>
          ) : null}
        </div>
        <div className="application-detail__header-actions">
          <Link to={listPath}>{TEXT.applicationBackToList}</Link>
          <Button
            type="button"
            variant="secondary"
            disabled={deleting}
            onClick={() => {
              setDeleteError(null)
              setConfirmDelete(true)
            }}
          >
            {TEXT.applicationDelete}
          </Button>
        </div>
      </div>

      {deleteError ? (
        <div ref={deleteErrorRef} tabIndex={-1} className="applications-form__summary">
          <Notice variant="error" title={TEXT.applicationDeleteFailed}>
            <p>{deleteError.message}</p>
            {deleteError.notFound ? (
              <p>
                <Link to={listPath}>{TEXT.applicationBackToList}</Link>
              </p>
            ) : null}
          </Notice>
        </div>
      ) : null}

      <ApplicationDetailsSection
        key={application.application_id}
        application={application}
        onUpdated={setData}
        backPath={listPath}
      />

      <ApplicationStatusSection
        key={`status-${application.application_id}`}
        application={application}
        onUpdated={setData}
        onDocumentsChange={handleDocumentsChange}
        backPath={listPath}
      />

      <ApplicationDocumentsSection
        key={`documents-${application.application_id}`}
        applicationId={application.application_id}
        applicationRoleTitle={application.role_title}
        applicationStatus={application.status}
        documents={application.documents ?? []}
        onDocumentsChange={handleDocumentsChange}
        backPath={listPath}
      />

      <ApplicationMeetingsSection
        key={`meetings-${application.application_id}`}
        applicationId={application.application_id}
        meetings={application.meetings ?? []}
        onMeetingsChange={(updater) =>
          setData((current) => {
            if (!current) return current
            const existing = current.meetings ?? []
            const nextMeetings = typeof updater === 'function' ? updater(existing) : updater
            return { ...current, meetings: nextMeetings }
          })
        }
        backPath={listPath}
      />

      <ApplicationContactsSection
        key={`contacts-${application.application_id}`}
        applicationId={application.application_id}
        contacts={application.contacts ?? []}
        onContactsChange={(updater) =>
          setData((current) => {
            if (!current) return current
            const existing = current.contacts ?? []
            const nextContacts = typeof updater === 'function' ? updater(existing) : updater
            return { ...current, contacts: nextContacts }
          })
        }
        backPath={listPath}
      />

      {confirmDelete ? (
        <Dialog
          title={TEXT.applicationDeleteConfirm(application.role_title)}
          confirmLabel={TEXT.applicationDelete}
          busyLabel={TEXT.applicationDeleting}
          cancelLabel={TEXT.applicationDeleteCancel}
          busy={deleting}
          returnFocusRef={headingRef}
          onConfirm={handleConfirmDelete}
          onCancel={() => {
            if (!deleting) setConfirmDelete(false)
          }}
        >
          <p>{TEXT.applicationDeleteBody}</p>
        </Dialog>
      ) : null}
    </div>
  )
}
