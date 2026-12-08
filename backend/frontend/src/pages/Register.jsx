import { useEffect, useId, useRef, useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { ApiError } from '../api/client.js'
import { REGISTRATION } from '../auth/registrationContext.js'
import useAuth from '../auth/useAuth.js'
import useRegistration from '../auth/useRegistration.js'
import Button from '../components/Button.jsx'
import Notice from '../components/Notice.jsx'
import PasswordInput from '../components/PasswordInput.jsx'
import PasswordRequirements from '../components/PasswordRequirements.jsx'
import TextInput from '../components/TextInput.jsx'
import { REGISTRATION_CLOSED_CODE, TEXT } from '../constants.js'
import useDocumentTitle from '../hooks/useDocumentTitle.js'
import { extractFieldErrors } from '../utils/fieldErrors.js'
import { validateRegistration } from '../utils/validation.js'
import './AuthPage.css'

/* Fields the server may return validation messages for. `confirmPassword` is
   not among them: it is a client-side check and never leaves the browser. */
const FIELDS = ['name', 'email', 'password']

const EMPTY_VALUES = { name: '', email: '', password: '', confirmPassword: '' }

/**
 * The registration form as a pure view. All state comes in as props so every
 * state — field error, mismatch, each rule unmet then met, submit disabled then
 * enabled, submitting — can be rendered directly.
 *
 * FR-01 Front-End: "the submit button remains disabled until all client-side
 * checks pass", so `canSubmit` is computed by the caller from
 * validateRegistration and passed in.
 */
export function RegisterForm({
  values,
  fieldErrors,
  formError,
  canSubmit,
  submitting,
  onChange,
  onBlur,
  onSubmit,
}) {
  const requirementsId = useId()

  return (
    <form className="auth-form" onSubmit={onSubmit} noValidate>
      {formError ? (
        <Notice variant="error" title="Could not create your account">
          {formError}
        </Notice>
      ) : null}
      <TextInput
        label="Full name"
        name="name"
        autoComplete="name"
        required
        value={values.name}
        error={fieldErrors.name}
        onChange={onChange}
        onBlur={onBlur}
      />
      <TextInput
        label="Email"
        name="email"
        type="email"
        autoComplete="email"
        required
        value={values.email}
        error={fieldErrors.email}
        onChange={onChange}
        onBlur={onBlur}
      />
      {/* The requirements panel describes the password field, so the field points
          at it with aria-describedby rather than repeating the rules in a hint. */}
      <PasswordInput
        label="Password"
        name="password"
        autoComplete="new-password"
        required
        value={values.password}
        error={fieldErrors.password}
        describedBy={requirementsId}
        onChange={onChange}
        onBlur={onBlur}
      />
      <PasswordRequirements id={requirementsId} password={values.password} />
      <PasswordInput
        label="Confirm password"
        name="confirmPassword"
        toggleLabel="Show confirmed password"
        autoComplete="new-password"
        required
        value={values.confirmPassword}
        error={fieldErrors.confirmPassword}
        onChange={onChange}
        onBlur={onBlur}
      />
      <div className="auth-form__actions">
        <Button type="submit" loading={submitting} disabled={submitting || !canSubmit}>
          {submitting ? 'Creating account…' : 'Create account'}
        </Button>
        {/* A disabled button cannot be focused, so the reason sits beside it in
            ordinary text rather than in a description only it would carry. */}
        {!canSubmit && !submitting ? (
          <p className="auth-form__gate">Complete every field and password requirement to continue.</p>
        ) : null}
      </div>
    </form>
  )
}

/**
 * FR-01 user registration, offered only while the server takes new accounts (CR-07,
 * C-06).
 *
 * The page asks nothing itself. Whether accounts can be created here is
 * `registration_open` on GET /api/auth/lockout-policy, read once for the whole app by
 * src/auth/RegistrationProvider.jsx. Four states, each under the page's one level-1
 * heading:
 *
 * - No answer yet: a polite status saying the page is checking, and no form.
 * - Closed (`registration_open` is anything but the JSON boolean `true`): the closed
 *   notice in place of the form, its heading the page's heading, and no field or button.
 * - The read failed: the page says it could not find out, with a retry that asks again.
 *   It shows no form, and does not say accounts are closed, which it does not know.
 * - Open: the form, as FR-01 has it.
 *
 * Every state keeps "Already have an account? Sign in", the way forward for anyone who
 * cannot create one here. If a submit is answered 403 with `code` REGISTRATION_CLOSED_CODE,
 * the setting changed after the page was opened: the form gives way to the closed notice,
 * focus moves to its heading, and the links to this page go as well. The page compares
 * `code` alone; the server's sentence in `detail` is never read or shown. A 403 without that
 * code is shown as before, in the form's banner, in the API client's fixed words. Hiding the
 * form is usability only: the server refuses the route whatever the page shows (CLAUDE.md §6,
 * invariant 4).
 *
 * On success the user is sent to /login with a confirmation notice and the email
 * prefilled — "On success, the user is directed to the login page with a
 * confirmation message" — rather than being signed in directly: registration
 * starts no session (D-23), so login is the only path that establishes one.
 */
export default function Register() {
  useDocumentTitle('Register')
  const { user, loading, register } = useAuth()
  const { status: registration, check: checkRegistration, markClosed } = useRegistration()
  const navigate = useNavigate()
  const headingRef = useRef(null)
  const [values, setValues] = useState(EMPTY_VALUES)
  const [serverErrors, setServerErrors] = useState({})
  const [touched, setTouched] = useState({})
  const [formError, setFormError] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  // Raised when the control that had focus goes with the state it belonged to: the form's
  // button when a submit finds accounts closed, the retry when it asks again. Focus then
  // starts again at the heading, with the new state under it.
  const [headingFocus, setHeadingFocus] = useState(0)

  useEffect(() => {
    if (headingFocus > 0) headingRef.current?.focus()
  }, [headingFocus])

  if (!loading && user) return <Navigate to="/" replace />

  const clientErrors = validateRegistration(values)
  const canSubmit = Object.keys(clientErrors).length === 0

  // What the user actually sees under each field. A client-side message appears
  // only once the field has been left, so a form nobody has touched is not
  // covered in red; the password's own feedback is the requirements panel, which
  // is always visible, so its client message is not repeated underneath.
  const fieldErrors = { ...serverErrors }
  for (const [field, message] of Object.entries(clientErrors)) {
    if (field !== 'password' && touched[field]) fieldErrors[field] = message
  }

  function handleChange(event) {
    const { name, value } = event.target
    setValues((current) => ({ ...current, [name]: value }))
    // A server message is about the value that was submitted; editing it clears it.
    setServerErrors((current) => {
      if (!(name in current)) return current
      const next = { ...current }
      delete next[name]
      return next
    })
  }

  function handleBlur(event) {
    const { name } = event.target
    setTouched((current) => (current[name] ? current : { ...current, [name]: true }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setFormError(null)
    if (!canSubmit) {
      // Unreachable from the button, which is disabled, but a form can also be
      // submitted with Enter from a field.
      setTouched({ name: true, email: true, password: true, confirmPassword: true })
      return
    }

    setSubmitting(true)
    try {
      await register({
        name: values.name.trim(),
        email: values.email.trim(),
        password: values.password,
      })
      navigate('/login', { replace: true, state: { reason: 'registered', email: values.email.trim() } })
    } catch (error) {
      if (error instanceof ApiError && error.status === 403 && error.code === REGISTRATION_CLOSED_CODE) {
        // CR-07: the server stopped taking new accounts after this page was opened. The
        // page's own notice replaces the form, and what was typed goes with it, since
        // nothing will send it now.
        setValues(EMPTY_VALUES)
        setServerErrors({})
        setTouched({})
        setFormError(null)
        markClosed()
        setHeadingFocus((count) => count + 1)
        return
      }
      // FR-01: "an inline error message appears under the relevant field". A 409
      // is by definition the duplicate address, so it goes under the email field
      // instead of into the banner above the form.
      const extracted = extractFieldErrors(error, FIELDS, { conflictField: 'email' })
      setServerErrors(extracted.fieldErrors)
      setFormError(extracted.formError)
      if (extracted.fieldErrors.email) setTouched((current) => ({ ...current, email: true }))
    } finally {
      setSubmitting(false)
    }
  }

  // The failed state's retry asks again. Its button goes while the answer is awaited.
  function handleRetry() {
    setHeadingFocus((count) => count + 1)
    checkRegistration()
  }

  let heading = 'Create an account'
  let content
  if (registration === REGISTRATION.open) {
    content = (
      <>
        <p>New accounts start with the Applicant role. An Administrator can change it later.</p>
        <RegisterForm
          values={values}
          fieldErrors={fieldErrors}
          formError={formError}
          canSubmit={canSubmit}
          submitting={submitting}
          onChange={handleChange}
          onBlur={handleBlur}
          onSubmit={handleSubmit}
        />
      </>
    )
  } else if (registration === REGISTRATION.closed) {
    // Real text under the page's heading, in the main landmark the shell renders pages into.
    heading = TEXT.registrationClosedHeading
    content = <p>{TEXT.registrationClosedBody}</p>
  } else if (registration === REGISTRATION.failed) {
    content = (
      <>
        <Notice variant="error" title={TEXT.registrationCheckFailedTitle}>
          {TEXT.registrationCheckFailed}
        </Notice>
        <div className="auth-form__actions">
          <Button variant="secondary" onClick={handleRetry}>
            {TEXT.registrationCheckRetry}
          </Button>
        </div>
      </>
    )
  } else {
    content = <p role="status">{TEXT.registrationChecking}</p>
  }

  return (
    <div className="auth-page">
      {/* tabIndex -1: focus is moved here when the control that held it goes, and the
          heading never joins the tab order. */}
      <h1 ref={headingRef} tabIndex={-1}>
        {heading}
      </h1>
      {content}
      <p className="auth-page__alt">
        Already have an account? <Link to="/login">Sign in</Link>
      </p>
    </div>
  )
}
