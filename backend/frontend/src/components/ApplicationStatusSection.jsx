import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  changeApplicationStatus,
  JOB_AD_REQUIRED_CODE,
  TOO_MANY_STATUS_CHANGES_CODE,
} from '../api/applications.js'
import { ApiError } from '../api/client.js'
import Button from './Button.jsx'
import Notice from './Notice.jsx'
import SelectInput from './SelectInput.jsx'
import { APPLICATION_STATUS_VALUES, TEXT } from '../constants.js'
import { sortStatusEvents } from '../utils/applications.js'
import { formatDate } from '../utils/dates.js'
import { extractFieldErrors } from '../utils/fieldErrors.js'
import { whenToRetry } from '../utils/retryAfter.js'

const STATUS_OPTIONS = APPLICATION_STATUS_VALUES.map((value) => ({ value, label: value }))

/**
 * Status update control and ordered status-history list for one application.
 * Submitting the currently stored status sends no request; changing it goes
 * through POST /api/applications/{id}/status.
 */
export default function ApplicationStatusSection({ application, onUpdated, backPath }) {
  const [seenStatus, setSeenStatus] = useState(application.status)
  const [selectedStatus, setSelectedStatus] = useState(application.status)
  if (seenStatus !== application.status) {
    setSeenStatus(application.status)
    setSelectedStatus(application.status)
  }

  const [submitting, setSubmitting] = useState(false)
  const [fieldError, setFieldError] = useState(null)
  const [summaryNotice, setSummaryNotice] = useState(null)
  const [noticeFocusCount, setNoticeFocusCount] = useState(0)

  const inFlightRef = useRef(false)
  const summaryRef = useRef(null)

  useEffect(() => {
    if (noticeFocusCount > 0) summaryRef.current?.focus()
  }, [noticeFocusCount])

  async function handleSubmit(event) {
    event.preventDefault()
    if (inFlightRef.current) return

    setFieldError(null)
    if (selectedStatus === application.status) {
      setSummaryNotice({
        variant: 'info',
        message: TEXT.applicationStatusUnchanged(application.status),
        notFound: false,
      })
      return
    }

    inFlightRef.current = true
    setSubmitting(true)
    setSummaryNotice(null)

    try {
      const updated = await changeApplicationStatus(application.application_id, selectedStatus)
      const nextStatus = updated?.status ?? selectedStatus
      if (updated) onUpdated(updated)
      setSummaryNotice({
        variant: 'info',
        message: TEXT.applicationStatusUpdated(nextStatus),
        notFound: false,
      })
      setNoticeFocusCount((count) => count + 1)
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return

      if (error instanceof ApiError && error.status === 404) {
        setSummaryNotice({
          variant: 'error',
          message: TEXT.applicationNotFound,
          notFound: true,
        })
      } else if (error instanceof ApiError && error.status === 409) {
        if (error.code === TOO_MANY_STATUS_CHANGES_CODE) {
          setSummaryNotice({ variant: 'error', message: TEXT.applicationStatusAtLimit, notFound: false })
        } else if (error.code === JOB_AD_REQUIRED_CODE) {
          setSummaryNotice({ variant: 'error', message: TEXT.applicationStatusJobAdRequired, notFound: false })
        } else {
          setSummaryNotice({ variant: 'error', message: TEXT.applicationStatusUpdateRejected, notFound: false })
        }
      } else if (error instanceof ApiError && error.status === 429) {
        setSummaryNotice({
          variant: 'error',
          message: TEXT.applicationStatusRateLimited(whenToRetry(error.retryAfter)),
          notFound: false,
        })
      } else if (error instanceof ApiError && error.status === 400) {
        const { fieldErrors, formError } = extractFieldErrors(error, ['status'])
        const nextFieldError = fieldErrors.status ?? null
        setFieldError(nextFieldError)
        setSummaryNotice({
          variant: 'error',
          message: nextFieldError
            ? TEXT.checkHighlightedFields
            : (formError || TEXT.applicationStatusUpdateRejected),
          notFound: false,
        })
      } else if (error instanceof ApiError) {
        setSummaryNotice({
          variant: 'error',
          message: error.message || TEXT.applicationStatusUpdateRejected,
          notFound: false,
        })
      } else {
        setSummaryNotice({
          variant: 'error',
          message: TEXT.applicationStatusUpdateRejected,
          notFound: false,
        })
      }
      setNoticeFocusCount((count) => count + 1)
    } finally {
      inFlightRef.current = false
      setSubmitting(false)
    }
  }

  const events = sortStatusEvents(application.status_events)

  return (
    <section aria-labelledby="application-status-heading" className="application-detail__section">
      <h2 id="application-status-heading">{TEXT.applicationStatusHeading}</h2>

      {summaryNotice ? (
        <div
          ref={summaryRef}
          tabIndex={-1}
          className="applications-form__summary"
        >
          <Notice
            variant={summaryNotice.variant}
            title={summaryNotice.variant === 'error' ? TEXT.applicationStatusFailedTitle : undefined}
          >
            <p>{summaryNotice.message}</p>
            {summaryNotice.notFound ? (
              <p>
                <Link to={backPath}>{TEXT.applicationBackToList}</Link>
              </p>
            ) : null}
          </Notice>
        </div>
      ) : null}

      <form className="application-status-form" onSubmit={handleSubmit} noValidate>
        <div className="application-status-form__control">
          <SelectInput
            name="status"
            label={TEXT.applicationStatusLabel}
            hint={TEXT.applicationStatusAppliedHint}
            options={STATUS_OPTIONS}
            value={selectedStatus}
            error={fieldError}
            disabled={submitting}
            onChange={(event) => {
              setSelectedStatus(event.target.value)
              if (fieldError) setFieldError(null)
            }}
          />
        </div>
        <Button type="submit" loading={submitting} disabled={submitting}>
          {submitting ? TEXT.applicationStatusUpdating : TEXT.applicationStatusSubmit}
        </Button>
      </form>

      <div className="application-history__wrap">
        <h3 id="application-history-heading">{TEXT.applicationHistoryHeading}</h3>
        <ol className="application-history" aria-labelledby="application-history-heading">
          {events.map((event) => (
            <li key={event.status_event_id ?? `${event.sequence}-${event.to_status}`} className="application-history__item">
              <span className="application-history__label">
                {event.from_status
                  ? TEXT.applicationHistoryChanged(event.from_status, event.to_status)
                  : TEXT.applicationHistoryCreated(event.to_status)}
              </span>
              {event.changed_at ? (
                <time dateTime={event.changed_at} className="application-history__date">
                  {formatDate(event.changed_at)}
                </time>
              ) : null}
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}
