import { useId, useMemo } from 'react'
import { TEXT } from '../constants.js'
import { DOCUMENT_SOURCE, documentHasExtractedText } from '../utils/applications.js'
import { FILE_INPUT_ACCEPT } from '../utils/uploads.js'
import Button from './Button.jsx'
import FileDropZone from './FileDropZone.jsx'
import Notice from './Notice.jsx'
import SelectInput from './SelectInput.jsx'
import TextAreaInput from './TextAreaInput.jsx'
import TextInput from './TextInput.jsx'

const SOURCE_LABELS = {
  [DOCUMENT_SOURCE.existing]: TEXT.applicationAdSourceExisting,
  [DOCUMENT_SOURCE.upload]: TEXT.applicationAdSourceUpload,
  [DOCUMENT_SOURCE.paste]: TEXT.applicationAdSourcePaste,
}

/**
 * Shared three-source document / job-ad picker used by both "Mark as applied"
 * and "Link a document": choosing an existing document (excluding already-linked
 * items), uploading a file, or pasting job ad text as a TXT upload.
 *
 * Enforces C-15 visibility copy (never shows `TEXT.visibilityFixed`) and, when
 * `requireExtractedText` is true, marks documents without stored text as
 * disabled options with their reason.
 */
export default function ApplicationDocumentSourceFields({
  legend,
  source,
  sourceOrder,
  onSourceChange,
  disabled = false,
  firstRadioRef,
  loadingList = false,
  listError = null,
  onRetryList,
  availableDocs = [],
  linkedDocIds,
  requireExtractedText = false,
  selectedDocId = '',
  onDocChange,
  file = null,
  onFileChange,
  uploadTitle = '',
  onUploadTitleChange,
  pasteTitle = '',
  onPasteTitleChange,
  pasteText = '',
  onPasteTextChange,
  fieldErrors = {},
}) {
  const radioGroupName = useId()

  const unlinkedDocs = useMemo(
    () => availableDocs.filter((doc) => !linkedDocIds?.has(doc.doc_id)),
    [availableDocs, linkedDocIds],
  )

  const usableCount = useMemo(
    () =>
      requireExtractedText
        ? unlinkedDocs.filter((doc) => documentHasExtractedText(doc.status)).length
        : unlinkedDocs.length,
    [requireExtractedText, unlinkedDocs],
  )

  const documentOptions = useMemo(
    () => [
      { value: '', label: TEXT.applicationDocumentSelectBlank },
      ...unlinkedDocs.map((doc) => {
        const disabledOption = requireExtractedText && !documentHasExtractedText(doc.status)
        return {
          value: doc.doc_id,
          label: disabledOption
            ? TEXT.applicationDocumentUnavailableNoText(doc.title, doc.status)
            : `${doc.title} (${doc.status})`,
          disabled: disabledOption,
        }
      }),
    ],
    [requireExtractedText, unlinkedDocs],
  )

  return (
    <>
      <fieldset className="application-source-fieldset">
        <legend>{legend}</legend>
        {sourceOrder.map((optionKey, index) => (
          <div key={optionKey} className="application-source-fieldset__choice">
            <input
              ref={index === 0 ? firstRadioRef : undefined}
              type="radio"
              id={`${radioGroupName}-${optionKey}`}
              name={radioGroupName}
              value={optionKey}
              checked={source === optionKey}
              disabled={disabled}
              onChange={() => onSourceChange(optionKey)}
            />
            <label htmlFor={`${radioGroupName}-${optionKey}`}>{SOURCE_LABELS[optionKey]}</label>
          </div>
        ))}
      </fieldset>

      <p className="application-link__note">
        {source === DOCUMENT_SOURCE.existing
          ? TEXT.applicationLinkVisibilityNote
          : TEXT.applicationUploadVisibilityNote}
      </p>

      {source === DOCUMENT_SOURCE.existing ? (
        loadingList ? (
          <p role="status" className="application-link__note">
            {TEXT.applicationDocumentsLoading}
          </p>
        ) : listError ? (
          <div className="application-link__list-error">
            <Notice variant="error" title={listError}>
              <p>
                <Button type="button" variant="secondary" disabled={disabled} onClick={onRetryList}>
                  {TEXT.uploadRetry}
                </Button>
              </p>
            </Notice>
          </div>
        ) : availableDocs.length === 0 ? (
          <p className="application-links__empty">{TEXT.applicationDocumentsNoneAvailable}</p>
        ) : unlinkedDocs.length === 0 ? (
          <p className="application-links__empty">{TEXT.applicationDocumentsAllLinked}</p>
        ) : (
          <>
            <SelectInput
              name="document"
              label={TEXT.applicationDocumentSelectLabel}
              options={documentOptions}
              value={selectedDocId}
              error={fieldErrors.document}
              disabled={disabled || usableCount === 0}
              onChange={(event) => onDocChange(event.target.value)}
            />
            {requireExtractedText && usableCount === 0 ? (
              <p className="application-link__note">{TEXT.applicationDocumentsNoneUsable}</p>
            ) : null}
          </>
        )
      ) : null}

      {source === DOCUMENT_SOURCE.upload ? (
        <>
          <FileDropZone
            label={TEXT.applicationDocumentFileLabel}
            hint={TEXT.uploadDropHint}
            accept={FILE_INPUT_ACCEPT}
            disabled={disabled}
            disabledReason={TEXT.dropZoneBusy}
            error={fieldErrors.file}
            status={file ? file.name : TEXT.uploadQueueEmpty}
            onFiles={(files) => onFileChange(files[0] ?? null)}
          />
          <TextInput
            name="upload_title"
            label={TEXT.applicationDocumentTitleLabel}
            value={uploadTitle}
            error={fieldErrors.uploadTitle}
            disabled={disabled}
            required
            onChange={(event) => onUploadTitleChange(event.target.value)}
          />
        </>
      ) : null}

      {source === DOCUMENT_SOURCE.paste ? (
        <>
          <TextInput
            name="job_ad_title"
            label={TEXT.applicationJobAdTitleLabel}
            value={pasteTitle}
            error={fieldErrors.pasteTitle}
            disabled={disabled}
            required
            onChange={(event) => onPasteTitleChange(event.target.value)}
          />
          <TextAreaInput
            name="job_ad_text"
            label={TEXT.applicationJobAdTextLabel}
            hint={TEXT.applicationJobAdTextHint}
            rows={6}
            value={pasteText}
            error={fieldErrors.pasteText}
            disabled={disabled}
            required
            onChange={(event) => onPasteTextChange(event.target.value)}
          />
        </>
      ) : null}
    </>
  )
}
