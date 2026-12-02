import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  MEETING_ALREADY_LINKED_CODE,
  TOO_MANY_MEETINGS_CODE,
  linkApplicationMeeting,
  unlinkApplicationMeeting,
} from '../api/applications.js'
import { ApiError } from '../api/client.js'
import { listMeetings } from '../api/meetings.js'
import Button from './Button.jsx'
import Notice from './Notice.jsx'
import SelectInput from './SelectInput.jsx'
import { TEXT, VALIDATION } from '../constants.js'
import { sortLinkedMeetings } from '../utils/applications.js'
import { formatDate } from '../utils/dates.js'
import { extractFieldErrors } from '../utils/fieldErrors.js'
import { whenToRetry } from '../utils/retryAfter.js'

/**
 * Linked calls and interviews section for one application: displays linked
 * meetings in exact contract order (never showing transcripts, attendees or
 * summaries) and lets the user link existing meetings or remove links at any status.
 */
export default function ApplicationMeetingsSection({
  applicationId,
  meetings,
  onMeetingsChange,
  backPath,
}) {
  const sortedMeetings = useMemo(() => sortLinkedMeetings(meetings), [meetings])

  const [formOpen, setFormOpen] = useState(false)
  const [selectedMeetingId, setSelectedMeetingId] = useState('')
  const [fieldError, setFieldError] = useState(null)
  const [formSummary, setFormSummary] = useState(null)
  const [sectionNotice, setSectionNotice] = useState(null)

  const [availableMeetings, setAvailableMeetings] = useState([])
  const [loadingList, setLoadingList] = useState(false)
  const [listError, setListError] = useState(null)

  const [submitting, setSubmitting] = useState(false)
  const [removingId, setRemovingId] = useState(null)
  const [focusRequest, setFocusRequest] = useState(null)

  const submittingRef = useRef(false)
  const removingIdRef = useRef(null)
  const listAbortRef = useRef(null)
  const focusNonceRef = useRef(0)

  const sectionNoticeRef = useRef(null)
  const formSummaryRef = useRef(null)
  const formHeadingRef = useRef(null)
  const linkOpenButtonRef = useRef(null)

  useEffect(() => {
    if (!focusRequest) return
    if (focusRequest.target === 'sectionNotice') {
      sectionNoticeRef.current?.focus()
    } else if (focusRequest.target === 'formSummary') {
      formSummaryRef.current?.focus()
    } else if (focusRequest.target === 'formHeading') {
      formHeadingRef.current?.focus()
    } else if (focusRequest.target === 'openButton') {
      linkOpenButtonRef.current?.focus()
    }
  }, [focusRequest])

  useEffect(
    () => () => {
      listAbortRef.current?.abort()
    },
    [],
  )

  function nextFocus(target) {
    focusNonceRef.current += 1
    setFocusRequest({ target, nonce: focusNonceRef.current })
  }

  async function loadAvailableMeetings() {
    listAbortRef.current?.abort()
    const controller = new AbortController()
    listAbortRef.current = controller

    setLoadingList(true)
    setListError(null)

    try {
      const rows = await listMeetings({ signal: controller.signal })
      if (controller.signal.aborted) return
      setAvailableMeetings(Array.isArray(rows) ? rows : [])
    } catch (error) {
      if (error?.name === 'AbortError' || controller.signal.aborted) return
      if (error instanceof ApiError && error.status === 401) return
      setListError(TEXT.applicationMeetingsListFailed)
    } finally {
      if (!controller.signal.aborted) {
        setLoadingList(false)
      }
    }
  }

  function handleOpenForm() {
    setSectionNotice(null)
    setSelectedMeetingId('')
    setFieldError(null)
    setFormSummary(null)
    setFormOpen(true)
    nextFocus('formHeading')
    loadAvailableMeetings()
  }

  function handleCancelForm() {
    if (submitting) return
    listAbortRef.current?.abort()
    setFormOpen(false)
    setFieldError(null)
    setFormSummary(null)
    nextFocus('openButton')
  }

  const linkedMeetingIds = useMemo(
    () => new Set(sortedMeetings.map((meeting) => meeting.meeting_id)),
    [sortedMeetings],
  )
  const selectableMeetings = useMemo(
    () => availableMeetings.filter((meeting) => !linkedMeetingIds.has(meeting.meeting_id)),
    [availableMeetings, linkedMeetingIds],
  )
  const selectedMeeting = useMemo(
    () => selectableMeetings.find((meeting) => meeting.meeting_id === selectedMeetingId) ?? null,
    [selectableMeetings, selectedMeetingId],
  )

  const meetingOptions = useMemo(
    () => [
      { value: '', label: TEXT.applicationMeetingSelectBlank },
      ...selectableMeetings.map((meeting) => ({
        value: meeting.meeting_id,
        label: meeting.meeting_date
          ? `${meeting.title} (${formatDate(meeting.meeting_date)})`
          : meeting.title,
      })),
    ],
    [selectableMeetings],
  )

  function handleLinkError(error) {
    if (error instanceof ApiError && error.status === 401) return

    if (error instanceof ApiError && error.status === 404) {
      setFormSummary({
        title: TEXT.applicationMeetingLinkFailedTitle,
        message: TEXT.applicationMeetingNotFound,
        notFound: true,
      })
    } else if (error instanceof ApiError && error.status === 403) {
      setFormSummary({
        title: TEXT.applicationMeetingLinkFailedTitle,
        message: TEXT.applicationMeetingLinkNotPermitted,
        notFound: false,
      })
    } else if (error instanceof ApiError && error.status === 409) {
      let message = TEXT.applicationMeetingLinkRejected
      if (error.code === MEETING_ALREADY_LINKED_CODE) message = TEXT.applicationMeetingAlreadyLinked
      else if (error.code === TOO_MANY_MEETINGS_CODE) message = TEXT.applicationTooManyMeetings
      setFormSummary({
        title: TEXT.applicationMeetingLinkFailedTitle,
        message,
        notFound: false,
      })
    } else if (error instanceof ApiError && error.status === 429) {
      setFormSummary({
        title: TEXT.applicationMeetingLinkFailedTitle,
        message: TEXT.applicationMeetingLinkRateLimited(whenToRetry(error.retryAfter)),
        notFound: false,
      })
    } else if (error instanceof ApiError && error.status === 400) {
      const extracted = extractFieldErrors(error, ['meeting'])
      const nextFieldError = extracted.fieldErrors.meeting ?? null
      setFieldError(nextFieldError)
      setFormSummary({
        title: TEXT.applicationMeetingLinkFailedTitle,
        message: nextFieldError ? TEXT.checkHighlightedFields : TEXT.applicationMeetingLinkRejected,
        notFound: false,
      })
    } else if (error instanceof ApiError) {
      setFormSummary({
        title: TEXT.applicationMeetingLinkFailedTitle,
        message: error.message || TEXT.applicationMeetingLinkRejected,
        notFound: false,
      })
    } else {
      setFormSummary({
        title: TEXT.applicationMeetingLinkFailedTitle,
        message: TEXT.applicationMeetingLinkRejected,
        notFound: false,
      })
    }
    nextFocus('formSummary')
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (submittingRef.current) return

    setFieldError(null)
    setFormSummary(null)

    if (!selectedMeetingId) {
      setFieldError(VALIDATION.applicationMeetingRequired)
      setFormSummary({
        title: TEXT.applicationMeetingLinkFailedTitle,
        message: TEXT.checkHighlightedFields,
        notFound: false,
      })
      nextFocus('formSummary')
      return
    }

    submittingRef.current = true
    setSubmitting(true)

    try {
      const created = await linkApplicationMeeting(applicationId, selectedMeetingId)
      if (created) {
        onMeetingsChange((prev) => sortLinkedMeetings([...prev, created]))
      }
      setFormOpen(false)
      setSelectedMeetingId('')
      setFieldError(null)
      setFormSummary(null)
      setSectionNotice({
        variant: 'info',
        message: TEXT.applicationMeetingLinked(created?.title ?? selectedMeeting?.title ?? ''),
        notFound: false,
      })
      nextFocus('sectionNotice')
    } catch (error) {
      handleLinkError(error)
    } finally {
      submittingRef.current = false
      setSubmitting(false)
    }
  }

  function handleUnlinkError(error) {
    if (error instanceof ApiError && error.status === 401) return

    if (error instanceof ApiError && error.status === 404) {
      setSectionNotice({
        variant: 'error',
        title: TEXT.applicationMeetingRemoveFailedTitle,
        message: TEXT.applicationMeetingNotFound,
        notFound: true,
      })
    } else if (error instanceof ApiError && error.status === 429) {
      setSectionNotice({
        variant: 'error',
        title: TEXT.applicationMeetingRemoveFailedTitle,
        message: TEXT.applicationMeetingRemoveRateLimited(whenToRetry(error.retryAfter)),
        notFound: false,
      })
    } else if (error instanceof ApiError && error.status === 403) {
      setSectionNotice({
        variant: 'error',
        title: TEXT.applicationMeetingRemoveFailedTitle,
        message: error.message || TEXT.applicationMeetingRemoveRejected,
        notFound: false,
      })
    } else if (error instanceof ApiError) {
      setSectionNotice({
        variant: 'error',
        title: TEXT.applicationMeetingRemoveFailedTitle,
        message: error.message || TEXT.applicationMeetingRemoveRejected,
        notFound: false,
      })
    } else {
      setSectionNotice({
        variant: 'error',
        title: TEXT.applicationMeetingRemoveFailedTitle,
        message: TEXT.applicationMeetingRemoveRejected,
        notFound: false,
      })
    }
    nextFocus('sectionNotice')
  }

  async function handleRemove(meeting) {
    if (removingIdRef.current !== null) return
    removingIdRef.current = meeting.meeting_id
    setRemovingId(meeting.meeting_id)
    setSectionNotice(null)

    try {
      await unlinkApplicationMeeting(applicationId, meeting.meeting_id)
      onMeetingsChange((prev) => prev.filter((item) => item.meeting_id !== meeting.meeting_id))
      setSectionNotice({
        variant: 'info',
        message: TEXT.applicationMeetingRemoved(meeting.title),
        notFound: false,
      })
      nextFocus('sectionNotice')
    } catch (error) {
      handleUnlinkError(error)
    } finally {
      removingIdRef.current = null
      setRemovingId(null)
    }
  }

  return (
    <section aria-labelledby="application-meetings-heading" className="application-detail__section">
      <div className="application-detail__section-bar">
        <h2 id="application-meetings-heading" className="applications-results__heading">
          {TEXT.applicationMeetingsHeading}
        </h2>
        {!formOpen ? (
          <Button
            ref={linkOpenButtonRef}
            type="button"
            variant="secondary"
            disabled={removingId !== null}
            onClick={handleOpenForm}
          >
            {TEXT.applicationMeetingLinkOpen}
          </Button>
        ) : null}
      </div>

      {sectionNotice ? (
        <div ref={sectionNoticeRef} tabIndex={-1} className="applications-form__summary">
          <Notice
            variant={sectionNotice.variant}
            title={sectionNotice.variant === 'error' ? sectionNotice.title : undefined}
          >
            <p>{sectionNotice.message}</p>
            {sectionNotice.notFound ? (
              <p>
                <Link to={backPath}>{TEXT.applicationBackToList}</Link>
              </p>
            ) : null}
          </Notice>
        </div>
      ) : null}

      {formOpen ? (
        <form className="application-link-form" onSubmit={handleSubmit} noValidate>
          <h3 ref={formHeadingRef} tabIndex={-1} className="applications-results__heading">
            {TEXT.applicationMeetingLinkHeading}
          </h3>
          <p className="application-link__note">{TEXT.applicationLinkVisibilityNote}</p>

          {formSummary ? (
            <div ref={formSummaryRef} tabIndex={-1} className="applications-form__summary">
              <Notice variant="error" title={formSummary.title}>
                <p>{formSummary.message}</p>
                {formSummary.notFound ? (
                  <p>
                    <Link to={backPath}>{TEXT.applicationBackToList}</Link>
                  </p>
                ) : null}
              </Notice>
            </div>
          ) : null}

          {loadingList ? (
            <p role="status" className="application-link__note">
              {TEXT.applicationMeetingsLoading}
            </p>
          ) : listError ? (
            <div className="application-link__list-error">
              <Notice variant="error" title={listError}>
                <p>
                  <Button type="button" variant="secondary" onClick={loadAvailableMeetings}>
                    {TEXT.uploadRetry}
                  </Button>
                </p>
              </Notice>
            </div>
          ) : availableMeetings.length === 0 ? (
            <p className="application-links__empty">{TEXT.applicationMeetingsNoneAvailable}</p>
          ) : selectableMeetings.length === 0 ? (
            <p className="application-links__empty">{TEXT.applicationMeetingsAllLinked}</p>
          ) : (
            <SelectInput
              name="meeting"
              label={TEXT.applicationMeetingSelectLabel}
              options={meetingOptions}
              value={selectedMeetingId}
              error={fieldError}
              disabled={submitting}
              onChange={(event) => {
                setSelectedMeetingId(event.target.value)
                if (fieldError) setFieldError(null)
              }}
            />
          )}

          <div className="repository-page__actions">
            {!loadingList && !listError && selectableMeetings.length > 0 ? (
              <Button type="submit" loading={submitting} disabled={submitting}>
                {submitting ? TEXT.applicationMeetingLinking : TEXT.applicationMeetingLinkSubmit}
              </Button>
            ) : null}
            <Button type="button" variant="secondary" disabled={submitting} onClick={handleCancelForm}>
              {TEXT.applicationEditCancel}
            </Button>
          </div>
        </form>
      ) : null}

      {sortedMeetings.length === 0 ? (
        <p className="application-links__empty">{TEXT.applicationNoMeetings}</p>
      ) : (
        <ul className="application-links">
          {sortedMeetings.map((meeting) => {
            const isRemoving = removingId === meeting.meeting_id
            return (
              <li key={meeting.meeting_id} className="application-link">
                <div className="application-link__main">
                  <div className="application-link__title-row">
                    <Link to={`/meetings/${encodeURIComponent(meeting.meeting_id)}`}>{meeting.title}</Link>
                  </div>
                  <p className="application-link__meta">
                    {meeting.meeting_date ? (
                      <time dateTime={meeting.meeting_date}>{formatDate(meeting.meeting_date)}</time>
                    ) : null}
                    {meeting.meeting_date && meeting.linked_at ? ' · ' : null}
                    {meeting.linked_at ? (
                      <>
                        {TEXT.applicationDocumentLinkedOn}{' '}
                        <time dateTime={meeting.linked_at}>{formatDate(meeting.linked_at)}</time>
                      </>
                    ) : null}
                  </p>
                </div>
                <div className="application-link__actions">
                  <Button
                    type="button"
                    variant="secondary"
                    loading={isRemoving}
                    disabled={removingId !== null}
                    aria-label={
                      isRemoving
                        ? TEXT.applicationMeetingRemoving
                        : TEXT.applicationMeetingRemoveLabel(meeting.title)
                    }
                    onClick={() => handleRemove(meeting)}
                  >
                    {isRemoving ? TEXT.applicationMeetingRemoving : TEXT.applicationMeetingRemove}
                  </Button>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
