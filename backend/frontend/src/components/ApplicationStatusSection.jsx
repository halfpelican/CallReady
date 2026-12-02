import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  JOB_AD_REQUIRED_CODE,
  TOO_MANY_STATUS_CHANGES_CODE,
  changeApplicationStatus,
  linkApplicationDocument,
} from '../api/applications.js'
import { ApiError } from '../api/client.js'
import { listDocuments, uploadDocument } from '../api/documents.js'
import useAuth from '../auth/useAuth.js'
import ApplicationDocumentSourceFields from './ApplicationDocumentSourceFields.jsx'
import Button from './Button.jsx'
import Notice from './Notice.jsx'
import SelectInput from './SelectInput.jsx'
import {
  APPLICATION_APPLIED,
  APPLICATION_DOCUMENT_JOB_AD,
  APPLICATION_STATUS_VALUES,
  TEXT,
} from '../constants.js'
import {
  DOCUMENT_SOURCE,
  buildApplicationUploadPayload,
  documentHasExtractedText,
  documentLinkFailure,
  documentUploadFailure,
  sortLinkedDocuments,
  sortStatusEvents,
  validateDocumentSourceInputs,
} from '../utils/applications.js'
import { formatDate } from '../utils/dates.js'
import { extractFieldErrors } from '../utils/fieldErrors.js'
import { whenToRetry } from '../utils/retryAfter.js'
import { titleFromFilename } from '../utils/uploads.js'

const STATUS_OPTIONS = APPLICATION_STATUS_VALUES.map((value) => ({ value, label: value }))

const STEP_LABELS = {
  uploading: TEXT.applicationMarkAppliedUploading,
  linking: TEXT.applicationMarkAppliedLinking,
  updating: TEXT.applicationMarkAppliedUpdating,
}

function mapStatusChangeFailure(error) {
  if (error instanceof ApiError && error.status === 401) return null

  if (error instanceof ApiError && error.status === 404) {
    return {
      message: TEXT.applicationNotFound,
      notFound: true,
      statusFieldError: null,
      addNothingChanged: false,
    }
  }
  if (error instanceof ApiError && error.status === 409) {
    if (error.code === TOO_MANY_STATUS_CHANGES_CODE) {
      return {
        message: TEXT.applicationStatusAtLimit,
        notFound: false,
        statusFieldError: null,
        addNothingChanged: false,
      }
    }
    if (error.code === JOB_AD_REQUIRED_CODE) {
      return {
        message: TEXT.applicationStatusJobAdRequired,
        notFound: false,
        statusFieldError: null,
        addNothingChanged: true,
      }
    }
    return {
      message: TEXT.applicationStatusUpdateRejected,
      notFound: false,
      statusFieldError: null,
      addNothingChanged: false,
    }
  }
  if (error instanceof ApiError && error.status === 429) {
    return {
      message: TEXT.applicationStatusRateLimited(whenToRetry(error.retryAfter)),
      notFound: false,
      statusFieldError: null,
      addNothingChanged: false,
    }
  }
  if (error instanceof ApiError && error.status === 400) {
    const { fieldErrors, formError } = extractFieldErrors(error, ['status'])
    const statusFieldError = fieldErrors.status ?? null
    return {
      message: statusFieldError ? TEXT.checkHighlightedFields : (formError || TEXT.applicationStatusUpdateRejected),
      notFound: false,
      statusFieldError,
      addNothingChanged: false,
    }
  }
  if (error instanceof ApiError) {
    return {
      message: error.message || TEXT.applicationStatusUpdateRejected,
      notFound: false,
      statusFieldError: null,
      addNothingChanged: false,
    }
  }
  return {
    message: TEXT.applicationStatusUpdateRejected,
    notFound: false,
    statusFieldError: null,
    addNothingChanged: false,
  }
}

/**
 * Status update control, guided "Mark as applied" workflow (upload/paste/pick
 * job ad -> link as job_ad -> mark Applied), and ordered status-history list.
 */
export default function ApplicationStatusSection({ application, onUpdated, onDocumentsChange, backPath }) {
  const { user } = useAuth()

  const [seenStatus, setSeenStatus] = useState(application.status)
  const [selectedStatus, setSelectedStatus] = useState(application.status)
  if (seenStatus !== application.status) {
    setSeenStatus(application.status)
    setSelectedStatus(application.status)
  }

  const [submitting, setSubmitting] = useState(false)
  const [fieldError, setFieldError] = useState(null)
  const [summaryNotice, setSummaryNotice] = useState(null)

  const [markAppliedOpen, setMarkAppliedOpen] = useState(false)
  const [adSource, setAdSource] = useState(DOCUMENT_SOURCE.paste)
  const [selectedDocId, setSelectedDocId] = useState('')
  const [file, setFile] = useState(null)
  const [uploadTitle, setUploadTitle] = useState('')
  const [pasteTitle, setPasteTitle] = useState('')
  const [pasteText, setPasteText] = useState('')
  const [sourceFieldErrors, setSourceFieldErrors] = useState({})
  const [uploadedJobAd, setUploadedJobAd] = useState(null)
  const [flowLinkedAd, setFlowLinkedAd] = useState(null)

  const [availableDocs, setAvailableDocs] = useState([])
  const [loadingDocs, setLoadingDocs] = useState(false)
  const [docsListError, setDocsListError] = useState(null)

  const [markAppliedBusy, setMarkAppliedBusy] = useState(false)
  const [activeStep, setActiveStep] = useState(null)
  const [markAppliedSummary, setMarkAppliedSummary] = useState(null)
  const [focusRequest, setFocusRequest] = useState(null)

  const inFlightRef = useRef(false)
  const markAppliedAbortRef = useRef(null)
  const focusNonceRef = useRef(0)

  const summaryRef = useRef(null)
  const markAppliedOpenRef = useRef(null)
  const markAppliedHeadingRef = useRef(null)
  const markAppliedSummaryRef = useRef(null)

  useEffect(() => {
    if (!focusRequest) return
    if (focusRequest.target === 'summary') {
      summaryRef.current?.focus()
    } else if (focusRequest.target === 'markAppliedHeading') {
      markAppliedHeadingRef.current?.focus()
    } else if (focusRequest.target === 'markAppliedSummary') {
      markAppliedSummaryRef.current?.focus()
    } else if (focusRequest.target === 'markAppliedOpen') {
      markAppliedOpenRef.current?.focus()
    }
  }, [focusRequest])

  useEffect(
    () => () => {
      markAppliedAbortRef.current?.abort()
    },
    [],
  )

  function nextFocus(target) {
    focusNonceRef.current += 1
    setFocusRequest({ target, nonce: focusNonceRef.current })
  }

  const documentsList = useMemo(() => application.documents ?? [], [application.documents])
  const linkedJobAd = useMemo(
    () => documentsList.find((doc) => doc.kind === APPLICATION_DOCUMENT_JOB_AD) ?? null,
    [documentsList],
  )
  const linkedJobAdUsable = Boolean(linkedJobAd && documentHasExtractedText(linkedJobAd.status))

  const linkedDocIds = useMemo(
    () => new Set(documentsList.map((doc) => doc.document_id)),
    [documentsList],
  )
  const unlinkedDocs = useMemo(
    () => availableDocs.filter((doc) => !linkedDocIds.has(doc.doc_id)),
    [availableDocs, linkedDocIds],
  )
  const usableExistingDocs = useMemo(
    () => unlinkedDocs.filter((doc) => documentHasExtractedText(doc.status)),
    [unlinkedDocs],
  )
  const selectedExistingDoc = useMemo(
    () => usableExistingDocs.find((doc) => doc.doc_id === selectedDocId) ?? null,
    [usableExistingDocs, selectedDocId],
  )

  async function loadExistingDocs() {
    markAppliedAbortRef.current?.abort()
    const controller = new AbortController()
    markAppliedAbortRef.current = controller

    setLoadingDocs(true)
    setDocsListError(null)

    try {
      const docs = await listDocuments({ signal: controller.signal })
      if (controller.signal.aborted) return
      setAvailableDocs(Array.isArray(docs) ? docs : [])
    } catch (error) {
      if (error?.name === 'AbortError' || controller.signal.aborted) return
      if (error instanceof ApiError && error.status === 401) return
      setDocsListError(TEXT.applicationDocumentsListFailed)
    } finally {
      if (!controller.signal.aborted) {
        setLoadingDocs(false)
      }
    }
  }

  function handleOpenMarkApplied() {
    markAppliedAbortRef.current?.abort()
    setLoadingDocs(false)
    setAvailableDocs([])
    setDocsListError(null)
    setSummaryNotice(null)
    setAdSource(DOCUMENT_SOURCE.paste)
    setSelectedDocId('')
    setFile(null)
    setUploadTitle('')
    setPasteTitle(TEXT.applicationJobAdDefaultTitle(application.role_title))
    setPasteText('')
    setSourceFieldErrors({})
    setUploadedJobAd(null)
    setFlowLinkedAd(null)
    setMarkAppliedSummary(null)
    setMarkAppliedOpen(true)
    nextFocus('markAppliedHeading')
  }

  function handleCancelMarkApplied() {
    if (markAppliedBusy) return
    markAppliedAbortRef.current?.abort()
    setLoadingDocs(false)
    setMarkAppliedOpen(false)
    setSourceFieldErrors({})
    setMarkAppliedSummary(null)
    setUploadedJobAd(null)
    setFlowLinkedAd(null)
    nextFocus('markAppliedOpen')
  }

  function discardUploadedJobAd() {
    if (uploadedJobAd) {
      setUploadedJobAd(null)
      setMarkAppliedSummary(null)
    }
  }

  function handleAdSourceChange(nextSource) {
    setAdSource(nextSource)
    setSourceFieldErrors({})
    setMarkAppliedSummary(null)
    setUploadedJobAd(null)
    if (nextSource === DOCUMENT_SOURCE.existing) {
      loadExistingDocs()
    }
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (inFlightRef.current) return

    setFieldError(null)
    if (selectedStatus === application.status) {
      setSummaryNotice({
        variant: 'info',
        message: TEXT.applicationStatusUnchanged(application.status),
        tailMessage: null,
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
      setMarkAppliedOpen(false)
      setSummaryNotice({
        variant: 'info',
        message: TEXT.applicationStatusUpdated(nextStatus),
        tailMessage: null,
        notFound: false,
      })
      nextFocus('summary')
    } catch (error) {
      const failure = mapStatusChangeFailure(error)
      if (!failure) return
      setFieldError(failure.statusFieldError)
      setSummaryNotice({
        variant: 'error',
        message: failure.message,
        tailMessage: failure.addNothingChanged ? TEXT.applicationUnchanged : null,
        notFound: failure.notFound,
      })
      nextFocus('summary')
    } finally {
      inFlightRef.current = false
      setSubmitting(false)
    }
  }

  async function executeStatusAppliedStep(linkedSummary) {
    setActiveStep('updating')
    try {
      const updated = await changeApplicationStatus(application.application_id, APPLICATION_APPLIED)
      if (updated) onUpdated(updated)
      setMarkAppliedOpen(false)
      setUploadedJobAd(null)
      setFlowLinkedAd(null)
      setMarkAppliedSummary(null)
      setSummaryNotice({
        variant: 'info',
        message: TEXT.applicationStatusUpdated(updated?.status ?? APPLICATION_APPLIED),
        tailMessage: null,
        notFound: false,
      })
      nextFocus('summary')
    } catch (error) {
      if (
        error instanceof ApiError &&
        error.status === 409 &&
        error.code === JOB_AD_REQUIRED_CODE
      ) {
        setMarkAppliedSummary({
          prefixMessage: linkedSummary
            ? (linkedSummary.uploadedInThisFlow
                ? TEXT.applicationStepUploadedAndLinked(linkedSummary.title)
                : TEXT.applicationStepLinked(linkedSummary.title))
            : null,
          message: TEXT.applicationMarkAppliedJobAdUnreadable,
          detailMessage: null,
          tailMessage: null,
          storedDoc: null,
          notFound: false,
          retryBlocked: true,
        })
        nextFocus('markAppliedSummary')
        return
      }

      const statusFailure = mapStatusChangeFailure(error)
      if (!statusFailure) return
      const prefixMessage = linkedSummary
        ? (linkedSummary.uploadedInThisFlow
            ? TEXT.applicationStepUploadedAndLinked(linkedSummary.title)
            : TEXT.applicationStepLinked(linkedSummary.title))
        : null
      setMarkAppliedSummary({
        prefixMessage,
        message: statusFailure.message,
        detailMessage: null,
        tailMessage: linkedSummary
          ? TEXT.applicationStatusLeftUnchanged
          : (statusFailure.addNothingChanged ? TEXT.applicationUnchanged : null),
        storedDoc: null,
        notFound: statusFailure.notFound,
        retryBlocked: false,
      })
      nextFocus('markAppliedSummary')
    }
  }

  async function handleMarkAppliedSubmit(event) {
    event.preventDefault()
    if (inFlightRef.current || markAppliedSummary?.retryBlocked) return

    setSourceFieldErrors({})
    setMarkAppliedSummary(null)

    // Step 3 only when a usable job ad is already linked (either beforehand or in an earlier step).
    if (linkedJobAdUsable) {
      inFlightRef.current = true
      setMarkAppliedBusy(true)
      try {
        await executeStatusAppliedStep(flowLinkedAd)
      } finally {
        inFlightRef.current = false
        setMarkAppliedBusy(false)
        setActiveStep(null)
      }
      return
    }

    if (linkedJobAd && !linkedJobAdUsable) return

    if (!uploadedJobAd) {
      const validationErrors = validateDocumentSourceInputs({
        source: adSource,
        selectedDocId,
        selectableDocs: unlinkedDocs,
        requireExtractedText: true,
        file,
        uploadTitle,
        pasteTitle,
        pasteText,
      })
      if (Object.keys(validationErrors).length > 0) {
        setSourceFieldErrors(validationErrors)
        setMarkAppliedSummary({
          prefixMessage: null,
          message: TEXT.checkHighlightedFields,
          detailMessage: null,
          tailMessage: null,
          storedDoc: null,
          notFound: false,
          retryBlocked: false,
        })
        nextFocus('markAppliedSummary')
        return
      }
    }

    const trimmedTitle =
      adSource === DOCUMENT_SOURCE.paste ? pasteTitle.trim() : uploadTitle.trim()

    let builtUpload = null
    if (adSource !== DOCUMENT_SOURCE.existing && !uploadedJobAd) {
      builtUpload = buildApplicationUploadPayload({
        source: adSource,
        file,
        uploadTitle,
        pasteTitle,
        pasteText,
        ownerRole: user?.role,
      })
      if (!builtUpload.payload) {
        setSourceFieldErrors(builtUpload.fieldErrors)
        setMarkAppliedSummary({
          prefixMessage: null,
          message: builtUpload.errorMessage,
          detailMessage: null,
          tailMessage: null,
          storedDoc: null,
          notFound: false,
          retryBlocked: false,
        })
        nextFocus('markAppliedSummary')
        return
      }
    }

    inFlightRef.current = true
    setMarkAppliedBusy(true)

    try {
      let targetDocId = adSource === DOCUMENT_SOURCE.existing ? selectedDocId : uploadedJobAd?.doc_id
      let targetTitle = adSource === DOCUMENT_SOURCE.existing ? selectedExistingDoc?.title : uploadedJobAd?.title
      let uploadedInThisFlow = Boolean(uploadedJobAd)

      // Step 1: upload or paste TXT when not yet uploaded.
      if (adSource !== DOCUMENT_SOURCE.existing && !targetDocId) {
        setActiveStep('uploading')
        try {
          const uploaded = await uploadDocument(builtUpload.payload)
          targetDocId = uploaded?.doc_id
          targetTitle = uploaded?.title || trimmedTitle
          uploadedInThisFlow = true
          if (!targetDocId) {
            setMarkAppliedSummary({
              prefixMessage: null,
              message: TEXT.uploadRejected,
              detailMessage: null,
              tailMessage: TEXT.applicationStatusLeftUnchanged,
              storedDoc: null,
              notFound: false,
              retryBlocked: false,
            })
            nextFocus('markAppliedSummary')
            return
          }
          setUploadedJobAd({ doc_id: targetDocId, title: targetTitle })
        } catch (error) {
          const outcome = documentUploadFailure(error, trimmedTitle)
          if (!outcome) return
          if (outcome.titleError) {
            const titleField = adSource === DOCUMENT_SOURCE.paste ? 'pasteTitle' : 'uploadTitle'
            setSourceFieldErrors({ [titleField]: outcome.titleError })
          }
          if (outcome.canContinueLinking && outcome.storedDoc) {
            setUploadedJobAd(outcome.storedDoc)
          } else {
            setUploadedJobAd(null)
          }
          setMarkAppliedSummary({
            prefixMessage: null,
            message: outcome.titleError ? TEXT.checkHighlightedFields : outcome.message,
            detailMessage: outcome.duplicateHint
              ? TEXT.applicationUploadDuplicateUseExisting
              : outcome.detailMessage,
            tailMessage: TEXT.applicationStatusLeftUnchanged,
            storedDoc: outcome.storedDoc,
            notFound: false,
            retryBlocked: false,
          })
          nextFocus('markAppliedSummary')
          return
        }
      }

      // Step 2: link the uploaded or existing document as job_ad.
      setActiveStep('linking')
      let linkedTitle = targetTitle
      try {
        const createdLink = await linkApplicationDocument(
          application.application_id,
          targetDocId,
          APPLICATION_DOCUMENT_JOB_AD,
        )
        linkedTitle = createdLink?.title ?? targetTitle ?? ''
        if (createdLink) {
          onDocumentsChange((prev) => sortLinkedDocuments([...prev, createdLink]))
        }
      } catch (error) {
        const linkFailure = documentLinkFailure(error)
        if (!linkFailure) return
        setSourceFieldErrors(linkFailure.fieldErrors)
        setMarkAppliedSummary({
          prefixMessage: uploadedInThisFlow ? TEXT.applicationStepUploaded(targetTitle) : null,
          message: linkFailure.message,
          detailMessage: uploadedInThisFlow ? TEXT.applicationNotLinked : null,
          tailMessage: uploadedInThisFlow
            ? TEXT.applicationStatusLeftUnchanged
            : (linkFailure.addNothingChanged ? TEXT.applicationUnchanged : TEXT.applicationStatusLeftUnchanged),
          storedDoc: uploadedInThisFlow ? { doc_id: targetDocId, title: targetTitle } : null,
          notFound: linkFailure.notFound,
          retryBlocked: false,
        })
        nextFocus('markAppliedSummary')
        return
      }

      const linkedSummary = { title: linkedTitle, uploadedInThisFlow }
      setFlowLinkedAd(linkedSummary)

      // Step 3: mark status Applied.
      await executeStatusAppliedStep(linkedSummary)
    } finally {
      inFlightRef.current = false
      setMarkAppliedBusy(false)
      setActiveStep(null)
    }
  }

  const events = sortStatusEvents(application.status_events)
  const canOpenMarkApplied = application.status !== APPLICATION_APPLIED
  const canSubmitMarkApplied =
    !markAppliedSummary?.retryBlocked &&
    (linkedJobAdUsable ||
      (!linkedJobAd &&
        (adSource !== DOCUMENT_SOURCE.existing ||
          (!loadingDocs && !docsListError && usableExistingDocs.length > 0))))
  const isRetryingMarkApplied = Boolean(uploadedJobAd || flowLinkedAd)

  return (
    <section aria-labelledby="application-status-heading" className="application-detail__section">
      <div className="application-detail__section-bar">
        <h2 id="application-status-heading">{TEXT.applicationStatusHeading}</h2>
        {canOpenMarkApplied && !markAppliedOpen ? (
          <Button
            ref={markAppliedOpenRef}
            type="button"
            disabled={submitting || markAppliedBusy}
            onClick={handleOpenMarkApplied}
          >
            {TEXT.applicationMarkAppliedOpen}
          </Button>
        ) : null}
      </div>

      {summaryNotice ? (
        <div ref={summaryRef} tabIndex={-1} className="applications-form__summary">
          <Notice
            variant={summaryNotice.variant}
            title={summaryNotice.variant === 'error' ? TEXT.applicationStatusFailedTitle : undefined}
          >
            <p>{summaryNotice.message}</p>
            {summaryNotice.tailMessage ? <p>{summaryNotice.tailMessage}</p> : null}
            {summaryNotice.notFound ? (
              <p>
                <Link to={backPath}>{TEXT.applicationBackToList}</Link>
              </p>
            ) : null}
          </Notice>
        </div>
      ) : null}

      {markAppliedOpen ? (
        <form className="application-mark-applied" onSubmit={handleMarkAppliedSubmit} noValidate>
          <h3 ref={markAppliedHeadingRef} tabIndex={-1} className="applications-results__heading">
            {TEXT.applicationMarkAppliedHeading}
          </h3>

          {markAppliedSummary ? (
            <div ref={markAppliedSummaryRef} tabIndex={-1} className="applications-form__summary">
              <Notice variant="error" title={TEXT.applicationMarkAppliedFailedTitle}>
                {markAppliedSummary.prefixMessage ? <p>{markAppliedSummary.prefixMessage}</p> : null}
                <p>{markAppliedSummary.message}</p>
                {markAppliedSummary.detailMessage ? <p>{markAppliedSummary.detailMessage}</p> : null}
                {markAppliedSummary.tailMessage ? <p>{markAppliedSummary.tailMessage}</p> : null}
                {markAppliedSummary.storedDoc?.doc_id ? (
                  <p>
                    <Link to={`/documents/${encodeURIComponent(markAppliedSummary.storedDoc.doc_id)}`}>
                      {TEXT.applicationViewDocument}
                    </Link>
                  </p>
                ) : null}
                {markAppliedSummary.notFound ? (
                  <p>
                    <Link to={backPath}>{TEXT.applicationBackToList}</Link>
                  </p>
                ) : null}
              </Notice>
            </div>
          ) : null}

          {markAppliedSummary?.retryBlocked ? null : linkedJobAdUsable ? (
            <>
              <p className="application-link__note">{TEXT.applicationMarkAppliedReady(linkedJobAd.title)}</p>
              <p className="application-link__note">{TEXT.applicationMarkAppliedSnapshotHint}</p>
            </>
          ) : linkedJobAd ? (
            <p className="application-phone__warning">{TEXT.applicationMarkAppliedUnusableAd(linkedJobAd.title)}</p>
          ) : (
            <>
              <p className="application-link__note">{TEXT.applicationMarkAppliedSnapshotHint}</p>
              <ApplicationDocumentSourceFields
                legend={TEXT.applicationAdSourceLegend}
                source={adSource}
                sourceOrder={[DOCUMENT_SOURCE.paste, DOCUMENT_SOURCE.upload, DOCUMENT_SOURCE.existing]}
                onSourceChange={handleAdSourceChange}
                disabled={markAppliedBusy}
                loadingList={loadingDocs}
                listError={docsListError}
                onRetryList={loadExistingDocs}
                availableDocs={availableDocs}
                linkedDocIds={linkedDocIds}
                requireExtractedText={true}
                selectedDocId={selectedDocId}
                onDocChange={(value) => {
                  setSelectedDocId(value)
                  if (sourceFieldErrors.document) {
                    setSourceFieldErrors((current) => ({ ...current, document: undefined }))
                  }
                }}
                file={file}
                onFileChange={(picked) => {
                  setFile(picked)
                  discardUploadedJobAd()
                  setUploadTitle(picked ? titleFromFilename(picked.name) : '')
                  if (sourceFieldErrors.file || sourceFieldErrors.uploadTitle) {
                    setSourceFieldErrors((current) => ({ ...current, file: undefined, uploadTitle: undefined }))
                  }
                }}
                uploadTitle={uploadTitle}
                onUploadTitleChange={(value) => {
                  setUploadTitle(value)
                  discardUploadedJobAd()
                  if (sourceFieldErrors.uploadTitle) {
                    setSourceFieldErrors((current) => ({ ...current, uploadTitle: undefined }))
                  }
                }}
                pasteTitle={pasteTitle}
                onPasteTitleChange={(value) => {
                  setPasteTitle(value)
                  discardUploadedJobAd()
                  if (sourceFieldErrors.pasteTitle) {
                    setSourceFieldErrors((current) => ({ ...current, pasteTitle: undefined }))
                  }
                }}
                pasteText={pasteText}
                onPasteTextChange={(value) => {
                  setPasteText(value)
                  discardUploadedJobAd()
                  if (sourceFieldErrors.pasteText) {
                    setSourceFieldErrors((current) => ({ ...current, pasteText: undefined }))
                  }
                }}
                fieldErrors={sourceFieldErrors}
              />
            </>
          )}

          <div className="repository-page__actions">
            {canSubmitMarkApplied ? (
              <Button type="submit" loading={markAppliedBusy} disabled={markAppliedBusy}>
                {markAppliedBusy
                  ? TEXT.applicationMarkAppliedBusy
                  : (isRetryingMarkApplied ? TEXT.applicationMarkAppliedRetry : TEXT.applicationMarkAppliedSubmit)}
              </Button>
            ) : null}
            <Button
              type="button"
              variant="secondary"
              disabled={markAppliedBusy}
              onClick={handleCancelMarkApplied}
            >
              {TEXT.applicationEditCancel}
            </Button>
          </div>
          <p role="status" aria-live="polite" className="applications-form__progress">
            {activeStep ? STEP_LABELS[activeStep] : ''}
          </p>
        </form>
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
            disabled={submitting || markAppliedBusy}
            onChange={(event) => {
              setSelectedStatus(event.target.value)
              if (fieldError) setFieldError(null)
            }}
          />
        </div>
        <Button type="submit" loading={submitting} disabled={submitting || markAppliedBusy}>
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
