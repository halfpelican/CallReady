/**
 * CR-01 / CR-08 (S7-1c): Application detail page (/applications/:applicationId)
 * and supporting unit helpers (phone error extraction, URL safety, PATCH diffing,
 * and status-event ordering).
 *
 * Uses synthetic ACMA / example.com test data only and exercises the full App
 * shell against `serveApi`.
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { useLayoutEffect } from 'react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { ApiError } from '../src/api/client.js'
import App from '../src/App.jsx'
import {
  APPLICATION_STATUS_VALUES,
  DEFAULT_CONTACT_NAME,
  MAXIMUM_PHONE_NUMBERS_PER_CONTACT,
  ROLES,
  TEXT,
  VALIDATION,
} from '../src/constants.js'
import {
  diffApplicationFields,
  diffContactFields,
  extractPhoneNumberErrors,
  isSafeHttpUrl,
  phoneRowsChanged,
  sortStatusEvents,
} from '../src/utils/applications.js'
import { formatDate } from '../src/utils/dates.js'
import { heldResponse, REGISTRATION_CLOSED_POLICY, serveApi } from './fakeApi.js'

const NOT_SIGNED_IN = { status: 401, body: { detail: 'Authentication credentials were not provided.' } }

const EMPLOYEE = {
  id: 'user-employee',
  name: 'Erin Employee',
  email: 'erin@example.com',
  role: ROLES.employee,
  created_at: '2026-09-12T10:00:00+10:00',
}

const ADMINISTRATOR = {
  id: 'user-administrator',
  name: 'Ada Administrator',
  email: 'ada@example.com',
  role: ROLES.administrator,
  created_at: '2026-09-12T10:00:00+10:00',
}

function makeContact(overrides = {}) {
  return {
    contact_id: 'contact-1',
    name: 'Pat Placeholder',
    organisation: 'Example Talent Partners',
    role: 'Recruiter',
    email: 'pat.placeholder@example.com',
    phone_numbers: [
      {
        phone_number_id: 'phone-1',
        e164: '+61491570156',
        label: 'Mobile',
        valid: true,
      },
    ],
    ...overrides,
  }
}

function makeDetail(overrides = {}) {
  return {
    application_id: 'app-1',
    role_title: 'Graduate Data Analyst',
    employer: 'Example Logistics Pty Ltd',
    role_type: 'Graduate',
    source: 'Seek',
    source_url: 'https://jobs.example.com/1',
    status: 'Draft',
    applied_on: '2026-11-20',
    closes_on: '2026-12-15',
    next_step: 'Prepare screening notes.',
    next_step_due: '2026-12-05',
    resume_version_label: 'Data v2',
    notes: 'Line one\nLine two',
    created_at: '2026-11-20T09:15:00+11:00',
    updated_at: '2026-11-21T14:02:11+11:00',
    status_events: [
      {
        status_event_id: 'event-1',
        sequence: 1,
        from_status: '',
        to_status: 'Draft',
        changed_at: '2026-11-20T09:15:00+11:00',
      },
    ],
    contacts: [makeContact()],
    documents: [],
    meetings: [],
    ...overrides,
  }
}

const LOCATION = { current: null }

function LocationProbe() {
  const location = useLocation()
  useLayoutEffect(() => {
    LOCATION.current = location
  })
  return null
}

function renderDetail(initialEntry = '/applications/app-1') {
  LOCATION.current = null
  render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <App />
      <LocationProbe />
    </MemoryRouter>,
  )
}

function api400(details) {
  return new ApiError(400, 'Please check what you entered.', details)
}

describe('CR-08 / S7-1c: application detail helpers', () => {
  it('extractPhoneNumberErrors handles all three contract shapes and ignores non-400 errors', () => {
    expect(
      extractPhoneNumberErrors(api400({ phone_numbers: ['This field may not be null.'] })),
    ).toEqual({
      groupError: 'This field may not be null.',
      rowErrors: {},
      hasErrors: true,
    })

    expect(
      extractPhoneNumberErrors(
        api400({ phone_numbers: { non_field_errors: ['Ensure this field has no more than 10 elements.'] } }),
      ),
    ).toEqual({
      groupError: 'Ensure this field has no more than 10 elements.',
      rowErrors: {},
      hasErrors: true,
    })

    expect(
      extractPhoneNumberErrors(
        api400({
          phone_numbers: {
            '0': { number: ['Enter a valid phone number.'] },
            '1': { label: ['Ensure this field has no more than 255 characters.'] },
          },
        }),
      ),
    ).toEqual({
      groupError: null,
      rowErrors: {
        0: { number: 'Enter a valid phone number.' },
        1: { label: 'Ensure this field has no more than 255 characters.' },
      },
      hasErrors: true,
    })

    expect(
      extractPhoneNumberErrors(
        new ApiError(409, 'Conflict', { phone_numbers: ['Ignored'] }),
      ),
    ).toEqual({ groupError: null, rowErrors: {}, hasErrors: false })
    expect(extractPhoneNumberErrors(new Error('network'))).toEqual({
      groupError: null,
      rowErrors: {},
      hasErrors: false,
    })
  })

  it('isSafeHttpUrl allows http and https URLs only', () => {
    expect(isSafeHttpUrl('https://jobs.example.com/1')).toBe(true)
    expect(isSafeHttpUrl(' http://jobs.example.com ')).toBe(true)
    expect(isSafeHttpUrl('ftp://files.example.com/job.pdf')).toBe(false)
    expect(isSafeHttpUrl('ftps://files.example.com/job.pdf')).toBe(false)
    expect(isSafeHttpUrl('javascript:alert(1)')).toBe(false)
    expect(isSafeHttpUrl('data:text/html,<script>1</script>')).toBe(false)
    expect(isSafeHttpUrl('/relative/path')).toBe(false)
    expect(isSafeHttpUrl('')).toBe(false)
  })

  it('diffApplicationFields applies createApplication trimming before comparing and clears fields properly', () => {
    const loaded = makeDetail({ applied_on: null, role_type: 'Graduate' })
    expect(
      diffApplicationFields(loaded, {
        ...loaded,
        role_title: '  Graduate Data Analyst  ',
        employer: ' Example Logistics Pty Ltd ',
        source_url: ' https://jobs.example.com/1 ',
        applied_on: '',
      }),
    ).toEqual({})

    expect(
      diffApplicationFields(loaded, {
        ...loaded,
        role_title: '  Senior Data Analyst ',
        role_type: '   ',
        closes_on: '',
        status: 'Offer',
      }),
    ).toEqual({
      role_title: 'Senior Data Analyst',
      role_type: '',
      closes_on: null,
    })
  })

  it('phoneRowsChanged and diffContactFields omit phone_numbers when edits are reverted', () => {
    const contact = makeContact()
    expect(phoneRowsChanged(contact.phone_numbers, [{ number: ' +61491570156 ', label: 'Mobile' }])).toBe(false)
    expect(
      diffContactFields(
        contact,
        { name: 'Pat Placeholder', organisation: 'Example Talent Partners', role: 'Lead Recruiter', email: contact.email },
        [{ number: '+61491570156', label: 'Mobile' }],
      ),
    ).toEqual({ role: 'Lead Recruiter' })

    expect(
      diffContactFields(
        contact,
        contact,
        [{ number: '', label: '' }, { number: '+61491570156', label: 'Mobile' }],
      ),
    ).toEqual({
      phone_numbers: [
        { number: '', label: '' },
        { number: '+61491570156', label: 'Mobile' },
      ],
    })
  })

  it('sortStatusEvents sorts strictly by sequence ascending regardless of changed_at timestamps', () => {
    const ordered = sortStatusEvents([
      { status_event_id: 'e2', sequence: 2, from_status: 'Draft', to_status: 'Applied', changed_at: '2026-11-19T10:00:00+11:00' },
      { status_event_id: 'e3', sequence: 3, from_status: 'Applied', to_status: 'Contacted', changed_at: '2026-11-20T09:15:00+11:00' },
      { status_event_id: 'e1', sequence: 1, from_status: '', to_status: 'Draft', changed_at: '2026-11-20T09:15:00+11:00' },
    ])
    expect(ordered.map((item) => item.status_event_id)).toEqual(['e1', 'e2', 'e3'])
  })
})

describe('CR-08 / S7-1c: /applications/:applicationId', () => {
  describe('access, states and back navigation', () => {
    it('redirects signed-out visitors to /login', async () => {
      serveApi({ 'GET /api/auth/me': NOT_SIGNED_IN, ...REGISTRATION_CLOSED_POLICY })
      renderDetail('/applications/app-1')
      await waitFor(() => expect(LOCATION.current?.pathname).toBe('/login'))
    })

    it.each([EMPLOYEE, ADMINISTRATOR])(
      'lets a signed-in $role view the detail page including linked documents and meetings',
      async (user) => {
        const detail = makeDetail({
          documents: [
            {
              document_id: 'doc-secret',
              title: 'Synthetic Job Ad Document',
              file_type: 'pdf',
              status: 'Indexed',
              kind: 'job_ad',
              linked_at: '2026-11-20T09:18:02+11:00',
            },
          ],
          meetings: [
            {
              meeting_id: 'mtg-secret',
              title: 'Synthetic Recruiter Call',
              meeting_date: '2026-11-25',
              linked_at: '2026-11-25T16:40:00+11:00',
            },
          ],
        })
        serveApi({
          'GET /api/auth/me': { body: user },
          'GET /api/applications/app-1': { body: detail },
        })
        renderDetail('/applications/app-1')

        expect(
          await screen.findByRole('heading', { level: 1, name: 'Graduate Data Analyst' }),
        ).toBeTruthy()
        await waitFor(() => expect(document.title).toBe('Graduate Data Analyst - CallReady'))
        expect(screen.getByRole('link', { name: 'Synthetic Job Ad Document' }).getAttribute('href')).toBe(
          '/documents/doc-secret',
        )
        expect(screen.getByRole('link', { name: 'Synthetic Recruiter Call' }).getAttribute('href')).toBe(
          '/meetings/mtg-secret',
        )
      },
    )

    it('shows loading, retries on 500, and shows NotPermitted on 403', async () => {
      const held = heldResponse()
      let calls = 0
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': () => {
          calls += 1
          if (calls === 1) return held.route()
          if (calls === 2) return { status: 500, body: { detail: 'Internal SQL error' } }
          return { body: makeDetail() }
        },
      })
      renderDetail('/applications/app-1')

      expect(await screen.findByText(TEXT.loadingApplication)).toBeTruthy()
      held.release({ status: 500, body: { detail: 'Internal SQL error' } })

      expect(await screen.findByText(TEXT.applicationLoadFailed)).toBeTruthy()
      expect(document.body.textContent).not.toContain('Internal SQL error')
      fireEvent.click(screen.getByRole('button', { name: TEXT.uploadRetry }))
      await screen.findByText(TEXT.applicationLoadFailed)
      fireEvent.click(screen.getByRole('button', { name: TEXT.uploadRetry }))

      expect(
        await screen.findByRole('heading', { level: 1, name: 'Graduate Data Analyst' }),
      ).toBeTruthy()

      cleanup()
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-2': { status: 403, body: { detail: 'Forbidden.' } },
      })
      renderDetail('/applications/app-2')
      expect(await screen.findByText(TEXT.notPermittedTitle)).toBeTruthy()
    })

    it('renders the identical Not found screen for a missing id and someone else’s application', async () => {
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/missing-id': { status: 404, body: { detail: 'Not found.' } },
        'GET /api/applications/other-owners-id': { status: 404, body: { detail: 'No Application matches the given query.' } },
      })

      renderDetail('/applications/missing-id')
      expect(await screen.findByText(TEXT.applicationNotFoundTitle)).toBeTruthy()
      const firstBody = screen.getByRole('main').textContent
      expect(firstBody).toContain(TEXT.applicationNotFound)
      expect(screen.queryByRole('button', { name: TEXT.uploadRetry })).toBeNull()
      expect(screen.getByRole('link', { name: TEXT.applicationBackToList }).getAttribute('href')).toBe('/applications')

      cleanup()
      renderDetail('/applications/other-owners-id')
      expect(await screen.findByText(TEXT.applicationNotFoundTitle)).toBeTruthy()
      const secondMain = screen.getByRole('main')
      expect(secondMain.textContent).toBe(firstBody)
    })

    it('preserves valid query-string state in Back to applications and drops unsafe state', async () => {
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: makeDetail() },
      })

      renderDetail({ pathname: '/applications/app-1', state: { from: '?status=live&q=rail' } })
      const safeBack = await screen.findByRole('link', { name: TEXT.applicationBackToList })
      expect(safeBack.getAttribute('href')).toBe('/applications?status=live&q=rail')

      cleanup()
      renderDetail({ pathname: '/applications/app-1', state: { from: 'https://evil.example/phish' } })
      const unsafeBack = await screen.findByRole('link', { name: TEXT.applicationBackToList })
      expect(unsafeBack.getAttribute('href')).toBe('/applications')
    })

    it('links http/https source_url values safely and keeps ftp, ftps and untrusted HTML as plain text', async () => {
      const detail = makeDetail({
        role_title: '<img src=x onerror=alert(1)> Role',
        notes: '<script>alert(1)</script> Notes',
        source_url: 'ftp://files.example.com/job.pdf',
      })
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: detail },
        'GET /api/applications/app-2': { body: makeDetail({ application_id: 'app-2', source_url: 'https://jobs.example.com/1' }) },
        'GET /api/applications/app-3': { body: makeDetail({ application_id: 'app-3', source_url: 'ftps://files.example.com/job.pdf' }) },
      })

      renderDetail('/applications/app-1')
      await screen.findByRole('heading', { level: 1, name: '<img src=x onerror=alert(1)> Role' })
      expect(document.querySelector('img')).toBeNull()
      expect(document.querySelector('script')).toBeNull()
      expect(screen.getByText('ftp://files.example.com/job.pdf')).toBeTruthy()
      expect(screen.queryByRole('link', { name: 'ftp://files.example.com/job.pdf' })).toBeNull()

      cleanup()
      renderDetail('/applications/app-3')
      await screen.findByText('ftps://files.example.com/job.pdf')
      expect(screen.queryByRole('link', { name: 'ftps://files.example.com/job.pdf' })).toBeNull()

      cleanup()
      renderDetail('/applications/app-2')
      const safeLink = await screen.findByRole('link', { name: 'https://jobs.example.com/1' })
      expect(safeLink.getAttribute('target')).toBe('_blank')
      expect(safeLink.getAttribute('rel')).toBe('noopener noreferrer')
    })
  })

  describe('details read view, inline edit and PATCH refusals', () => {
    function readViewDd(termLabel) {
      return screen.getByText(termLabel, { selector: 'dt' }).parentElement.querySelector('dd')
    }

    it('renders all populated read-view fields accurately and displays dashes for blank optional fields', async () => {
      const populated = makeDetail({
        status: 'Interview',
        source: 'uni',
        notes: 'Line one\n<b>Line two</b>',
      })
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: populated },
      })

      renderDetail('/applications/app-1')
      await screen.findByRole('heading', { level: 1, name: 'Graduate Data Analyst' })

      const headerPill = document.querySelector('.application-detail__header-meta .application-status')
      expect(headerPill?.textContent).toBe('Interview')
      expect(readViewDd(TEXT.applicationFieldEmployer).textContent).toBe('Example Logistics Pty Ltd')
      expect(readViewDd(TEXT.applicationFieldRoleType).textContent).toBe('Graduate')
      expect(readViewDd(TEXT.applicationFieldSource).textContent).toBe(TEXT.applicationSourceLabels.uni)

      const appliedDd = readViewDd(TEXT.applicationFieldAppliedOn)
      expect(appliedDd.querySelector('time')?.getAttribute('dateTime')).toBe('2026-11-20')
      expect(appliedDd.textContent).toBe(formatDate('2026-11-20'))

      const closesDd = readViewDd(TEXT.applicationFieldClosesOn)
      expect(closesDd.querySelector('time')?.getAttribute('dateTime')).toBe('2026-12-15')
      expect(closesDd.textContent).toBe(formatDate('2026-12-15'))

      const dueDd = readViewDd(TEXT.applicationFieldNextStepDue)
      expect(dueDd.querySelector('time')?.getAttribute('dateTime')).toBe('2026-12-05')
      expect(dueDd.textContent).toBe(formatDate('2026-12-05'))

      expect(readViewDd(TEXT.applicationFieldNextStep).textContent).toBe('Prepare screening notes.')
      expect(readViewDd(TEXT.applicationFieldResumeVersion).textContent).toBe('Data v2')

      const notesDd = readViewDd(TEXT.applicationFieldNotes)
      expect(notesDd.textContent).toBe('Line one\n<b>Line two</b>')
      expect(notesDd.querySelector('b')).toBeNull()

      cleanup()
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-2': {
          body: makeDetail({
            application_id: 'app-2',
            role_type: '',
            source: '',
            source_url: '',
            applied_on: null,
            closes_on: null,
            next_step: '',
            next_step_due: null,
            resume_version_label: '',
            notes: '',
          }),
        },
      })

      renderDetail('/applications/app-2')
      await screen.findByRole('heading', { level: 1, name: 'Graduate Data Analyst' })

      for (const blankLabel of [
        TEXT.applicationFieldRoleType,
        TEXT.applicationFieldSource,
        TEXT.applicationFieldSourceUrl,
        TEXT.applicationFieldAppliedOn,
        TEXT.applicationFieldClosesOn,
        TEXT.applicationFieldNextStep,
        TEXT.applicationFieldNextStepDue,
        TEXT.applicationFieldResumeVersion,
        TEXT.applicationFieldNotes,
      ]) {
        expect(readViewDd(blankLabel).textContent).toBe('—')
      }
    })

    it('starts as a read view, toggles Edit details / Cancel cleanly, ignores whitespace-only edits, and PATCHes only changed fields without status', async () => {
      const loaded = makeDetail()
      let current = loaded
      const answered = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': () => ({ body: current }),
        'PATCH /api/applications/app-1': () => {
          const body = answered.at(-1).body
          current = { ...current, ...body, updated_at: '2026-12-01T11:00:00+11:00' }
          return { body: current }
        },
      })
      renderDetail('/applications/app-1')
      await screen.findByRole('heading', { level: 1, name: 'Graduate Data Analyst' })

      expect(screen.queryByLabelText(TEXT.applicationRoleTitleLabel)).toBeNull()
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationEditOpen }))

      const roleInput = await screen.findByLabelText(TEXT.applicationRoleTitleLabel)
      await waitFor(() => expect(document.activeElement).toBe(roleInput))
      const form = roleInput.closest('form')
      expect(within(form).queryByLabelText(/^Status/)).toBeNull()

      // Cancel discards unsaved edits and restores focus to Edit details.
      fireEvent.change(roleInput, { target: { value: 'Temporary Title' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationEditCancel }))
      expect(screen.queryByLabelText(TEXT.applicationRoleTitleLabel)).toBeNull()
      await waitFor(() =>
        expect(document.activeElement).toBe(screen.getByRole('button', { name: TEXT.applicationEditOpen })),
      )
      expect(answered.filter((call) => call.method === 'PATCH')).toHaveLength(0)

      // Whitespace-only edits (matching createApplication trimming) send zero PATCH requests.
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationEditOpen }))
      const activeForm = (await screen.findByLabelText(TEXT.applicationRoleTitleLabel)).closest('form')
      fireEvent.change(within(activeForm).getByLabelText(TEXT.applicationRoleTitleLabel), {
        target: { value: '  Graduate Data Analyst  ' },
      })
      fireEvent.change(within(activeForm).getByLabelText(TEXT.applicationEmployerLabel), {
        target: { value: '  Example Logistics Pty Ltd  ' },
      })
      fireEvent.click(within(activeForm).getByRole('button', { name: TEXT.applicationSave }))
      expect(await screen.findByText(TEXT.applicationUnchanged)).toBeTruthy()
      expect(answered.filter((call) => call.method === 'PATCH')).toHaveLength(0)

      // Real edit sends ONLY changed fields, clears text with "", clears date with null.
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationEditOpen }))
      const editForm = (await screen.findByLabelText(TEXT.applicationRoleTitleLabel)).closest('form')
      fireEvent.change(within(editForm).getByLabelText(TEXT.applicationRoleTitleLabel), {
        target: { value: '  Lead Data Analyst  ' },
      })
      fireEvent.change(within(editForm).getByLabelText(TEXT.applicationRoleTypeLabel), {
        target: { value: '   ' },
      })
      fireEvent.change(within(editForm).getByLabelText(TEXT.applicationAppliedOnLabel), {
        target: { value: '' },
      })
      fireEvent.click(within(editForm).getByRole('button', { name: TEXT.applicationSave }))

      expect(await screen.findByText(TEXT.applicationSaved)).toBeTruthy()
      expect(screen.getByRole('heading', { level: 1, name: 'Lead Data Analyst' })).toBeTruthy()

      const patches = answered.filter((call) => call.method === 'PATCH')
      expect(patches).toHaveLength(1)
      expect(patches[0].body).toEqual({
        role_title: 'Lead Data Analyst',
        role_type: '',
        applied_on: null,
      })
      expect('status' in patches[0].body).toBe(false)
      expect('employer' in patches[0].body).toBe(false)
    })

    it('handles every PATCH refusal (400 fields, use_status_route, non-field, 404, 429, 403, 500, 401) and double-submit guard cleanly', async () => {
      const held = heldResponse()
      let patchReply = held.route
      const answered = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: makeDetail() },
        'PATCH /api/applications/app-1': () => patchReply(),
        // Signed out by the 401 at the end, the page asks the policy once (CR-07).
        ...REGISTRATION_CLOSED_POLICY,
      })
      renderDetail('/applications/app-1')
      fireEvent.click(await screen.findByRole('button', { name: TEXT.applicationEditOpen }))
      const form = (await screen.findByLabelText(TEXT.applicationRoleTitleLabel)).closest('form')

      // Client validation first.
      fireEvent.change(within(form).getByLabelText(TEXT.applicationRoleTitleLabel), { target: { value: '   ' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSave }))
      expect(await screen.findByText(VALIDATION.applicationRoleTitleRequired)).toBeTruthy()
      expect(answered.filter((c) => c.method === 'PATCH')).toHaveLength(0)

      // Double-submit guard while PATCH is in flight.
      fireEvent.change(within(form).getByLabelText(TEXT.applicationRoleTitleLabel), { target: { value: 'Data Engineer' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSave }))
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSaving }))
      expect(answered.filter((c) => c.method === 'PATCH')).toHaveLength(1)

      held.release({ status: 400, body: { source_url: ['Enter a valid URL.'] } })
      expect(await screen.findByText('Enter a valid URL.')).toBeTruthy()
      expect(within(form).getByLabelText(TEXT.applicationRoleTitleLabel).value).toBe('Data Engineer')

      // 400 use_status_route shows safe mapped copy, never raw detail.
      patchReply = () => ({ status: 400, body: { detail: 'RAW status error', code: 'use_status_route' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSave }))
      expect(await screen.findByText(TEXT.applicationUseStatusRoute)).toBeTruthy()
      expect(document.body.textContent).not.toContain('RAW status error')

      // 400 non-field hides raw detail.
      patchReply = () => ({ status: 400, body: { non_field_errors: ['Send at least one field to change.'] } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSave }))
      expect(await screen.findByText(TEXT.applicationSaveRejected)).toBeTruthy()

      // 429 throttle.
      patchReply = () => ({
        status: 429,
        headers: { 'Retry-After': '45' },
        body: { detail: 'Request was throttled. Expected available in 45 seconds.' },
      })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSave }))
      expect(await screen.findByText(TEXT.applicationRateLimited('in 45 seconds'))).toBeTruthy()
      expect(document.body.textContent).not.toContain('Request was throttled')
      expect(within(form).getByLabelText(TEXT.applicationRoleTitleLabel).value).toBe('Data Engineer')

      // 404.
      patchReply = () => ({ status: 404, body: { detail: 'Not found.' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSave }))
      expect(await screen.findByText(TEXT.applicationNotFound)).toBeTruthy()

      // 403 and 500 hide raw body.
      patchReply = () => ({ status: 403, body: { detail: 'CSRF verification failed' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSave }))
      expect(await screen.findByText('You do not have permission to do that.')).toBeTruthy()
      expect(document.body.textContent).not.toContain('CSRF verification')

      patchReply = () => ({ status: 500, body: { detail: 'DB crash' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSave }))
      expect(await screen.findByText('Something went wrong. Please try again.')).toBeTruthy()
      expect(document.body.textContent).not.toContain('DB crash')

      // 401 expiry.
      patchReply = () => NOT_SIGNED_IN
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSave }))
      expect(await screen.findByText(TEXT.sessionExpired)).toBeTruthy()
      await waitFor(() => expect(LOCATION.current.pathname).toBe('/login'))
    })
  })

  describe('status transitions, Applied boundary and sequence-ordered history', () => {
    it('keeps Applied selectable, sends zero requests when status is unchanged, and orders history by sequence', async () => {
      const detail = makeDetail({
        status: 'Draft',
        status_events: [
          {
            status_event_id: 'e2',
            sequence: 2,
            from_status: 'Draft',
            to_status: 'Applied',
            // Intentionally earlier timestamp than sequence 1 to prove sequence decides order.
            changed_at: '2026-11-18T10:00:00+11:00',
          },
          {
            status_event_id: 'e1',
            sequence: 1,
            from_status: '',
            to_status: 'Draft',
            changed_at: '2026-11-20T09:15:00+11:00',
          },
        ],
      })

      let current = detail
      const answered = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': () => ({ body: current }),
        'POST /api/applications/app-1/status': () => {
          const body = answered.at(-1).body
          current = {
            ...current,
            status: body.status,
            status_events: [
              ...current.status_events,
              {
                status_event_id: 'e3',
                sequence: 3,
                from_status: current.status,
                to_status: body.status,
                changed_at: '2026-11-20T09:15:00+11:00',
              },
            ],
          }
          return { body: current }
        },
      })
      renderDetail('/applications/app-1')

      const select = await screen.findByRole('combobox', { name: TEXT.applicationStatusLabel })
      expect([...select.options].map((option) => option.value)).toEqual(APPLICATION_STATUS_VALUES)

      const headerPill = () => document.querySelector('.application-detail__header-meta .application-status')
      expect(headerPill()?.textContent).toBe('Draft')

      // History starts strictly in sequence order (e1 then e2).
      const historyList = screen.getByRole('list', { name: TEXT.applicationHistoryHeading })
      expect(within(historyList).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
        `${TEXT.applicationHistoryCreated('Draft')}${formatDate('2026-11-20T09:15:00+11:00')}`,
        `${TEXT.applicationHistoryChanged('Draft', 'Applied')}${formatDate('2026-11-18T10:00:00+11:00')}`,
      ])

      // Submitting unchanged status sends zero POST requests (change f).
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationStatusSubmit }))
      expect(await screen.findByText(TEXT.applicationStatusUnchanged('Draft'))).toBeTruthy()
      expect(answered.filter((c) => c.method === 'POST')).toHaveLength(0)

      // Choosing another status posts to /status and updates state, header pill, history and focus.
      fireEvent.change(select, { target: { value: 'Contacted' } })
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationStatusSubmit }))
      expect(await screen.findByText(TEXT.applicationStatusUpdated('Contacted'))).toBeTruthy()
      expect(headerPill()?.textContent).toBe('Contacted')
      expect(within(historyList).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
        `${TEXT.applicationHistoryCreated('Draft')}${formatDate('2026-11-20T09:15:00+11:00')}`,
        `${TEXT.applicationHistoryChanged('Draft', 'Applied')}${formatDate('2026-11-18T10:00:00+11:00')}`,
        `${TEXT.applicationHistoryChanged('Draft', 'Contacted')}${formatDate('2026-11-20T09:15:00+11:00')}`,
      ])
      const statusNotice = screen
        .getByText(TEXT.applicationStatusUpdated('Contacted'))
        .closest('.applications-form__summary')
      await waitFor(() => expect(document.activeElement).toBe(statusNotice))
      const posts = answered.filter((c) => c.method === 'POST' && c.path === '/api/applications/app-1/status')
      expect(posts).toHaveLength(1)
      expect(posts[0].body).toEqual({ status: 'Contacted' })
    })

    it('handles job_ad_required, too_many_status_changes, 400, 404 and 429 status refusals without raw details', async () => {
      let statusReply = () => ({
        status: 409,
        body: { detail: 'RAW backend job ad detail.', code: 'job_ad_required' },
      })
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: makeDetail({ status: 'Draft' }) },
        'POST /api/applications/app-1/status': () => statusReply(),
      })
      renderDetail('/applications/app-1')

      const select = await screen.findByRole('combobox', { name: TEXT.applicationStatusLabel })
      fireEvent.change(select, { target: { value: 'Applied' } })
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationStatusSubmit }))
      expect(await screen.findByText(TEXT.applicationStatusJobAdRequired)).toBeTruthy()
      expect(document.body.textContent).not.toContain('RAW backend job ad detail.')

      statusReply = () => ({
        status: 409,
        body: { detail: '200 limit hit.', code: 'too_many_status_changes' },
      })
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationStatusSubmit }))
      expect(await screen.findByText(TEXT.applicationStatusAtLimit)).toBeTruthy()
      expect(document.body.textContent).not.toContain('200 limit hit.')

      statusReply = () => ({ status: 400, body: { status: ['“Invalid” is not a valid choice.'] } })
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationStatusSubmit }))
      expect(await screen.findByText('“Invalid” is not a valid choice.')).toBeTruthy()

      statusReply = () => ({
        status: 429,
        headers: { 'Retry-After': '15' },
        body: { detail: 'Request was throttled. Expected available in 15 seconds.' },
      })
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationStatusSubmit }))
      expect(await screen.findByText(TEXT.applicationStatusRateLimited('in 15 seconds'))).toBeTruthy()
      expect(document.body.textContent).not.toContain('Request was throttled')

      statusReply = () => ({ status: 404, body: { detail: 'Not found.' } })
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationStatusSubmit }))
      expect(await screen.findByText(TEXT.applicationNotFound)).toBeTruthy()
    })
  })

  describe('contacts and phone numbers CRUD and refusals', () => {
    it('renders server order, server default name, and shows invalid warning only beside valid: false numbers', async () => {
      const detail = makeDetail({
        contacts: [
          makeContact({
            contact_id: 'c-first',
            name: 'Zara Synthetic',
            organisation: 'Example Agency',
            role: 'Recruiter',
            email: 'zara@example.com',
            phone_numbers: [],
          }),
          makeContact({
            contact_id: 'c-1',
            name: DEFAULT_CONTACT_NAME,
            organisation: '',
            role: '',
            email: '',
            phone_numbers: [
              { phone_number_id: 'p-1', e164: '+61491570156', label: 'Primary', valid: true },
              { phone_number_id: 'p-2', e164: '+6137010', label: 'Short line', valid: false },
            ],
          }),
        ],
      })
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: detail },
      })
      renderDetail('/applications/app-1')

      expect(await screen.findByRole('heading', { level: 3, name: DEFAULT_CONTACT_NAME })).toBeTruthy()
      const contactsSection = screen
        .getByRole('heading', { level: 2, name: TEXT.applicationContactsHeading })
        .closest('section')
      expect(
        within(contactsSection)
          .getAllByRole('heading', { level: 3 })
          .map((heading) => heading.textContent),
      ).toEqual(['Zara Synthetic', DEFAULT_CONTACT_NAME])
      const validRow = screen.getByText('+61491570156').closest('li')
      const invalidRow = screen.getByText('+6137010').closest('li')
      expect(within(validRow).queryByText(TEXT.applicationPhoneInvalidWarning)).toBeNull()
      expect(within(invalidRow).getByText(TEXT.applicationPhoneInvalidWarning)).toBeTruthy()
    })

    it('sends all phone rows 1-to-1 including blank rows, highlights only row index 1 on a 3-row refusal, enforces the 10-row cap, and shows Shape 1/2/409 errors', async () => {
      let postReply = () => ({
        status: 400,
        body: {
          phone_numbers: {
            '1': { number: ['This field may not be blank.'] },
          },
        },
      })
      const answered = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: makeDetail({ contacts: [] }) },
        'POST /api/applications/app-1/contacts': () => postReply(),
      })
      renderDetail('/applications/app-1')

      expect(await screen.findByText(TEXT.applicationNoContacts)).toBeTruthy()
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationContactAddOpen }))

      const form = (await screen.findByLabelText(TEXT.applicationContactNameLabel)).closest('form')
      expect(within(form).getByText(TEXT.applicationContactNameHint)).toBeTruthy()

      // Add 3 phone rows: Row 1 has number, Row 2 stays blank, Row 3 has number (change b).
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationPhoneAdd }))
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationPhoneAdd }))
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationPhoneAdd }))

      fireEvent.change(within(form).getByLabelText(TEXT.applicationPhoneNumberRowLabel(1)), {
        target: { value: '0491 570 156' },
      })
      fireEvent.change(within(form).getByLabelText(TEXT.applicationPhoneNumberRowLabel(3)), {
        target: { value: '+61370102481' },
      })

      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationContactSubmit }))

      expect(await screen.findByText('This field may not be blank.')).toBeTruthy()
      const row1Input = within(form).getByLabelText(TEXT.applicationPhoneNumberRowLabel(1))
      const row2Input = within(form).getByLabelText(TEXT.applicationPhoneNumberRowLabel(2))
      const row3Input = within(form).getByLabelText(TEXT.applicationPhoneNumberRowLabel(3))
      expect(row1Input.getAttribute('aria-invalid')).not.toBe('true')
      expect(row2Input.getAttribute('aria-invalid')).toBe('true')
      expect(row3Input.getAttribute('aria-invalid')).not.toBe('true')
      expect(row2Input.closest('.field').textContent).toContain('This field may not be blank.')

      const firstPost = answered.filter((c) => c.method === 'POST')[0]
      expect(firstPost.body).toEqual({
        name: '',
        organisation: '',
        role: '',
        email: '',
        phone_numbers: [
          { number: '0491 570 156', label: '' },
          { number: '', label: '' },
          { number: '+61370102481', label: '' },
        ],
      })

      // Group error Shape 1 and Shape 2.
      postReply = () => ({ status: 400, body: { phone_numbers: ['This field may not be null.'] } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationContactSubmit }))
      expect(await screen.findByText('This field may not be null.')).toBeTruthy()

      postReply = () => ({
        status: 400,
        body: { phone_numbers: { non_field_errors: ['Ensure this field has no more than 10 elements.'] } },
      })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationContactSubmit }))
      expect(await screen.findByText('Ensure this field has no more than 10 elements.')).toBeTruthy()

      // 409 too_many_contacts.
      postReply = () => ({ status: 409, body: { detail: 'Limit of 50 hit.', code: 'too_many_contacts' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationContactSubmit }))
      expect(await screen.findByText(TEXT.applicationContactsAtLimit)).toBeTruthy()

      // Reaching MAXIMUM_PHONE_NUMBERS_PER_CONTACT (10) disables Add phone number and notes the limit.
      for (let i = 3; i < MAXIMUM_PHONE_NUMBERS_PER_CONTACT; i += 1) {
        fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationPhoneAdd }))
      }
      expect(within(form).getByRole('button', { name: TEXT.applicationPhoneAdd }).disabled).toBe(true)
      expect(within(form).getByText(TEXT.applicationPhoneLimitNote)).toBeTruthy()

      // Removing rows back down and submitting 201 shows server-returned default name and normalised E.164.
      for (let i = MAXIMUM_PHONE_NUMBERS_PER_CONTACT; i > 1; i -= 1) {
        fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationPhoneRemoveLabel(i) }))
      }
      postReply = () => ({
        status: 201,
        body: makeContact({
          contact_id: 'c-created',
          name: DEFAULT_CONTACT_NAME,
          phone_numbers: [{ phone_number_id: 'p-1', e164: '+61491570156', label: '', valid: true }],
        }),
      })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationContactSubmit }))

      expect(await screen.findByText(TEXT.applicationContactAdded)).toBeTruthy()
      expect(screen.getByRole('heading', { level: 3, name: DEFAULT_CONTACT_NAME })).toBeTruthy()
      expect(screen.getByText('+61491570156')).toBeTruthy()
    })

    it('edits a contact: omits phone_numbers when reverted (change d), sends whole replacement when changed, and deletes a contact via Dialog', async () => {
      let currentContact = makeContact()
      const answered = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': () => ({ body: makeDetail({ contacts: [currentContact] }) }),
        'PATCH /api/applications/app-1/contacts/contact-1': () => {
          const body = answered.at(-1).body
          currentContact = {
            ...currentContact,
            ...body,
            phone_numbers: body.phone_numbers
              ? body.phone_numbers.map((row, index) => ({
                  phone_number_id: `p-${index + 2}`,
                  e164: row.number,
                  label: row.label,
                  valid: true,
                }))
              : currentContact.phone_numbers,
          }
          return { body: currentContact }
        },
        'DELETE /api/applications/app-1/contacts/contact-1': { status: 204 },
      })
      renderDetail('/applications/app-1')

      fireEvent.click(await screen.findByRole('button', { name: TEXT.applicationContactEditLabel('Pat Placeholder') }))
      const form = (await screen.findByLabelText(TEXT.applicationContactRoleLabel)).closest('form')

      // Canceling Edit restores focus to the contact's Edit button.
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationEditCancel }))
      await waitFor(() =>
        expect(document.activeElement).toBe(
          screen.getByRole('button', { name: TEXT.applicationContactEditLabel('Pat Placeholder') }),
        ),
      )

      // Unchanged save sends zero PATCH requests.
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationContactEditLabel('Pat Placeholder') }))
      const unchangedForm = (await screen.findByLabelText(TEXT.applicationContactRoleLabel)).closest('form')
      fireEvent.click(within(unchangedForm).getByRole('button', { name: TEXT.applicationContactSave }))
      expect(await screen.findByText(TEXT.applicationContactUnchanged)).toBeTruthy()
      expect(answered.filter((c) => c.method === 'PATCH')).toHaveLength(0)

      // Edit phone row, add and remove a row, revert phone back to loaded value, and change role -> omits phone_numbers!
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationContactEditLabel('Pat Placeholder') }))
      const editForm = (await screen.findByLabelText(TEXT.applicationContactRoleLabel)).closest('form')
      fireEvent.change(within(editForm).getByLabelText(TEXT.applicationPhoneNumberRowLabel(1)), {
        target: { value: '+61491570157' },
      })
      fireEvent.click(within(editForm).getByRole('button', { name: TEXT.applicationPhoneAdd }))
      fireEvent.click(within(editForm).getByRole('button', { name: TEXT.applicationPhoneRemoveLabel(2) }))
      fireEvent.change(within(editForm).getByLabelText(TEXT.applicationPhoneNumberRowLabel(1)), {
        target: { value: '+61491570156' },
      })
      fireEvent.change(within(editForm).getByLabelText(TEXT.applicationContactRoleLabel), {
        target: { value: 'Talent Lead' },
      })
      fireEvent.click(within(editForm).getByRole('button', { name: TEXT.applicationContactSave }))

      expect(await screen.findByText(TEXT.applicationContactSaved)).toBeTruthy()
      const patches = answered.filter((c) => c.method === 'PATCH')
      expect(patches).toHaveLength(1)
      expect(patches[0].body).toEqual({ role: 'Talent Lead' })
      expect('phone_numbers' in patches[0].body).toBe(false)

      // Removing all phone numbers sends an empty phone_numbers replacement list [].
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationContactEditLabel('Pat Placeholder') }))
      const clearForm = (await screen.findByLabelText(TEXT.applicationContactRoleLabel)).closest('form')
      fireEvent.click(within(clearForm).getByRole('button', { name: TEXT.applicationPhoneRemoveLabel(1) }))
      fireEvent.click(within(clearForm).getByRole('button', { name: TEXT.applicationContactSave }))

      expect(await screen.findByText(TEXT.applicationContactSaved)).toBeTruthy()
      const allPatches = answered.filter((c) => c.method === 'PATCH')
      expect(allPatches).toHaveLength(2)
      expect(allPatches[1].body).toEqual({ phone_numbers: [] })

      // Delete contact confirmation and cancellation / confirmation.
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationContactDeleteLabel('Pat Placeholder') }))
      const dialog = await screen.findByRole('dialog')
      expect(within(dialog).getByText(TEXT.applicationContactDeleteBody)).toBeTruthy()
      fireEvent.click(within(dialog).getByRole('button', { name: TEXT.applicationDeleteCancel }))
      expect(screen.queryByRole('dialog')).toBeNull()
      expect(answered.filter((c) => c.method === 'DELETE')).toHaveLength(0)

      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationContactDeleteLabel('Pat Placeholder') }))
      const confirmDialog = await screen.findByRole('dialog')
      fireEvent.click(within(confirmDialog).getByRole('button', { name: TEXT.applicationContactDeleteConfirmLabel }))

      expect(await screen.findByText(TEXT.applicationContactDeleted('Pat Placeholder'))).toBeTruthy()
      expect(screen.getByText(TEXT.applicationNoContacts)).toBeTruthy()
    })

    it('shows row-indexed phone and email 400 errors, 429 rate-limit wording, and 404 back link on contact edit', async () => {
      const twoNumberContact = makeContact({
        phone_numbers: [
          { phone_number_id: 'phone-1', e164: '+61491570156', label: 'Mobile', valid: true },
          { phone_number_id: 'phone-2', e164: '+61370102481', label: 'Desk', valid: true },
        ],
      })
      let patchReply = () => ({
        status: 400,
        body: { phone_numbers: { '1': { number: ['Enter a valid phone number.'] } } },
      })
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: makeDetail({ contacts: [twoNumberContact] }) },
        'PATCH /api/applications/app-1/contacts/contact-1': () => patchReply(),
      })

      renderDetail({ pathname: '/applications/app-1', state: { from: '?status=live' } })
      fireEvent.click(await screen.findByRole('button', { name: TEXT.applicationContactEditLabel('Pat Placeholder') }))
      const form = (await screen.findByLabelText(TEXT.applicationContactEmailLabel)).closest('form')

      // Row index 1 error marks only the second phone row as invalid.
      const row1Input = within(form).getByLabelText(TEXT.applicationPhoneNumberRowLabel(1))
      const row2Input = within(form).getByLabelText(TEXT.applicationPhoneNumberRowLabel(2))
      fireEvent.change(row2Input, { target: { value: 'bad-number' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationContactSave }))

      expect(await screen.findByText('Enter a valid phone number.')).toBeTruthy()
      expect(row1Input.getAttribute('aria-invalid')).not.toBe('true')
      expect(row2Input.getAttribute('aria-invalid')).toBe('true')
      expect(row2Input.closest('.field').textContent).toContain('Enter a valid phone number.')

      // Email 400 error displays directly under the Email field.
      const emailInput = within(form).getByLabelText(TEXT.applicationContactEmailLabel)
      fireEvent.change(emailInput, { target: { value: 'not-an-email' } })
      patchReply = () => ({ status: 400, body: { email: ['Enter a valid email address.'] } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationContactSave }))

      expect(await screen.findByText('Enter a valid email address.')).toBeTruthy()
      expect(emailInput.getAttribute('aria-invalid')).toBe('true')
      expect(emailInput.closest('.field').textContent).toContain('Enter a valid email address.')

      // 429 uses contact-save copy and preserves entered fields.
      patchReply = () => ({
        status: 429,
        headers: { 'Retry-After': '30' },
        body: { detail: 'Request was throttled. Expected available in 30 seconds.' },
      })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationContactSave }))
      expect(await screen.findByText(TEXT.applicationContactSaveRateLimited('in 30 seconds'))).toBeTruthy()
      expect(document.body.textContent).not.toContain('Request was throttled')
      expect(emailInput.value).toBe('not-an-email')

      // 404 shows contact not-found message and scoped back link inside the form notice.
      patchReply = () => ({ status: 404, body: { detail: 'Not found.' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationContactSave }))
      expect(await within(form).findByText(TEXT.applicationContactNotFound)).toBeTruthy()
      expect(within(form).getByRole('link', { name: TEXT.applicationBackToList }).getAttribute('href')).toBe(
        '/applications?status=live',
      )
    })

    it('shows 429 rate-limit wording and 404 back link on contact delete', async () => {
      let deleteReply = () => ({
        status: 429,
        headers: { 'Retry-After': '60' },
        body: { detail: 'Request was throttled. Expected available in 60 seconds.' },
      })
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: makeDetail({ contacts: [makeContact()] }) },
        'DELETE /api/applications/app-1/contacts/contact-1': () => deleteReply(),
      })

      renderDetail({ pathname: '/applications/app-1', state: { from: '?status=live' } })
      fireEvent.click(await screen.findByRole('button', { name: TEXT.applicationContactDeleteLabel('Pat Placeholder') }))
      fireEvent.click(
        within(await screen.findByRole('dialog')).getByRole('button', {
          name: TEXT.applicationContactDeleteConfirmLabel,
        }),
      )

      expect(await screen.findByText(TEXT.applicationContactDeleteRateLimited('in 1 minute'))).toBeTruthy()
      expect(document.body.textContent).not.toContain('Request was throttled')
      expect(screen.getByRole('heading', { level: 3, name: 'Pat Placeholder' })).toBeTruthy()

      deleteReply = () => ({ status: 404, body: { detail: 'Not found.' } })
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationContactDeleteLabel('Pat Placeholder') }))
      fireEvent.click(
        within(await screen.findByRole('dialog')).getByRole('button', {
          name: TEXT.applicationContactDeleteConfirmLabel,
        }),
      )

      const notFoundText = await screen.findByText(TEXT.applicationContactNotFound)
      const noticeWrap = notFoundText.closest('.applications-form__summary')
      expect(within(noticeWrap).getByRole('link', { name: TEXT.applicationBackToList }).getAttribute('href')).toBe(
        '/applications?status=live',
      )
    })

    it('shows 429 rate-limit wording and preserves typed name on adding a contact', async () => {
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: makeDetail({ contacts: [] }) },
        'POST /api/applications/app-1/contacts': {
          status: 429,
          headers: { 'Retry-After': '20' },
          body: { detail: 'Request was throttled. Expected available in 20 seconds.' },
        },
      })

      renderDetail('/applications/app-1')
      fireEvent.click(await screen.findByRole('button', { name: TEXT.applicationContactAddOpen }))

      const nameInput = await screen.findByLabelText(TEXT.applicationContactNameLabel)
      const form = nameInput.closest('form')
      fireEvent.change(nameInput, { target: { value: 'Sam Synthetic' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationContactSubmit }))

      expect(await screen.findByText(TEXT.applicationContactSaveRateLimited('in 20 seconds'))).toBeTruthy()
      expect(document.body.textContent).not.toContain('Request was throttled')
      expect(within(form).getByLabelText(TEXT.applicationContactNameLabel).value).toBe('Sam Synthetic')
    })

    it('focuses the Name input when opening Add contact again after adding a contact', async () => {
      let currentDetail = makeDetail({ contacts: [] })
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': () => ({ body: currentDetail }),
        'POST /api/applications/app-1/contacts': () => {
          const created = makeContact({ contact_id: 'c-new', name: 'Pat Placeholder' })
          currentDetail = { ...currentDetail, contacts: [created] }
          return { status: 201, body: created }
        },
      })

      renderDetail('/applications/app-1')
      fireEvent.click(await screen.findByRole('button', { name: TEXT.applicationContactAddOpen }))

      const firstNameInput = await screen.findByLabelText(TEXT.applicationContactNameLabel)
      fireEvent.change(firstNameInput, { target: { value: 'Pat Placeholder' } })
      fireEvent.click(
        within(firstNameInput.closest('form')).getByRole('button', { name: TEXT.applicationContactSubmit }),
      )

      expect(await screen.findByText(TEXT.applicationContactAdded)).toBeTruthy()

      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationContactAddOpen }))
      const secondNameInput = await screen.findByLabelText(TEXT.applicationContactNameLabel)
      await waitFor(() => expect(document.activeElement).toBe(secondNameInput))
      expect(document.activeElement).not.toBe(
        screen.getByRole('heading', { level: 2, name: TEXT.applicationContactsHeading }),
      )
    })
  })

  describe('deleting the application', () => {
    it('cancels cleanly, guards double submit, navigates back with query string on 204 and announces deletion, and shows delete errors safely', async () => {
      const held = heldResponse()
      let deleteReply = held.route
      const answered = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: makeDetail() },
        'GET /api/applications': { body: [] },
        'DELETE /api/applications/app-1': () => deleteReply(),
      })

      renderDetail({ pathname: '/applications/app-1', state: { from: '?status=live' } })
      await screen.findByRole('heading', { level: 1, name: 'Graduate Data Analyst' })

      // Cancel sends zero requests.
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationDelete }))
      const cancelDialog = await screen.findByRole('dialog')
      expect(within(cancelDialog).getByText(TEXT.applicationDeleteBody)).toBeTruthy()
      fireEvent.click(within(cancelDialog).getByRole('button', { name: TEXT.applicationDeleteCancel }))
      expect(screen.queryByRole('dialog')).toBeNull()
      expect(answered.filter((c) => c.method === 'DELETE')).toHaveLength(0)

      // Error refusal (500) closes dialogue cleanly without navigating.
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationDelete }))
      const errDialog = await screen.findByRole('dialog')
      fireEvent.click(within(errDialog).getByRole('button', { name: TEXT.applicationDelete }))
      fireEvent.click(within(errDialog).getByRole('button', { name: TEXT.applicationDeleting }))
      expect(answered.filter((c) => c.method === 'DELETE')).toHaveLength(1)

      held.release({ status: 500, body: { detail: 'Foreign key dump' } })
      expect(await screen.findByText('Something went wrong. Please try again.')).toBeTruthy()
      expect(document.body.textContent).not.toContain('Foreign key dump')
      expect(LOCATION.current.pathname).toBe('/applications/app-1')

      // Confirmed 204 deletes and navigates with preserved query string + deletion notice.
      deleteReply = () => ({ status: 204 })
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationDelete }))
      const okDialog = await screen.findByRole('dialog')
      fireEvent.click(within(okDialog).getByRole('button', { name: TEXT.applicationDelete }))

      await waitFor(() => expect(LOCATION.current.pathname).toBe('/applications'))
      expect(LOCATION.current.search).toBe('?status=live')
      expect(await screen.findByText(TEXT.applicationsDeleted('Graduate Data Analyst'))).toBeTruthy()
      await waitFor(() =>
        expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1, name: TEXT.applicationsHeading })),
      )
    })

    it('shows 429 rate-limit wording and 404 back link on application delete', async () => {
      let deleteReply = () => ({
        status: 429,
        headers: { 'Retry-After': '45' },
        body: { detail: 'Request was throttled. Expected available in 45 seconds.' },
      })
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: makeDetail() },
        'DELETE /api/applications/app-1': () => deleteReply(),
      })

      renderDetail({ pathname: '/applications/app-1', state: { from: '?status=live' } })
      await screen.findByRole('heading', { level: 1, name: 'Graduate Data Analyst' })

      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationDelete }))
      fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.applicationDelete }))

      expect(await screen.findByText(TEXT.applicationDeleteRateLimited('in 45 seconds'))).toBeTruthy()
      expect(document.body.textContent).not.toContain('Request was throttled')
      expect(LOCATION.current.pathname).toBe('/applications/app-1')

      deleteReply = () => ({ status: 404, body: { detail: 'Not found.' } })
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationDelete }))
      fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.applicationDelete }))

      const notFoundText = await screen.findByText(TEXT.applicationNotFound)
      const deleteNoticeWrap = notFoundText.closest('.applications-form__summary')
      expect(within(deleteNoticeWrap).getByRole('link', { name: TEXT.applicationBackToList }).getAttribute('href')).toBe(
        '/applications?status=live',
      )
    })
  })
})
