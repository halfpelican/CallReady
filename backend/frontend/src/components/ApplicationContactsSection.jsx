import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  createContact,
  deleteContact,
  TOO_MANY_CONTACTS_CODE,
  updateContact,
} from '../api/applications.js'
import { ApiError } from '../api/client.js'
import Button from './Button.jsx'
import Dialog from './Dialog.jsx'
import Notice from './Notice.jsx'
import TextInput from './TextInput.jsx'
import { MAXIMUM_PHONE_NUMBERS_PER_CONTACT, TEXT } from '../constants.js'
import {
  CONTACT_SCALAR_FIELDS,
  diffContactFields,
  extractPhoneNumberErrors,
  loadedPhoneRows,
} from '../utils/applications.js'
import { extractFieldErrors } from '../utils/fieldErrors.js'
import { whenToRetry } from '../utils/retryAfter.js'

function initialScalarsFor(contact) {
  return {
    name: contact?.name ?? '',
    organisation: contact?.organisation ?? '',
    role: contact?.role ?? '',
    email: contact?.email ?? '',
  }
}

function buildInitialPhoneRows(modeType, initialContact) {
  if (modeType !== 'edit' || !initialContact) return []
  return loadedPhoneRows(initialContact.phone_numbers).map((row, index) => ({
    id: index + 1,
    number: row.number,
    label: row.label,
  }))
}

function ContactForm({
  modeType,
  initialContact,
  applicationId,
  backPath,
  onSaved,
  onCancel,
}) {
  const [scalars, setScalars] = useState(() => initialScalarsFor(initialContact))
  const [phoneRows, setPhoneRows] = useState(() => buildInitialPhoneRows(modeType, initialContact))
  const [submitting, setSubmitting] = useState(false)
  const [scalarErrors, setScalarErrors] = useState({})
  const [phoneGroupError, setPhoneGroupError] = useState(null)
  const [phoneRowErrors, setPhoneRowErrors] = useState({})
  const [summaryError, setSummaryError] = useState(null)
  const [notFound, setNotFound] = useState(false)
  const [errorFocusCount, setErrorFocusCount] = useState(0)

  const inFlightRef = useRef(false)
  const nextRowIdRef = useRef((initialContact?.phone_numbers?.length ?? 0) + 1)
  const pendingPhoneFocusIdRef = useRef(null)
  const nameInputRef = useRef(null)
  const summaryRef = useRef(null)
  const addPhoneButtonRef = useRef(null)
  const phoneInputRefs = useRef(new Map())

  useEffect(() => {
    nameInputRef.current?.focus()
  }, [])

  useEffect(() => {
    if (errorFocusCount > 0) summaryRef.current?.focus()
  }, [errorFocusCount])

  useEffect(() => {
    if (pendingPhoneFocusIdRef.current === null) return
    const target = phoneInputRefs.current.get(pendingPhoneFocusIdRef.current)
    pendingPhoneFocusIdRef.current = null
    target?.focus()
  })

  function handleScalarChange(field) {
    return (event) => {
      const value = event.target.value
      setScalars((current) => ({ ...current, [field]: value }))
      if (scalarErrors[field]) {
        setScalarErrors((current) => ({ ...current, [field]: undefined }))
      }
    }
  }

  function handlePhoneChange(index, key) {
    return (event) => {
      const value = event.target.value
      setPhoneRows((current) =>
        current.map((row, rowIndex) => (rowIndex === index ? { ...row, [key]: value } : row)),
      )
      if (phoneGroupError) setPhoneGroupError(null)
      if (phoneRowErrors[index]?.[key]) {
        setPhoneRowErrors((current) => ({
          ...current,
          [index]: { ...current[index], [key]: undefined },
        }))
      }
    }
  }

  function handleAddPhoneRow() {
    if (phoneRows.length >= MAXIMUM_PHONE_NUMBERS_PER_CONTACT) return
    const row = { id: nextRowIdRef.current++, number: '', label: '' }
    pendingPhoneFocusIdRef.current = row.id
    setPhoneRows((current) => [...current, row])
    setPhoneGroupError(null)
    setPhoneRowErrors({})
  }

  function handleRemovePhoneRow(index) {
    const remaining = phoneRows.filter((_, rowIndex) => rowIndex !== index)
    const fallbackRow = remaining[index] ?? remaining[remaining.length - 1]
    if (fallbackRow) {
      pendingPhoneFocusIdRef.current = fallbackRow.id
    } else {
      pendingPhoneFocusIdRef.current = null
      addPhoneButtonRef.current?.focus()
    }
    setPhoneRows(remaining)
    setPhoneGroupError(null)
    setPhoneRowErrors({})
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (inFlightRef.current) return

    setScalarErrors({})
    setPhoneGroupError(null)
    setPhoneRowErrors({})
    setSummaryError(null)
    setNotFound(false)

    if (modeType === 'edit' && initialContact) {
      const changes = diffContactFields(initialContact, scalars, phoneRows)
      if (Object.keys(changes).length === 0) {
        onSaved(null, 'unchanged')
        return
      }

      inFlightRef.current = true
      setSubmitting(true)
      try {
        const updated = await updateContact(applicationId, initialContact.contact_id, changes)
        onSaved(updated, 'saved')
      } catch (error) {
        handleMutationError(error)
      } finally {
        inFlightRef.current = false
        setSubmitting(false)
      }
      return
    }

    inFlightRef.current = true
    setSubmitting(true)
    try {
      const created = await createContact(applicationId, scalars, phoneRows)
      onSaved(created, 'added')
    } catch (error) {
      handleMutationError(error)
    } finally {
      inFlightRef.current = false
      setSubmitting(false)
    }
  }

  function handleMutationError(error) {
    if (error instanceof ApiError && error.status === 401) return

    if (error instanceof ApiError && error.status === 404) {
      setSummaryError(TEXT.applicationContactNotFound)
      setNotFound(true)
    } else if (error instanceof ApiError && error.status === 409) {
      setSummaryError(
        error.code === TOO_MANY_CONTACTS_CODE
          ? TEXT.applicationContactsAtLimit
          : TEXT.applicationContactRejected,
      )
    } else if (error instanceof ApiError && error.status === 429) {
      setSummaryError(TEXT.applicationContactSaveRateLimited(whenToRetry(error.retryAfter)))
    } else if (error instanceof ApiError && error.status === 400) {
      const { fieldErrors, formError } = extractFieldErrors(error, CONTACT_SCALAR_FIELDS)
      const phoneErrors = extractPhoneNumberErrors(error)
      setScalarErrors(fieldErrors)
      setPhoneGroupError(phoneErrors.groupError)
      setPhoneRowErrors(phoneErrors.rowErrors)
      const anyInline = Object.keys(fieldErrors).length > 0 || phoneErrors.hasErrors
      setSummaryError(anyInline ? TEXT.checkHighlightedFields : (formError || TEXT.applicationContactRejected))
    } else if (error instanceof ApiError) {
      setSummaryError(error.message || TEXT.applicationContactRejected)
    } else {
      setSummaryError(TEXT.applicationContactRejected)
    }
    setErrorFocusCount((count) => count + 1)
  }

  const atPhoneLimit = phoneRows.length >= MAXIMUM_PHONE_NUMBERS_PER_CONTACT

  return (
    <form className="contact-form" onSubmit={handleSubmit} noValidate>
      {modeType === 'edit' ? (
        <h4>{TEXT.applicationContactEditHeading}</h4>
      ) : (
        <h3>{TEXT.applicationContactAddHeading}</h3>
      )}

      {summaryError ? (
        <div ref={summaryRef} tabIndex={-1} className="applications-form__summary">
          <Notice variant="error" title={TEXT.applicationContactFailedTitle}>
            <p>{summaryError}</p>
            {notFound ? (
              <p>
                <Link to={backPath}>{TEXT.applicationBackToList}</Link>
              </p>
            ) : null}
          </Notice>
        </div>
      ) : null}

      <div className="applications-form__grid">
        <TextInput
          ref={nameInputRef}
          name="name"
          label={TEXT.applicationContactNameLabel}
          hint={TEXT.applicationContactNameHint}
          value={scalars.name}
          error={scalarErrors.name}
          disabled={submitting}
          onChange={handleScalarChange('name')}
        />
        <TextInput
          name="organisation"
          label={TEXT.applicationContactOrgLabel}
          value={scalars.organisation}
          error={scalarErrors.organisation}
          disabled={submitting}
          onChange={handleScalarChange('organisation')}
        />
        <TextInput
          name="role"
          label={TEXT.applicationContactRoleLabel}
          value={scalars.role}
          error={scalarErrors.role}
          disabled={submitting}
          onChange={handleScalarChange('role')}
        />
        <TextInput
          name="email"
          type="email"
          label={TEXT.applicationContactEmailLabel}
          value={scalars.email}
          error={scalarErrors.email}
          disabled={submitting}
          onChange={handleScalarChange('email')}
        />
      </div>

      <fieldset className="application-phones">
        <legend className="application-phones__legend">{TEXT.applicationPhonesLegend}</legend>
        {phoneGroupError ? (
          <p className="field__error" role="alert">
            {phoneGroupError}
          </p>
        ) : null}

        {phoneRows.map((row, index) => {
          const rowNumber = index + 1
          const rowError = phoneRowErrors[index] ?? {}
          return (
            <div key={row.id} className="application-phones__row">
              <div className="application-phones__field">
                <TextInput
                  ref={(node) => {
                    if (node) phoneInputRefs.current.set(row.id, node)
                    else phoneInputRefs.current.delete(row.id)
                  }}
                  type="tel"
                  name={`phone_numbers[${index}].number`}
                  label={TEXT.applicationPhoneNumberRowLabel(rowNumber)}
                  value={row.number}
                  error={rowError.number}
                  disabled={submitting}
                  onChange={handlePhoneChange(index, 'number')}
                />
              </div>
              <div className="application-phones__field">
                <TextInput
                  name={`phone_numbers[${index}].label`}
                  label={TEXT.applicationPhoneLabelRowLabel(rowNumber)}
                  value={row.label}
                  error={rowError.label}
                  disabled={submitting}
                  onChange={handlePhoneChange(index, 'label')}
                />
              </div>
              <div className="application-phones__remove">
                <Button
                  type="button"
                  variant="secondary"
                  aria-label={TEXT.applicationPhoneRemoveLabel(rowNumber)}
                  disabled={submitting}
                  onClick={() => handleRemovePhoneRow(index)}
                >
                  {TEXT.applicationPhoneRemove}
                </Button>
              </div>
            </div>
          )
        })}

        <div className="application-phones__controls">
          <Button
            ref={addPhoneButtonRef}
            type="button"
            variant="secondary"
            disabled={submitting || atPhoneLimit}
            onClick={handleAddPhoneRow}
          >
            {TEXT.applicationPhoneAdd}
          </Button>
          {atPhoneLimit ? (
            <p className="field__hint">{TEXT.applicationPhoneLimitNote}</p>
          ) : null}
        </div>
      </fieldset>

      <div className="repository-page__actions">
        <Button type="submit" loading={submitting} disabled={submitting}>
          {submitting
            ? TEXT.applicationContactSaving
            : (modeType === 'edit' ? TEXT.applicationContactSave : TEXT.applicationContactSubmit)}
        </Button>
        <Button type="button" variant="secondary" disabled={submitting} onClick={onCancel}>
          {TEXT.applicationEditCancel}
        </Button>
      </div>
    </form>
  )
}

/**
 * Contacts list with inline add, edit and delete for an application. Renders
 * contacts and phone numbers in exact server order and warns when `valid === false`.
 */
export default function ApplicationContactsSection({ applicationId, contacts, onContactsChange, backPath }) {
  const [mode, setMode] = useState(null)
  const [sectionNotice, setSectionNotice] = useState(null)
  const [deletingTarget, setDeletingTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [focusRequest, setFocusRequest] = useState(null)

  const deleteInFlightRef = useRef(false)
  const focusNonceRef = useRef(0)
  const headingRef = useRef(null)
  const errorSummaryRef = useRef(null)
  const addButtonRef = useRef(null)
  const editButtonRefs = useRef(new Map())

  useEffect(() => {
    if (!focusRequest) return
    if (focusRequest.target === 'errorSummary') {
      errorSummaryRef.current?.focus()
    } else if (focusRequest.target === 'heading') {
      headingRef.current?.focus()
    } else if (focusRequest.target === 'addButton') {
      addButtonRef.current?.focus()
    } else if (focusRequest.target === 'editButton') {
      const target = editButtonRefs.current.get(focusRequest.contactId) ?? headingRef.current
      target?.focus()
    }
  }, [focusRequest])

  function nextFocus(target, contactId = null) {
    focusNonceRef.current += 1
    setFocusRequest({ target, contactId, nonce: focusNonceRef.current })
  }

  function handleAddSaved(created) {
    onContactsChange((prev) => [...prev, created])
    setMode(null)
    setSectionNotice({ variant: 'info', message: TEXT.applicationContactAdded, notFound: false })
    nextFocus('heading')
  }

  function handleEditSaved(contactId, updated, outcome) {
    if (outcome === 'unchanged') {
      setMode(null)
      setSectionNotice({ variant: 'info', message: TEXT.applicationContactUnchanged, notFound: false })
      nextFocus('editButton', contactId)
      return
    }
    onContactsChange((prev) => prev.map((item) => (item.contact_id === contactId ? updated : item)))
    setMode(null)
    setSectionNotice({ variant: 'info', message: TEXT.applicationContactSaved, notFound: false })
    nextFocus('editButton', contactId)
  }

  function handleCancelForm() {
    if (mode?.type === 'edit') {
      const contactId = mode.contactId
      setMode(null)
      nextFocus('editButton', contactId)
      return
    }
    setMode(null)
    nextFocus('addButton')
  }

  async function handleConfirmDelete() {
    if (!deletingTarget || deleteInFlightRef.current) return
    deleteInFlightRef.current = true
    setDeleting(true)
    const target = deletingTarget

    try {
      await deleteContact(applicationId, target.contact_id)
      onContactsChange((prev) => prev.filter((item) => item.contact_id !== target.contact_id))
      if (mode?.type === 'edit' && mode.contactId === target.contact_id) {
        setMode(null)
      }
      setDeletingTarget(null)
      setSectionNotice({
        variant: 'info',
        message: TEXT.applicationContactDeleted(target.name),
        notFound: false,
      })
    } catch (error) {
      setDeletingTarget(null)
      if (error instanceof ApiError && error.status === 401) return
      if (error instanceof ApiError && error.status === 404) {
        setSectionNotice({
          variant: 'error',
          title: TEXT.applicationContactDeleteFailed,
          message: TEXT.applicationContactNotFound,
          notFound: true,
        })
      } else if (error instanceof ApiError && error.status === 429) {
        setSectionNotice({
          variant: 'error',
          title: TEXT.applicationContactDeleteFailed,
          message: TEXT.applicationContactDeleteRateLimited(whenToRetry(error.retryAfter)),
          notFound: false,
        })
      } else if (error instanceof ApiError) {
        setSectionNotice({
          variant: 'error',
          title: TEXT.applicationContactDeleteFailed,
          message: error.message || TEXT.applicationContactDeleteFailed,
          notFound: false,
        })
      } else {
        setSectionNotice({
          variant: 'error',
          title: TEXT.applicationContactDeleteFailed,
          message: TEXT.applicationContactDeleteFailed,
          notFound: false,
        })
      }
      nextFocus('errorSummary')
    } finally {
      deleteInFlightRef.current = false
      setDeleting(false)
    }
  }

  return (
    <section aria-labelledby="application-contacts-heading" className="application-detail__section">
      <div className="application-detail__section-bar">
        <h2 ref={headingRef} id="application-contacts-heading" tabIndex={-1} className="applications-results__heading">
          {TEXT.applicationContactsHeading}
        </h2>
        {mode?.type !== 'add' ? (
          <Button
            ref={addButtonRef}
            type="button"
            variant="secondary"
            onClick={() => {
              setSectionNotice(null)
              setMode({ type: 'add' })
            }}
          >
            {TEXT.applicationContactAddOpen}
          </Button>
        ) : null}
      </div>

      {sectionNotice ? (
        <div
          ref={sectionNotice.variant === 'error' ? errorSummaryRef : null}
          tabIndex={sectionNotice.variant === 'error' ? -1 : undefined}
          className={sectionNotice.variant === 'error' ? 'applications-form__summary' : undefined}
        >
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

      {mode?.type === 'add' ? (
        <ContactForm
          key="add-contact"
          modeType="add"
          initialContact={null}
          applicationId={applicationId}
          backPath={backPath}
          onSaved={(created) => handleAddSaved(created)}
          onCancel={handleCancelForm}
        />
      ) : null}

      {contacts.length === 0 ? (
        <p className="application-contacts__empty">{TEXT.applicationNoContacts}</p>
      ) : (
        <ul className="application-contacts">
          {contacts.map((contact) => {
            const isEditing = mode?.type === 'edit' && mode.contactId === contact.contact_id
            const phoneNumbers = contact.phone_numbers ?? []
            return (
              <li key={contact.contact_id} className="application-contact">
                <div className="application-contact__header">
                  <div>
                    <h3 className="application-contact__name">{contact.name}</h3>
                    {contact.role || contact.organisation ? (
                      <p className="application-contact__meta">
                        {[contact.role, contact.organisation].filter(Boolean).join(' · ')}
                      </p>
                    ) : null}
                    {contact.email ? (
                      <p className="application-contact__meta">{contact.email}</p>
                    ) : null}
                  </div>

                  {!isEditing ? (
                    <div className="application-contact__actions">
                      <Button
                        ref={(node) => {
                          if (node) editButtonRefs.current.set(contact.contact_id, node)
                          else editButtonRefs.current.delete(contact.contact_id)
                        }}
                        type="button"
                        variant="secondary"
                        aria-label={TEXT.applicationContactEditLabel(contact.name)}
                        onClick={() => {
                          setSectionNotice(null)
                          setMode({ type: 'edit', contactId: contact.contact_id })
                        }}
                      >
                        {TEXT.applicationContactEdit}
                      </Button>
                      <Button
                        type="button"
                        variant="secondary"
                        aria-label={TEXT.applicationContactDeleteLabel(contact.name)}
                        onClick={() => setDeletingTarget(contact)}
                      >
                        {TEXT.applicationContactDelete}
                      </Button>
                    </div>
                  ) : null}
                </div>

                {phoneNumbers.length > 0 && !isEditing ? (
                  <ul className="application-contact__phones">
                    {phoneNumbers.map((phone) => (
                      <li key={phone.phone_number_id} className="application-phone">
                        <span className="application-phone__e164">{phone.e164}</span>
                        {phone.label ? <span className="application-phone__label">{phone.label}</span> : null}
                        {phone.valid === false ? (
                          <span className="application-phone__warning">{TEXT.applicationPhoneInvalidWarning}</span>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                ) : null}

                {isEditing ? (
                  <ContactForm
                    key={`edit-${contact.contact_id}`}
                    modeType="edit"
                    initialContact={contact}
                    applicationId={applicationId}
                    backPath={backPath}
                    onSaved={(updated, outcome) => handleEditSaved(contact.contact_id, updated, outcome)}
                    onCancel={handleCancelForm}
                  />
                ) : null}
              </li>
            )
          })}
        </ul>
      )}

      {deletingTarget ? (
        <Dialog
          title={TEXT.applicationContactDeleteConfirm(deletingTarget.name)}
          confirmLabel={TEXT.applicationContactDeleteConfirmLabel}
          busyLabel={TEXT.applicationContactDeleting}
          cancelLabel={TEXT.applicationDeleteCancel}
          busy={deleting}
          returnFocusRef={headingRef}
          onConfirm={handleConfirmDelete}
          onCancel={() => {
            if (!deleting) setDeletingTarget(null)
          }}
        >
          <p>{TEXT.applicationContactDeleteBody}</p>
        </Dialog>
      ) : null}
    </section>
  )
}
