/**
 * CR-01 / CR-08 (S7-1b): Applications list page (/applications) and creating
 * an application.
 *
 * Exercises the full App shell, routing and auth provider against `serveApi`
 * (mocked at fetch) using synthetic contract examples only.
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { useLayoutEffect } from 'react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import App from '../src/App.jsx'
import {
  APPLICATION_NEXT_STEP_MAX_LENGTH,
  APPLICATION_NOTES_MAX_LENGTH,
  APPLICATION_SOURCE_VALUES,
  APPLICATION_STATUS_VALUES,
  ROLES,
  TEXT,
  VALIDATION,
} from '../src/constants.js'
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

function makeApplication(overrides = {}) {
  return {
    application_id: 'app-1',
    role_title: 'Graduate Data Analyst',
    employer: 'Example Logistics Pty Ltd',
    role_type: 'Graduate',
    source: 'Seek',
    source_url: 'https://jobs.example.com/listing/12345',
    status: 'Applied',
    applied_on: '2026-11-20',
    closes_on: null,
    next_step: 'Phone screen with the recruiter.',
    next_step_due: '2026-12-05',
    resume_version_label: 'Graduate v3',
    notes: '',
    created_at: '2026-11-20T09:15:00+11:00',
    updated_at: '2026-11-21T14:02:11+11:00',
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

function renderApplications(path = '/applications') {
  LOCATION.current = null
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <LocationProbe />
    </MemoryRouter>,
  )
}

function rowTitles() {
  const table = screen.getByRole('table', { name: TEXT.applicationsTableCaption })
  const rows = within(table).getAllByRole('row').slice(1)
  return rows.map((row) => within(row).getByRole('rowheader').textContent)
}

describe('CR-08 / S7-1b: /applications list and create', () => {
  describe('access, roles and navigation', () => {
    it.each([EMPLOYEE, ADMINISTRATOR])(
      'lets a signed-in $role open /applications without role gating and puts Applications second in primary nav',
      async (user) => {
        const record = makeApplication()
        serveApi({
          'GET /api/auth/me': { body: user },
          'GET /api/applications': { body: [record] },
        })
        renderApplications('/applications')

        expect(await screen.findByRole('heading', { level: 1, name: TEXT.applicationsHeading })).toBeTruthy()
        await waitFor(() => expect(document.title).toBe('Applications - CallReady'))
        expect(await screen.findByRole('rowheader', { name: record.role_title })).toBeTruthy()

        const nav = screen.getByRole('navigation', { name: 'Primary' })
        const link = within(nav).getByRole('link', { name: TEXT.applicationsHeading })
        expect(link.getAttribute('href')).toBe('/applications')
        expect(link.getAttribute('aria-current')).toBe('page')
        const names = within(nav)
          .getAllByRole('link')
          .map((item) => item.textContent)
        expect(names[1]).toBe(TEXT.applicationsHeading)
      },
    )

    it('redirects a signed-out visitor to /login', async () => {
      serveApi({ 'GET /api/auth/me': NOT_SIGNED_IN, ...REGISTRATION_CLOSED_POLICY })
      renderApplications('/applications')

      expect(await screen.findByRole('heading', { level: 1, name: 'Sign in' })).toBeTruthy()
      await waitFor(() => expect(LOCATION.current.pathname).toBe('/login'))
    })
  })

  describe('loading, empty and error states', () => {
    it('shows a loading status while fetching and renders rows once resolved', async () => {
      const held = heldResponse()
      const record = makeApplication()
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': held.route,
      })
      renderApplications('/applications')

      expect(await screen.findByText(TEXT.loadingApplications)).toBeTruthy()
      const region = screen.getByRole('region', { name: TEXT.applicationsListHeading })
      expect(region.getAttribute('aria-busy')).toBe('true')

      held.release({ status: 200, body: [record] })
      expect(await screen.findByRole('rowheader', { name: record.role_title })).toBeTruthy()
      expect(region.getAttribute('aria-busy')).toBeNull()
    })

    it('shows the empty notice when no applications exist', async () => {
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: [] },
      })
      renderApplications('/applications')

      expect(await screen.findByText(TEXT.noApplications)).toBeTruthy()
      expect(screen.queryByRole('table', { name: TEXT.applicationsTableCaption })).toBeNull()
    })

    it('shows a safe error notice and reloads when Try again is clicked after a read failure', async () => {
      let attempt = 0
      const record = makeApplication()
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': () => {
          attempt += 1
          if (attempt === 1) {
            return { status: 500, body: { detail: 'Internal traceback leaked' } }
          }
          return { status: 200, body: [record] }
        },
      })
      renderApplications('/applications')

      expect(await screen.findByText(TEXT.applicationsLoadFailed)).toBeTruthy()
      expect(document.body.textContent).not.toContain('Internal traceback leaked')

      fireEvent.click(screen.getByRole('button', { name: TEXT.uploadRetry }))
      expect(await screen.findByRole('rowheader', { name: record.role_title })).toBeTruthy()
      expect(attempt).toBe(2)
    })

    it('handles a 401 read response by expiring the session and redirecting to /login', async () => {
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': NOT_SIGNED_IN,
        // Signed out, the page asks the policy once (CR-07).
        ...REGISTRATION_CLOSED_POLICY,
      })
      renderApplications('/applications')

      expect(await screen.findByText(TEXT.sessionExpired)).toBeTruthy()
      await waitFor(() => expect(LOCATION.current.pathname).toBe('/login'))
    })

    it('shows NotPermitted if a read unexpectedly answers 403', async () => {
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { status: 403, body: { detail: 'Forbidden' } },
      })
      renderApplications('/applications')

      expect(await screen.findByText(TEXT.notPermittedTitle)).toBeTruthy()
    })
  })

  describe('table columns, default server order and untrusted text', () => {
    it('keeps the exact order returned by the server in the default view without re-sorting by created_at', async () => {
      const oldestFirst = makeApplication({
        application_id: 'app-oldest',
        role_title: 'Systems Intern',
        created_at: '2026-10-01T09:00:00+10:00',
      })
      const newestMiddle = makeApplication({
        application_id: 'app-newest',
        role_title: 'Graduate Data Analyst',
        created_at: '2026-11-28T09:00:00+11:00',
      })
      const middleLast = makeApplication({
        application_id: 'app-middle',
        role_title: 'Junior Cloud Engineer',
        created_at: '2026-11-10T09:00:00+11:00',
      })
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: [oldestFirst, newestMiddle, middleLast] },
      })
      renderApplications('/applications')

      await screen.findByRole('rowheader', { name: 'Systems Intern' })
      expect(LOCATION.current.search).toBe('')
      expect(rowTitles()).toEqual(['Systems Intern', 'Graduate Data Analyst', 'Junior Cloud Engineer'])

      // Sorting changes order, then resetting returns to the server's exact order and drops ?sort=.
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationsColumnRole }))
      expect(LOCATION.current.search).toBe('?sort=role_title')
      expect(rowTitles()).toEqual(['Graduate Data Analyst', 'Junior Cloud Engineer', 'Systems Intern'])

      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationsResetSort }))
      expect(LOCATION.current.search).toBe('')
      expect(rowTitles()).toEqual(['Systems Intern', 'Graduate Data Analyst', 'Junior Cloud Engineer'])
    })

    it('renders the approved column headings, plain-text role titles, exact statuses, em-dashes for null dates, and untrusted text safely', async () => {
      const records = APPLICATION_STATUS_VALUES.map((status, index) =>
        makeApplication({
          application_id: `app-${index}`,
          role_title: index === 0 ? '<img src=x onerror=alert(1)> Role' : `Role ${status}`,
          employer: index === 0 ? '<b>Example Untrusted Pty Ltd</b>' : `Example ${status} Pty Ltd`,
          status,
          applied_on: index === 1 ? '2026-11-20' : null,
          closes_on: index === 2 ? '2026-12-15' : null,
          next_step: index === 0 ? '<script>alert(1)</script>Call recruiter' : '',
          next_step_due: index === 0 ? '2026-12-05' : index === 3 ? '2026-12-09' : null,
        }),
      )
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: records },
      })
      renderApplications('/applications')

      const table = await screen.findByRole('table', { name: TEXT.applicationsTableCaption })
      for (const heading of ['Role', 'Employer', 'Status', 'Applied on', 'Closes on', 'Next step']) {
        expect(within(table).getByRole('columnheader', { name: heading })).toBeTruthy()
      }

      // Each row's Role cell links to its application detail page.
      for (const record of records) {
        const link = within(table).getByRole('link', { name: record.role_title })
        expect(link.getAttribute('href')).toBe(`/applications/${encodeURIComponent(record.application_id)}`)
      }

      // Every exact status string appears verbatim.
      for (const status of APPLICATION_STATUS_VALUES) {
        expect(within(table).getByText(status)).toBeTruthy()
      }

      // Null dates render em-dash rather than "1 Jan 1970".
      expect(table.textContent).not.toContain('1 Jan 1970')
      expect(within(table).getByText(formatDate('2026-11-20'))).toBeTruthy()
      expect(within(table).getByText(formatDate('2026-12-15'))).toBeTruthy()
      expect(within(table).getByText(TEXT.applicationsNextStepDue(formatDate('2026-12-05')))).toBeTruthy()
      expect(within(table).getByText(TEXT.applicationsNextStepDue(formatDate('2026-12-09')))).toBeTruthy()

      // Untrusted HTML-like text stays plain text.
      expect(table.querySelector('img')).toBeNull()
      expect(table.querySelector('script')).toBeNull()
      expect(within(table).getByRole('rowheader', { name: '<img src=x onerror=alert(1)> Role' })).toBeTruthy()
      expect(within(table).getByText('<b>Example Untrusted Pty Ltd</b>')).toBeTruthy()
      expect(within(table).getByText('<script>alert(1)</script>Call recruiter')).toBeTruthy()
    })
  })

  describe('URL-backed filtering and sorting', () => {
    const LIST = [
      makeApplication({
        application_id: 'a1',
        role_title: 'Graduate Data Analyst',
        employer: 'Example Logistics Pty Ltd',
        status: 'Applied',
        applied_on: '2026-11-20',
        closes_on: '2026-12-01',
        next_step_due: '2026-12-05',
      }),
      makeApplication({
        application_id: 'a2',
        role_title: 'Junior Software Developer',
        employer: 'Example Freight Pty Ltd',
        status: 'Draft',
        applied_on: null,
        closes_on: null,
        next_step: '',
        next_step_due: null,
      }),
      makeApplication({
        application_id: 'a3',
        role_title: 'Operations Analyst',
        employer: 'Example Rail Pty Ltd',
        status: 'Interview',
        applied_on: '2026-11-10',
        closes_on: '2026-11-30',
        next_step: 'Panel interview',
        next_step_due: '2026-12-02',
      }),
      makeApplication({
        application_id: 'a4',
        role_title: 'Platform Engineer',
        employer: 'Example Logistics Pty Ltd',
        status: 'Offer',
        applied_on: '2026-11-01',
        closes_on: null,
        next_step: 'Review offer',
        next_step_due: null,
      }),
    ]

    it('filters by q on submit and by live/exact status in the URL, and supports Remove and Clear filters while keeping sort', async () => {
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: LIST },
      })
      renderApplications('/applications')
      await screen.findByRole('rowheader', { name: 'Graduate Data Analyst' })

      // Status = live matches Applied and Interview only (not Draft or Offer).
      fireEvent.change(screen.getByLabelText(TEXT.applicationsFilterStatusLabel), { target: { value: 'live' } })
      expect(LOCATION.current.search).toBe('?status=live')
      expect(rowTitles()).toEqual(['Graduate Data Analyst', 'Operations Analyst'])
      expect(screen.getByText('Showing 2 of 4 applications.')).toBeTruthy()

      // Typing into q does not push a history/URL update until Filter is submitted.
      fireEvent.change(screen.getByLabelText(TEXT.applicationsFilterQLabel), { target: { value: 'rail' } })
      expect(LOCATION.current.search).toBe('?status=live')

      fireEvent.click(screen.getByRole('button', { name: TEXT.repositoryFilterSubmit }))
      expect(LOCATION.current.search).toBe('?q=rail&status=live')
      expect(rowTitles()).toEqual(['Operations Analyst'])

      // Apply a sort, then clear filters and verify sort survives while filters clear.
      fireEvent.click(screen.getByRole('button', { name: TEXT.applicationsColumnRole }))
      expect(LOCATION.current.search).toBe('?q=rail&status=live&sort=role_title')

      fireEvent.click(screen.getByRole('button', { name: TEXT.repositoryClearFilters }))
      expect(LOCATION.current.search).toBe('?sort=role_title')
      expect(rowTitles()).toEqual([
        'Graduate Data Analyst',
        'Junior Software Developer',
        'Operations Analyst',
        'Platform Engineer',
      ])

      // Exact status filter + no-match state.
      fireEvent.change(screen.getByLabelText(TEXT.applicationsFilterStatusLabel), { target: { value: 'Offer' } })
      expect(rowTitles()).toEqual(['Platform Engineer'])

      fireEvent.change(screen.getByLabelText(TEXT.applicationsFilterQLabel), { target: { value: 'NoSuchEmployer' } })
      fireEvent.click(screen.getByRole('button', { name: TEXT.repositoryFilterSubmit }))
      expect(await screen.findByText(TEXT.applicationsNoMatchTitle)).toBeTruthy()
      expect(screen.getByText('Showing 0 of 4 applications.')).toBeTruthy()

      // Removing q via ActiveFilterList restores the Offer row.
      fireEvent.click(
        screen.getByRole('button', { name: TEXT.repositoryRemoveFilterLabel(TEXT.applicationsFilterNameQ, 'NoSuchEmployer') }),
      )
      expect(rowTitles()).toEqual(['Platform Engineer'])
    })

    it('reads pre-populated filter/sort URL parameters on mount', async () => {
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: LIST },
      })
      renderApplications('/applications?q=analyst&status=live&sort=-role_title')

      await screen.findByRole('rowheader', { name: 'Operations Analyst' })
      expect(rowTitles()).toEqual(['Operations Analyst', 'Graduate Data Analyst'])
      expect(screen.getByLabelText(TEXT.applicationsFilterQLabel).value).toBe('analyst')
      expect(screen.getByLabelText(TEXT.applicationsFilterStatusLabel).value).toBe('live')
    })

    it('ignores unrecognised status and sort URL parameters safely', async () => {
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: LIST },
      })
      renderApplications('/applications?status=BogusStatus&sort=created_at')

      await screen.findByRole('rowheader', { name: 'Graduate Data Analyst' })
      expect(rowTitles()).toEqual(LIST.map((item) => item.role_title))
      expect(screen.queryByText(TEXT.applicationsNoMatchTitle)).toBeNull()
      expect(screen.queryByRole('button', { name: /^Remove / })).toBeNull()
      expect(screen.queryByRole('button', { name: TEXT.applicationsResetSort })).toBeNull()

      const table = screen.getByRole('table', { name: TEXT.applicationsTableCaption })
      for (const header of within(table).getAllByRole('columnheader')) {
        expect(header.getAttribute('aria-sort')).toBeNull()
      }
    })

    it('sorts status in pipeline order and keeps null dates last in both ascending and descending directions', async () => {
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: LIST },
      })
      renderApplications('/applications')
      await screen.findByRole('rowheader', { name: 'Graduate Data Analyst' })

      // Pipeline status order: Draft -> Applied -> Interview -> Offer (Draft before Applied).
      const statusBtn = screen.getByRole('button', { name: TEXT.applicationsColumnStatus })
      fireEvent.click(statusBtn)
      expect(LOCATION.current.search).toBe('?sort=status')
      expect(statusBtn.closest('th').getAttribute('aria-sort')).toBe('ascending')
      expect(rowTitles()).toEqual([
        'Junior Software Developer',
        'Graduate Data Analyst',
        'Operations Analyst',
        'Platform Engineer',
      ])

      fireEvent.click(screen.getByRole('button', { name: new RegExp(`^${TEXT.applicationsColumnStatus}`) }))
      expect(LOCATION.current.search).toBe('?sort=-status')
      expect(statusBtn.closest('th').getAttribute('aria-sort')).toBe('descending')
      expect(rowTitles()).toEqual([
        'Platform Engineer',
        'Operations Analyst',
        'Graduate Data Analyst',
        'Junior Software Developer',
      ])

      // Applied on sort: null stays last in both directions.
      const appliedBtn = screen.getByRole('button', { name: TEXT.applicationsColumnApplied })
      fireEvent.click(appliedBtn)
      expect(rowTitles()).toEqual([
        'Platform Engineer',
        'Operations Analyst',
        'Graduate Data Analyst',
        'Junior Software Developer',
      ])

      fireEvent.click(screen.getByRole('button', { name: new RegExp(`^${TEXT.applicationsColumnApplied}`) }))
      expect(rowTitles()).toEqual([
        'Graduate Data Analyst',
        'Operations Analyst',
        'Platform Engineer',
        'Junior Software Developer',
      ])
    })
  })

  describe('create form, validation and server refusals', () => {
    it('hides the form behind Add application, focuses Role title on open, restores focus on Cancel, omits status, sends Draft payloads, and reloads the list on 201', async () => {
      const created = makeApplication({
        application_id: 'app-new',
        role_title: 'Security Graduate',
        employer: 'Example Rail Pty Ltd',
        role_type: 'Graduate',
        source: 'uni',
        source_url: 'https://jobs.example.com/security',
        status: 'Draft',
        applied_on: '2026-11-30',
        closes_on: '2026-12-10',
        next_step: 'Submit portfolio',
        next_step_due: '2026-12-03',
        resume_version_label: 'Sec v1',
        notes: 'Mention capstone project.',
      })
      let listItems = []
      const answered = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': () => ({ body: listItems }),
        'POST /api/applications': () => {
          listItems = [created]
          return { status: 201, body: created }
        },
      })
      renderApplications('/applications')
      await screen.findByText(TEXT.noApplications)

      expect(screen.queryByRole('heading', { level: 2, name: TEXT.applicationFormHeading })).toBeNull()
      const addButton = screen.getByRole('button', { name: TEXT.applicationAddOpen })
      fireEvent.click(addButton)

      const roleInput = await screen.findByLabelText(TEXT.applicationRoleTitleLabel)
      await waitFor(() => expect(document.activeElement).toBe(roleInput))
      expect(screen.queryByLabelText(/status/i, { selector: 'form input, form select' })).toBeNull()
      const form = roleInput.closest('form')
      expect(within(form).queryByLabelText(/^Status/)).toBeNull()
      expect(within(form).getByLabelText('Link to the job ad (optional)')).toBeTruthy()
      expect(within(form).getByLabelText(TEXT.applicationSourceLabel).options.length).toBe(
        1 + APPLICATION_SOURCE_VALUES.length,
      )

      // Cancel clears edits and returns focus to Add application.
      fireEvent.change(roleInput, { target: { value: 'Unsaved Role' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationCancel }))
      expect(screen.queryByRole('heading', { level: 2, name: TEXT.applicationFormHeading })).toBeNull()
      const addAgain = await screen.findByRole('button', { name: TEXT.applicationAddOpen })
      await waitFor(() => expect(document.activeElement).toBe(addAgain))

      // Re-open and submit complete form with exact wire values.
      fireEvent.click(addAgain)
      const activeForm = (await screen.findByLabelText(TEXT.applicationRoleTitleLabel)).closest('form')
      fireEvent.change(within(activeForm).getByLabelText(TEXT.applicationRoleTitleLabel), {
        target: { value: '  Security Graduate  ' },
      })
      fireEvent.change(within(activeForm).getByLabelText(TEXT.applicationEmployerLabel), {
        target: { value: '  Example Rail Pty Ltd ' },
      })
      fireEvent.change(within(activeForm).getByLabelText(TEXT.applicationRoleTypeLabel), {
        target: { value: ' Graduate ' },
      })
      fireEvent.change(within(activeForm).getByLabelText(TEXT.applicationSourceLabel), { target: { value: 'uni' } })
      fireEvent.change(within(activeForm).getByLabelText('Link to the job ad (optional)'), {
        target: { value: ' https://jobs.example.com/security ' },
      })
      fireEvent.change(within(activeForm).getByLabelText(TEXT.applicationAppliedOnLabel), {
        target: { value: '2026-11-30' },
      })
      fireEvent.change(within(activeForm).getByLabelText(TEXT.applicationClosesOnLabel), {
        target: { value: '2026-12-10' },
      })
      fireEvent.change(within(activeForm).getByLabelText(TEXT.applicationNextStepDueLabel), {
        target: { value: '2026-12-03' },
      })
      fireEvent.change(within(activeForm).getByLabelText(TEXT.applicationResumeVersionLabel), {
        target: { value: ' Sec v1 ' },
      })
      fireEvent.change(within(activeForm).getByLabelText(TEXT.applicationNextStepLabel), {
        target: { value: 'Submit portfolio' },
      })
      fireEvent.change(within(activeForm).getByLabelText(TEXT.applicationNotesLabel), {
        target: { value: 'Mention capstone project.' },
      })

      fireEvent.click(within(activeForm).getByRole('button', { name: TEXT.applicationSubmit }))

      expect(await screen.findByText(TEXT.applicationCreatedTitle)).toBeTruthy()
      expect(screen.getByText(TEXT.applicationCreated('Security Graduate', 'Example Rail Pty Ltd'))).toBeTruthy()
      const viewLink = screen.getByRole('link', { name: TEXT.applicationViewLink })
      expect(viewLink.getAttribute('href')).toBe('/applications/app-new')
      expect(await screen.findByRole('rowheader', { name: 'Security Graduate' })).toBeTruthy()
      await waitFor(() =>
        expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1, name: TEXT.applicationsHeading })),
      )

      const posts = answered.filter((call) => call.method === 'POST' && call.path === '/api/applications')
      expect(posts).toHaveLength(1)
      expect(posts[0].body).toEqual({
        role_title: 'Security Graduate',
        employer: 'Example Rail Pty Ltd',
        role_type: 'Graduate',
        source: 'uni',
        source_url: 'https://jobs.example.com/security',
        applied_on: '2026-11-30',
        closes_on: '2026-12-10',
        next_step: 'Submit portfolio',
        next_step_due: '2026-12-03',
        resume_version_label: 'Sec v1',
        notes: 'Mention capstone project.',
      })
      expect('status' in posts[0].body).toBe(false)
      expect('owner' in posts[0].body).toBe(false)
    })

    it('sends empty strings for optional blank text and null for blank dates when only required fields are entered', async () => {
      const held = heldResponse()
      const answered = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: [] },
        'POST /api/applications': held.route,
      })
      renderApplications('/applications')
      fireEvent.click(await screen.findByRole('button', { name: TEXT.applicationAddOpen }))

      const form = (await screen.findByLabelText(TEXT.applicationRoleTitleLabel)).closest('form')
      fireEvent.change(within(form).getByLabelText(TEXT.applicationRoleTitleLabel), {
        target: { value: 'Junior Analyst' },
      })
      fireEvent.change(within(form).getByLabelText(TEXT.applicationEmployerLabel), {
        target: { value: 'Example Logistics Pty Ltd' },
      })

      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSubmit }))
      await waitFor(() => expect(within(form).getByText(TEXT.applicationSavingStatus)).toBeTruthy())
      const busyButton = within(form).getByRole('button', { name: TEXT.applicationSaving })
      expect(busyButton.disabled).toBe(true)
      expect(busyButton.getAttribute('aria-busy')).toBe('true')
      fireEvent.submit(form)

      const posts = answered.filter((call) => call.method === 'POST' && call.path === '/api/applications')
      expect(posts).toHaveLength(1)
      expect(posts[0].body).toEqual({
        role_title: 'Junior Analyst',
        employer: 'Example Logistics Pty Ltd',
        role_type: '',
        source: '',
        source_url: '',
        applied_on: null,
        closes_on: null,
        next_step: '',
        next_step_due: null,
        resume_version_label: '',
        notes: '',
      })

      held.release({ status: 201, body: makeApplication({ role_title: 'Junior Analyst', status: 'Draft' }) })
      expect(await screen.findByText(TEXT.applicationCreatedTitle)).toBeTruthy()
    })

    it('validates required fields and code-point limits client-side before sending a request', async () => {
      const answered = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: [] },
      })
      renderApplications('/applications')
      fireEvent.click(await screen.findByRole('button', { name: TEXT.applicationAddOpen }))

      const form = (await screen.findByLabelText(TEXT.applicationRoleTitleLabel)).closest('form')
      fireEvent.change(within(form).getByLabelText(TEXT.applicationNextStepLabel), {
        target: { value: 'x'.repeat(APPLICATION_NEXT_STEP_MAX_LENGTH + 1) },
      })
      fireEvent.change(within(form).getByLabelText(TEXT.applicationNotesLabel), {
        target: { value: 'y'.repeat(APPLICATION_NOTES_MAX_LENGTH + 1) },
      })

      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSubmit }))

      expect(await screen.findByText(TEXT.checkHighlightedFields)).toBeTruthy()
      expect(screen.getByText(VALIDATION.applicationRoleTitleRequired)).toBeTruthy()
      expect(screen.getByText(VALIDATION.applicationEmployerRequired)).toBeTruthy()
      expect(screen.getByText(VALIDATION.applicationNextStepTooLong)).toBeTruthy()
      expect(screen.getByText(VALIDATION.applicationNotesTooLong)).toBeTruthy()
      await waitFor(() => expect(document.activeElement).toBe(form.querySelector('.applications-form__summary')))
      expect(answered.filter((call) => call.method === 'POST')).toHaveLength(0)

      // Code-point exact ceiling with surrogate pairs (UTF-16 > 1000, code points === 1000) passes client validation.
      const answeredOk = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: [] },
        'POST /api/applications': { status: 201, body: makeApplication({ status: 'Draft' }) },
      })
      fireEvent.change(within(form).getByLabelText(TEXT.applicationRoleTitleLabel), { target: { value: 'Analyst' } })
      fireEvent.change(within(form).getByLabelText(TEXT.applicationEmployerLabel), { target: { value: 'Example Co' } })
      fireEvent.change(within(form).getByLabelText(TEXT.applicationNextStepLabel), {
        target: { value: '😀'.repeat(APPLICATION_NEXT_STEP_MAX_LENGTH) },
      })
      fireEvent.change(within(form).getByLabelText(TEXT.applicationNotesLabel), { target: { value: '' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSubmit }))

      await waitFor(() =>
        expect(answeredOk.filter((call) => call.method === 'POST' && call.path === '/api/applications')).toHaveLength(1),
      )
    })

    it('renders 400 field errors inline and safe fallback for non-field 400 while preserving inputs and not reloading the list', async () => {
      let mode = 'fields'
      const answered = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: [] },
        'POST /api/applications': () => {
          if (mode === 'fields') {
            return {
              status: 400,
              body: {
                role_title: ['Ensure this field has no more than 255 characters.'],
                source_url: ['Enter a valid URL.'],
                applied_on: ['Date has wrong format. Use one of these formats instead: YYYY-MM-DD.'],
              },
            }
          }
          return { status: 400, body: { detail: 'Bad request.' } }
        },
      })
      renderApplications('/applications')
      fireEvent.click(await screen.findByRole('button', { name: TEXT.applicationAddOpen }))

      const form = (await screen.findByLabelText(TEXT.applicationRoleTitleLabel)).closest('form')
      fireEvent.change(within(form).getByLabelText(TEXT.applicationRoleTitleLabel), { target: { value: 'Long title' } })
      fireEvent.change(within(form).getByLabelText(TEXT.applicationEmployerLabel), { target: { value: 'Example Pty Ltd' } })
      fireEvent.change(within(form).getByLabelText('Link to the job ad (optional)'), {
        target: { value: 'javascript:alert(1)' },
      })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSubmit }))

      expect(await screen.findByText('Ensure this field has no more than 255 characters.')).toBeTruthy()
      expect(screen.getByText('Enter a valid URL.')).toBeTruthy()
      expect(screen.getByText('Date has wrong format. Use one of these formats instead: YYYY-MM-DD.')).toBeTruthy()
      expect(within(form).getByLabelText(TEXT.applicationEmployerLabel).value).toBe('Example Pty Ltd')
      await waitFor(() => expect(document.activeElement).toBe(form.querySelector('.applications-form__summary')))

      mode = 'nonfield'
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSubmit }))
      expect(await screen.findByText(TEXT.applicationCreateRejected)).toBeTruthy()
      expect(document.body.textContent).not.toContain('Bad request.')
      expect(within(form).getByLabelText('Link to the job ad (optional)').value).toBe('javascript:alert(1)')
      expect(answered.filter((call) => call.path === '/api/applications' && call.method === 'GET')).toHaveLength(1)
    })

    it('handles 409 too_many_applications without showing raw detail or restating 2000', async () => {
      const answered = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: [] },
        'POST /api/applications': {
          status: 409,
          body: {
            detail: 'You already have 2000 applications, the most one account can hold. Delete one to add another.',
            code: 'too_many_applications',
          },
        },
      })
      renderApplications('/applications')
      fireEvent.click(await screen.findByRole('button', { name: TEXT.applicationAddOpen }))

      const form = (await screen.findByLabelText(TEXT.applicationRoleTitleLabel)).closest('form')
      fireEvent.change(within(form).getByLabelText(TEXT.applicationRoleTitleLabel), { target: { value: 'Analyst' } })
      fireEvent.change(within(form).getByLabelText(TEXT.applicationEmployerLabel), { target: { value: 'Example Pty Ltd' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSubmit }))

      expect(await screen.findByText(TEXT.applicationsAtLimit)).toBeTruthy()
      expect(document.body.textContent).not.toContain('2000')
      expect(document.body.textContent).not.toContain(VALIDATION.emailTaken)
      expect(within(form).getByLabelText(TEXT.applicationRoleTitleLabel).value).toBe('Analyst')
      expect(answered.filter((call) => call.path === '/api/applications' && call.method === 'GET')).toHaveLength(1)
    })

    it.each([
      ['45', 'in 45 seconds'],
      ['90', 'in 2 minutes'],
      [null, 'later'],
    ])('handles 429 rate limits (Retry-After: %s -> %s) without showing raw DRF text', async (retryAfter, expectedWhen) => {
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: [] },
        'POST /api/applications': {
          status: 429,
          headers: retryAfter ? { 'Retry-After': retryAfter } : {},
          body: { detail: 'Request was throttled. Expected available in 45 seconds.' },
        },
      })
      renderApplications('/applications')
      fireEvent.click(await screen.findByRole('button', { name: TEXT.applicationAddOpen }))

      const form = (await screen.findByLabelText(TEXT.applicationRoleTitleLabel)).closest('form')
      fireEvent.change(within(form).getByLabelText(TEXT.applicationRoleTitleLabel), { target: { value: 'Analyst' } })
      fireEvent.change(within(form).getByLabelText(TEXT.applicationEmployerLabel), { target: { value: 'Example Pty Ltd' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSubmit }))

      expect(await screen.findByText(TEXT.applicationRateLimited(expectedWhen))).toBeTruthy()
      expect(document.body.textContent).not.toContain('Request was throttled')
      expect(within(form).getByLabelText(TEXT.applicationRoleTitleLabel).value).toBe('Analyst')
    })

    it('handles 403 CSRF, 500 server failure, and 401 session expiry on create', async () => {
      let reply = { status: 403, body: { detail: 'CSRF Failed: CSRF token missing.' } }
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: [] },
        'POST /api/applications': () => reply,
        // Signed out by the 401 at the end, the page asks the policy once (CR-07).
        ...REGISTRATION_CLOSED_POLICY,
      })
      renderApplications('/applications')
      fireEvent.click(await screen.findByRole('button', { name: TEXT.applicationAddOpen }))

      const form = (await screen.findByLabelText(TEXT.applicationRoleTitleLabel)).closest('form')
      fireEvent.change(within(form).getByLabelText(TEXT.applicationRoleTitleLabel), { target: { value: 'Analyst' } })
      fireEvent.change(within(form).getByLabelText(TEXT.applicationEmployerLabel), { target: { value: 'Example Pty Ltd' } })
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSubmit }))

      expect(await screen.findByText('You do not have permission to do that.')).toBeTruthy()
      expect(document.body.textContent).not.toContain('CSRF Failed')

      reply = { status: 500, body: { detail: 'Database error' } }
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSubmit }))
      expect(await screen.findByText('Something went wrong. Please try again.')).toBeTruthy()
      expect(document.body.textContent).not.toContain('Database error')

      reply = NOT_SIGNED_IN
      fireEvent.click(within(form).getByRole('button', { name: TEXT.applicationSubmit }))
      expect(await screen.findByText(TEXT.sessionExpired)).toBeTruthy()
      await waitFor(() => expect(LOCATION.current.pathname).toBe('/login'))
    })

    it('preserves list query state in table links and announces deletion when returning from detail', async () => {
      const record = makeApplication({ application_id: 'app-7', role_title: 'Platform Engineer' })
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: [record] },
        'GET /api/applications/app-7': {
          body: {
            ...record,
            status_events: [],
            contacts: [],
            documents: [],
            meetings: [],
          },
        },
      })
      renderApplications('/applications?status=live&q=platform')

      const link = await screen.findByRole('link', { name: 'Platform Engineer' })
      expect(link.getAttribute('href')).toBe('/applications/app-7')
      fireEvent.click(link)
      await waitFor(() => expect(LOCATION.current.pathname).toBe('/applications/app-7'))
      expect(LOCATION.current.state).toEqual({ from: '?status=live&q=platform' })

      cleanup()
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications': { body: [] },
      })
      renderApplications({ pathname: '/applications', search: '?status=live', state: { deleted: 'Platform Engineer' } })

      expect(await screen.findByText(TEXT.applicationsDeleted('Platform Engineer'))).toBeTruthy()
      await waitFor(() =>
        expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1, name: TEXT.applicationsHeading })),
      )
    })
  })
})
