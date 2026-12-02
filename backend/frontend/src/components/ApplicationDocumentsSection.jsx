import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  SNAPSHOT_LOCKED_CODE,
  linkApplicationDocument,
  unlinkApplicationDocument,
} from '../api/applications.js'
import { ApiError } from '../api/client.js'
import { listDocuments, uploadDocument } from '../api/documents.js'
import useAuth from '../auth/useAuth.js'
import ApplicationDocumentSourceFields from './ApplicationDocumentSourceFields.jsx'
import Button from './Button.jsx'
import Notice from './Notice.jsx'
import SelectInput from './SelectInput.jsx'
import { APPLICATION_DOCUMENT_JOB_AD, TEXT } from '../constants.js'
import {
  DOCUMENT_SOURCE,
  applicationDocumentKindOptions,
  buildApplicationUploadPayload,
  canUnlinkDocument,
  defaultDocumentKindFor,
  documentHasExtractedText,
  documentKindLabel,
  documentLinkFailure,
  documentUploadFailure,
  isSnapshotKind,
  snapshotKindAlreadyLinkedMessage,
  sortLinkedDocuments,
  validateDocumentSourceInputs,
} from '../utils/applications.js'
import { formatDate } from '../utils/dates.js'
import { whenToRetry } from '../utils/retryAfter.js'
import { titleFromFilename } from '../utils/uploads.js'

/**
 * Linked documents section for one application: displays linked documents in
 * exact contract order, enforces snapshot lock outside Draft, and lets the user
 * link an existing document, upload a file, paste a job ad as TXT, or remove
 * an unlocked link.
 */
export default function ApplicationDocumentsSection({
  applicationId,
  applicationRoleTitle,
  applicationStatus,
  documents,
  onDocumentsChange,
  backPath,
}) {
  const { user } = useAuth()
  const kindOptions = useMemo(() => applicationDocumentKindOptions(), [])
  const sortedDocuments = useMemo(() => sortLinkedDocuments(documents), [documents])

  const [formOpen, setFormOpen] = useState(false)
  const [source, setSource] = useState(DOCUMENT_SOURCE.existing)
  const [selectedKind, setSelectedKind] = useState(APPLICATION_DOCUMENT_JOB_AD)
  const [selectedDocId, setSelectedDocId] = useState('')
  const [file, setFile] = useState(null)
  const [uploadTitle, setUploadTitle] = useState('')
  const [pasteTitle, setPasteTitle] = useState('')
  const [pasteText, setPasteText] = useState('')
  const [pendingUploadedDoc, setPendingUploadedDoc] = useState(null)

  const [fieldErrors, setFieldErrors] = useState({})
  const [formSummary, setFormSummary] = useState(null)
  const [sectionNotice, setSectionNotice] = useState(null)

  const [availableDocs, setAvailableDocs] = useState([])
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
  const firstRadioRef = useRef(null)
  const linkOpenButtonRef = useRef(null)

  useEffect(() => {
    if (!focusRequest) return
    if (focusRequest.target === 'sectionNotice') {
      sectionNoticeRef.current?.focus()
    } else if (focusRequest.target === 'formSummary') {
      formSummaryRef.current?.focus()
    } else if (focusRequest.target === 'firstRadio') {
      firstRadioRef.current?.focus()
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

  async function loadAvailableDocuments() {
    listAbortRef.current?.abort()
    const controller = new AbortController()
    listAbortRef.current = controller

    setLoadingList(true)
    setListError(null)

    try {
      const docs = await listDocuments({ signal: controller.signal })
      if (controller.signal.aborted) return
      setAvailableDocs(Array.isArray(docs) ? docs : [])
    } catch (error) {
      if (error?.name === 'AbortError' || controller.signal.aborted) return
      if (error instanceof ApiError && error.status === 401) return
      setListError(TEXT.applicationDocumentsListFailed)
    } finally {
      if (!controller.signal.aborted) {
        setLoadingList(false)
      }
    }
  }

  function handleOpenForm() {
    setSectionNotice(null)
    setSource(DOCUMENT_SOURCE.existing)
    setSelectedKind(defaultDocumentKindFor(sortedDocuments))
    setSelectedDocId('')
    setFile(null)
    setUploadTitle('')
    setPasteTitle(TEXT.applicationJobAdDefaultTitle(applicationRoleTitle))
    setPasteText('')
    setPendingUploadedDoc(null)
    setFieldErrors({})
    setFormSummary(null)
    setFormOpen(true)
    nextFocus('firstRadio')
    loadAvailableDocuments()
  }

  function handleCancelForm() {
    if (submitting) return
    listAbortRef.current?.abort()
    setLoadingList(false)
    setFormOpen(false)
    setPendingUploadedDoc(null)
    setFieldErrors({})
    setFormSummary(null)
    nextFocus('openButton')
  }

  function discardPendingUpload() {
    if (pendingUploadedDoc) {
      setPendingUploadedDoc(null)
      setFormSummary(null)
    }
  }

  function handleSourceChange(nextSource) {
    setSource(nextSource)
    setPendingUploadedDoc(null)
    setFieldErrors({})
    setFormSummary(null)
    if (nextSource === DOCUMENT_SOURCE.existing) {
      loadAvailableDocuments()
    }
  }

  const linkedDocIds = useMemo(
    () => new Set(sortedDocuments.map((doc) => doc.document_id)),
    [sortedDocuments],
  )
  const unlinkedDocs = useMemo(
    () => availableDocs.filter((doc) => !linkedDocIds.has(doc.doc_id)),
    [availableDocs, linkedDocIds],
  )
  const selectedDoc = useMemo(
    () => unlinkedDocs.find((doc) => doc.doc_id === selectedDocId) ?? null,
    [unlinkedDocs, selectedDocId],
  )

  const effectiveKind =
    source === DOCUMENT_SOURCE.paste ? APPLICATION_DOCUMENT_JOB_AD : selectedKind

  async function linkAndFinish(docId, linkKind, fallbackTitle, uploadedFirst) {
    try {
      const created = await linkApplicationDocument(applicationId, docId, linkKind)
      if (created) {
        onDocumentsChange((prev) => sortLinkedDocuments([...prev, created]))
      }
      setFormOpen(false)
      setSelectedDocId('')
      setFile(null)
      setUploadTitle('')
      setPasteText('')
      setPendingUploadedDoc(null)
      setFieldErrors({})
      setFormSummary(null)
      setSectionNotice({
        variant: 'info',
        message: TEXT.applicationDocumentLinked(created?.title ?? fallbackTitle ?? ''),
        notFound: false,
      })
      nextFocus('sectionNotice')
    } catch (error) {
      const mapped = documentLinkFailure(error)
      if (!mapped) return
      setFieldErrors(mapped.fieldErrors)
      setFormSummary({
        title: TEXT.applicationDocumentLinkFailedTitle,
        prefixMessage: uploadedFirst ? TEXT.applicationStepUploaded(fallbackTitle) : null,
        message: mapped.message,
        detailMessage: null,
        tailMessage: uploadedFirst
          ? TEXT.applicationNotLinked
          : (mapped.addNothingChanged ? TEXT.applicationUnchanged : null),
        storedDoc: uploadedFirst ? { doc_id: docId, title: fallbackTitle } : null,
        notFound: mapped.notFound,
      })
      nextFocus('formSummary')
    }
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (submittingRef.current) return

    setFieldErrors({})
    setFormSummary(null)

    const trimmedTitle =
      source === DOCUMENT_SOURCE.paste ? pasteTitle.trim() : uploadTitle.trim()

    if (!pendingUploadedDoc) {
      const validationErrors = validateDocumentSourceInputs({
        source,
        selectedDocId,
        selectableDocs: unlinkedDocs,
        requireExtractedText: false,
        file,
        uploadTitle,
        pasteTitle,
        pasteText,
      })
      if (Object.keys(validationErrors).length > 0) {
        setFieldErrors(validationErrors)
        setFormSummary({
          title: TEXT.applicationDocumentLinkFailedTitle,
          prefixMessage: null,
          message: TEXT.checkHighlightedFields,
          detailMessage: null,
          tailMessage: null,
          storedDoc: null,
          notFound: false,
        })
        nextFocus('formSummary')
        return
      }
    }

    if (source === DOCUMENT_SOURCE.existing) {
      submittingRef.current = true
      setSubmitting(true)
      try {
        await linkAndFinish(selectedDocId, effectiveKind, selectedDoc?.title, false)
      } finally {
        submittingRef.current = false
        setSubmitting(false)
      }
      return
    }

    if (pendingUploadedDoc) {
      submittingRef.current = true
      setSubmitting(true)
      try {
        await linkAndFinish(pendingUploadedDoc.doc_id, effectiveKind, pendingUploadedDoc.title, true)
      } finally {
        submittingRef.current = false
        setSubmitting(false)
      }
      return
    }

    if (isSnapshotKind(effectiveKind) && sortedDocuments.some((doc) => doc.kind === effectiveKind)) {
      setFormSummary({
        title: TEXT.applicationDocumentLinkFailedTitle,
        prefixMessage: null,
        message: snapshotKindAlreadyLinkedMessage(effectiveKind),
        detailMessage: null,
        tailMessage: TEXT.applicationUnchanged,
        storedDoc: null,
        notFound: false,
      })
      nextFocus('formSummary')
      return
    }

    const built = buildApplicationUploadPayload({
      source,
      file,
      uploadTitle,
      pasteTitle,
      pasteText,
      ownerRole: user?.role,
    })
    if (!built.payload) {
      setFieldErrors(built.fieldErrors)
      setFormSummary({
        title: TEXT.applicationDocumentLinkFailedTitle,
        prefixMessage: null,
        message: built.errorMessage,
        detailMessage: null,
        tailMessage: null,
        storedDoc: null,
        notFound: false,
      })
      nextFocus('formSummary')
      return
    }

    submittingRef.current = true
    setSubmitting(true)

    try {
      const uploaded = await uploadDocument(built.payload)
      const docId = uploaded?.doc_id
      const savedTitle = uploaded?.title || trimmedTitle
      if (!docId) {
        setFormSummary({
          title: TEXT.applicationDocumentLinkFailedTitle,
          prefixMessage: null,
          message: TEXT.uploadRejected,
          detailMessage: null,
          tailMessage: null,
          storedDoc: null,
          notFound: false,
        })
        nextFocus('formSummary')
        return
      }
      setPendingUploadedDoc({ doc_id: docId, title: savedTitle })
      await linkAndFinish(docId, effectiveKind, savedTitle, true)
    } catch (error) {
      const outcome = documentUploadFailure(error, trimmedTitle)
      if (!outcome) return

      if (outcome.titleError) {
        const titleField = source === DOCUMENT_SOURCE.paste ? 'pasteTitle' : 'uploadTitle'
        setFieldErrors({ [titleField]: outcome.titleError })
      }
      if (outcome.canContinueLinking && outcome.storedDoc) {
        setPendingUploadedDoc(outcome.storedDoc)
      } else {
        setPendingUploadedDoc(null)
      }
      setFormSummary({
        title: TEXT.applicationDocumentLinkFailedTitle,
        prefixMessage: null,
        message: outcome.titleError ? TEXT.checkHighlightedFields : outcome.message,
        detailMessage: outcome.duplicateHint
          ? TEXT.applicationUploadDuplicateUseExisting
          : outcome.detailMessage,
        tailMessage: null,
        storedDoc: outcome.storedDoc,
        notFound: false,
      })
      nextFocus('formSummary')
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
        title: TEXT.applicationDocumentRemoveFailedTitle,
        message: TEXT.applicationDocumentNotFound,
        notFound: true,
      })
    } else if (error instanceof ApiError && error.status === 409) {
      const message =
        error.code === SNAPSHOT_LOCKED_CODE
          ? TEXT.applicationSnapshotLocked
          : TEXT.applicationDocumentRemoveRejected
      setSectionNotice({
        variant: 'error',
        title: TEXT.applicationDocumentRemoveFailedTitle,
        message,
        notFound: false,
      })
    } else if (error instanceof ApiError && error.status === 429) {
      setSectionNotice({
        variant: 'error',
        title: TEXT.applicationDocumentRemoveFailedTitle,
        message: TEXT.applicationDocumentRemoveRateLimited(whenToRetry(error.retryAfter)),
        notFound: false,
      })
    } else if (error instanceof ApiError) {
      setSectionNotice({
        variant: 'error',
        title: TEXT.applicationDocumentRemoveFailedTitle,
        message: error.message || TEXT.applicationDocumentRemoveRejected,
        notFound: false,
      })
    } else {
      setSectionNotice({
        variant: 'error',
        title: TEXT.applicationDocumentRemoveFailedTitle,
        message: TEXT.applicationDocumentRemoveRejected,
        notFound: false,
      })
    }
    nextFocus('sectionNotice')
  }

  async function handleRemove(doc) {
    if (removingIdRef.current !== null) return
    removingIdRef.current = doc.document_id
    setRemovingId(doc.document_id)
    setSectionNotice(null)

    try {
      await unlinkApplicationDocument(applicationId, doc.document_id)
      onDocumentsChange((prev) => prev.filter((item) => item.document_id !== doc.document_id))
      setSectionNotice({
        variant: 'info',
        message: TEXT.applicationDocumentRemoved(doc.title),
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

  const showSnapshotLockNote =
    isSnapshotKind(effectiveKind) && !canUnlinkDocument(effectiveKind, applicationStatus)
  const showJobAdNoTextNote =
    source === DOCUMENT_SOURCE.existing &&
    effectiveKind === APPLICATION_DOCUMENT_JOB_AD &&
    selectedDoc &&
    !documentHasExtractedText(selectedDoc.status)
  const canSubmit =
    source !== DOCUMENT_SOURCE.existing ||
    (!loadingList && !listError && unlinkedDocs.length > 0)

  return (
    <section aria-labelledby="application-documents-heading" className="application-detail__section">
      <div className="application-detail__section-bar">
        <h2 id="application-documents-heading" className="applications-results__heading">
          {TEXT.applicationDocumentsHeading}
        </h2>
        {!formOpen ? (
          <Button
            ref={linkOpenButtonRef}
            type="button"
            variant="secondary"
            disabled={removingId !== null}
            onClick={handleOpenForm}
          >
            {TEXT.applicationDocumentLinkOpen}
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
          <h3>{TEXT.applicationDocumentLinkHeading}</h3>

          {formSummary ? (
            <div ref={formSummaryRef} tabIndex={-1} className="applications-form__summary">
              <Notice variant="error" title={formSummary.title}>
                {formSummary.prefixMessage ? <p>{formSummary.prefixMessage}</p> : null}
                <p>{formSummary.message}</p>
                {formSummary.detailMessage ? <p>{formSummary.detailMessage}</p> : null}
                {formSummary.tailMessage ? <p>{formSummary.tailMessage}</p> : null}
                {formSummary.storedDoc?.doc_id ? (
                  <p>
                    <Link to={`/documents/${encodeURIComponent(formSummary.storedDoc.doc_id)}`}>
                      {TEXT.applicationViewDocument}
                    </Link>
                  </p>
                ) : null}
                {formSummary.notFound ? (
                  <p>
                    <Link to={backPath}>{TEXT.applicationBackToList}</Link>
                  </p>
                ) : null}
              </Notice>
            </div>
          ) : null}

          <ApplicationDocumentSourceFields
            legend={TEXT.applicationDocumentSourceLegend}
            source={source}
            sourceOrder={[DOCUMENT_SOURCE.existing, DOCUMENT_SOURCE.upload, DOCUMENT_SOURCE.paste]}
            onSourceChange={handleSourceChange}
            disabled={submitting}
            firstRadioRef={firstRadioRef}
            loadingList={loadingList}
            listError={listError}
            onRetryList={loadAvailableDocuments}
            availableDocs={availableDocs}
            linkedDocIds={linkedDocIds}
            requireExtractedText={false}
            selectedDocId={selectedDocId}
            onDocChange={(value) => {
              setSelectedDocId(value)
              if (fieldErrors.document) setFieldErrors((current) => ({ ...current, document: undefined }))
            }}
            file={file}
            onFileChange={(picked) => {
              setFile(picked)
              discardPendingUpload()
              setUploadTitle(picked ? titleFromFilename(picked.name) : '')
              if (fieldErrors.file || fieldErrors.uploadTitle) {
                setFieldErrors((current) => ({ ...current, file: undefined, uploadTitle: undefined }))
              }
            }}
            uploadTitle={uploadTitle}
            onUploadTitleChange={(value) => {
              setUploadTitle(value)
              discardPendingUpload()
              if (fieldErrors.uploadTitle) {
                setFieldErrors((current) => ({ ...current, uploadTitle: undefined }))
              }
            }}
            pasteTitle={pasteTitle}
            onPasteTitleChange={(value) => {
              setPasteTitle(value)
              discardPendingUpload()
              if (fieldErrors.pasteTitle) {
                setFieldErrors((current) => ({ ...current, pasteTitle: undefined }))
              }
            }}
            pasteText={pasteText}
            onPasteTextChange={(value) => {
              setPasteText(value)
              discardPendingUpload()
              if (fieldErrors.pasteText) {
                setFieldErrors((current) => ({ ...current, pasteText: undefined }))
              }
            }}
            fieldErrors={fieldErrors}
          />

          {source !== DOCUMENT_SOURCE.paste ? (
            <SelectInput
              name="kind"
              label={TEXT.applicationDocumentKindLabel}
              options={kindOptions}
              value={selectedKind}
              error={fieldErrors.kind}
              disabled={submitting}
              onChange={(event) => {
                setSelectedKind(event.target.value)
                if (fieldErrors.kind) setFieldErrors((current) => ({ ...current, kind: undefined }))
              }}
            />
          ) : null}

          {showSnapshotLockNote ? <p className="application-link__note">{TEXT.applicationDocumentLockWarning}</p> : null}

          {showJobAdNoTextNote ? (
            <p className="application-phone__warning">{TEXT.applicationJobAdPickerNoTextWarning}</p>
          ) : null}

          <div className="repository-page__actions">
            {canSubmit ? (
              <Button type="submit" loading={submitting} disabled={submitting}>
                {submitting
                  ? TEXT.applicationDocumentLinking
                  : (pendingUploadedDoc ? TEXT.applicationMarkAppliedRetry : TEXT.applicationDocumentLinkSubmit)}
              </Button>
            ) : null}
            <Button type="button" variant="secondary" disabled={submitting} onClick={handleCancelForm}>
              {TEXT.applicationEditCancel}
            </Button>
          </div>
        </form>
      ) : null}

      {sortedDocuments.length === 0 ? (
        <p className="application-links__empty">{TEXT.applicationNoDocuments}</p>
      ) : (
        <ul className="application-links">
          {sortedDocuments.map((doc) => {
            const removable = canUnlinkDocument(doc.kind, applicationStatus)
            const isRemoving = removingId === doc.document_id
            const showNoTextWarning =
              doc.kind === APPLICATION_DOCUMENT_JOB_AD && !documentHasExtractedText(doc.status)
            const metaParts = [doc.file_type, doc.status].filter(Boolean)

            return (
              <li key={doc.document_id} className="application-link">
                <div className="application-link__main">
                  <div className="application-link__title-row">
                    <span className="application-link__kind">{documentKindLabel(doc.kind)}</span>
                    <Link to={`/documents/${encodeURIComponent(doc.document_id)}`}>{doc.title}</Link>
                  </div>
                  <p className="application-link__meta">
                    {metaParts.join(' · ')}
                    {metaParts.length > 0 && doc.linked_at ? ' · ' : null}
                    {doc.linked_at ? (
                      <>
                        {TEXT.applicationDocumentLinkedOn}{' '}
                        <time dateTime={doc.linked_at}>{formatDate(doc.linked_at)}</time>
                      </>
                    ) : null}
                  </p>
                  {showNoTextWarning ? (
                    <p className="application-phone__warning">{TEXT.applicationJobAdNoTextWarning}</p>
                  ) : null}
                </div>
                <div className="application-link__actions">
                  {removable ? (
                    <Button
                      type="button"
                      variant="secondary"
                      loading={isRemoving}
                      disabled={removingId !== null}
                      aria-label={
                        isRemoving
                          ? TEXT.applicationDocumentRemoving
                          : TEXT.applicationDocumentRemoveLabel(doc.title)
                      }
                      onClick={() => handleRemove(doc)}
                    >
                      {isRemoving ? TEXT.applicationDocumentRemoving : TEXT.applicationDocumentRemove}
                    </Button>
                  ) : (
                    <span className="application-link__locked">{TEXT.applicationDocumentLockedNote}</span>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
