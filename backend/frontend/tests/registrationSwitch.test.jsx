/**
 * CR-07's web half of the registration switch (S7-1g; C-06 and its "Addition, S3-3").
 *
 * While the server has registration closed, the register page says so and offers no form,
 * and the three links to it are not shown: the navigation's "Register", the home page's
 * "Create an account" and the sign-in page's "Create one". The web app learns whether
 * registration is open from `registration_open` on `GET /api/auth/lockout-policy`, and only
 * the JSON boolean `true` opens. It tells the register route's 403 by its `code`, never by
 * its `detail`.
 *
 * What only the interface can satisfy, each tested here:
 *
 * - Each link is shown once the policy says open, and not while the request is pending, when
 *   it says closed, when the field is missing or is anything but `true`, or when the request
 *   fails. Closed is the server's default, and a link that appears late is better than one
 *   that appears and then vanishes.
 * - The register page in each state: a polite status and no form while the answer is awaited;
 *   the closed notice under the page's heading, with no field or button at all; "could not
 *   check" with a retry that asks again, showing neither the form nor a claim that
 *   registration is closed; and the form, as before, when open.
 * - A submit answered 403 `registration_closed` replaces the form with the closed notice,
 *   moves focus to its heading and shows nothing of the server's sentence. A 403 without that
 *   code is shown as before.
 * - A signed-in user's pages make no policy request.
 *
 * That the server refuses, and what its policy route says, is pytest's
 * (apps/api/tests/test_cr07_registration_switch.py). That the client's copy of the code equals
 * the server's is apps/api/tests/test_front_end_constants_agreement.py's, and the 403 served
 * here reads both its code and its sentence from apps/core/constants.py (tests/fakeApi.js).
 *
 * The whole application is rendered with the real auth provider, mocked at `fetch`.
 */
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { dashboardPathForRole, TEXT } from '../src/constants.js'
import {
  heldResponse,
  lockoutPolicy,
  REGISTRATION_CLOSED_MESSAGE,
  REGISTRATION_CLOSED_REPLY,
  serveApi,
} from './fakeApi.js'
import {
  BOTH_ROLES,
  DASHBOARD,
  expectedRequests,
  primaryNavigationFor,
  renderApp,
  requested,
  serveSignedIn,
} from './routeWalk.jsx'

const NOT_SIGNED_IN = { status: 401, body: { detail: 'Authentication credentials were not provided.' } }

const OPEN = { body: lockoutPolicy({ registration_open: true }) }

const VALID = { name: 'Jane Doe', email: 'jane.doe@example.com', password: 'Abcdefg1!' }

/** The register page's heading in every state but the closed one. */
const REGISTER_HEADING = 'Create an account'

/** Signed out, with the policy route answering as `policy` says, and the other `routes` served. */
function serveSignedOut(policy, routes = {}) {
  return serveApi({ 'GET /api/auth/me': NOT_SIGNED_IN, 'GET /api/auth/lockout-policy': policy, ...routes })
}

function policyReads(answered) {
  return answered.filter((request) => request.method === 'GET' && request.path === '/api/auth/lockout-policy')
}

function registrations(answered) {
  return answered.filter((request) => request.method === 'POST' && request.path === '/api/auth/register')
}

function primaryNav() {
  return screen.getByRole('navigation', { name: 'Primary' })
}

function main() {
  return screen.getByRole('main')
}

/** No form in the page: no field of any kind, and no Create account button. */
function expectNoForm() {
  expect(main().querySelector('form, input, textarea, select')).toBeNull()
  expect(within(main()).queryAllByRole('textbox')).toEqual([])
  expect(within(main()).queryByRole('button', { name: 'Create account' })).toBeNull()
}

/** Fills in the register form, once it is there, so that Create account is enabled. */
async function fillForm() {
  fireEvent.change(await screen.findByLabelText('Full name'), { target: { value: VALID.name } })
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: VALID.email } })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: VALID.password } })
  fireEvent.change(screen.getByLabelText('Confirm password'), { target: { value: VALID.password } })
}

/**
 * The three links to /register: the page each is on, that page's heading, which shows it has
 * rendered, and the region and accessible name the link is found by.
 */
const PLACES = [
  { place: 'the navigation', path: '/', heading: TEXT.homeHeading, region: primaryNav, name: 'Register' },
  { place: 'the home page', path: '/', heading: TEXT.homeHeading, region: main, name: TEXT.homeRegister },
  { place: 'the sign-in page', path: '/login', heading: 'Sign in', region: main, name: 'Create one' },
]

/** The register page once it shows the closed notice. */
function closedNotice() {
  return within(main()).findByRole('heading', { level: 1, name: TEXT.registrationClosedHeading })
}

/** The register page once it shows that it could not check. */
function checkFailed() {
  return screen.findByText(TEXT.registrationCheckFailedTitle)
}

/** Every reply that is not the boolean `true`: each counts as closed. */
const NOT_TRUE = [
  { what: 'registration_open: false', reply: { body: lockoutPolicy() } },
  { what: 'no registration_open field', reply: { body: { lockout_threshold: 5, lockout_duration_seconds: 900 } } },
  { what: 'registration_open: "true", a string', reply: { body: lockoutPolicy({ registration_open: 'true' }) } },
  { what: 'registration_open: 1', reply: { body: lockoutPolicy({ registration_open: 1 }) } },
  { what: 'registration_open: null', reply: { body: lockoutPolicy({ registration_open: null }) } },
  { what: 'an empty body', reply: { body: null } },
]

describe('CR-07: the three links to the register page', () => {
  it.each(PLACES)('$place: shows its link to /register once the policy says registration_open: true', async ({ path, region, name }) => {
    serveSignedOut(OPEN)
    renderApp(path)

    const link = await within(region()).findByRole('link', { name })
    expect(link.getAttribute('href')).toBe('/register')
  })

  it.each(PLACES)(
    '$place: shows no link while the policy request is pending, and the link only once it answers open',
    async ({ path, heading, region, name }) => {
      const policy = heldResponse()
      const answered = serveSignedOut(policy.route)
      renderApp(path)

      await screen.findByRole('heading', { level: 1, name: heading })
      await waitFor(() => expect(policyReads(answered)).toHaveLength(1))
      expect(within(region()).queryByRole('link', { name })).toBeNull()

      policy.release(OPEN)
      expect((await within(region()).findByRole('link', { name })).getAttribute('href')).toBe('/register')
    },
  )

  // Each case first opens the register page, whose notice shows the answer has been taken, and
  // then follows the navigation to the other two places, so each is looked at after the answer.
  it.each([
    ...NOT_TRUE.map((entry) => ({ ...entry, what: `says ${entry.what}`, settled: closedNotice })),
    { what: 'fails with a 500', reply: { status: 500, body: { detail: 'Server error.' } }, settled: checkFailed },
    {
      what: 'gets no answer at all',
      reply: () => Promise.reject(new TypeError('Failed to fetch')),
      settled: checkFailed,
    },
  ])('shows none of the three links when the policy request $what', async ({ reply, settled }) => {
    const answered = serveSignedOut(reply)
    renderApp('/register')
    await settled()
    expect(within(primaryNav()).queryByRole('link', { name: 'Register' })).toBeNull()

    fireEvent.click(within(primaryNav()).getByRole('link', { name: 'Home' }))
    await screen.findByRole('heading', { level: 1, name: TEXT.homeHeading })
    expect(within(main()).getByRole('link', { name: TEXT.homeSignIn })).toBeTruthy()
    expect(within(main()).queryByRole('link', { name: TEXT.homeRegister })).toBeNull()
    expect(within(primaryNav()).queryByRole('link', { name: 'Register' })).toBeNull()

    fireEvent.click(within(primaryNav()).getByRole('link', { name: 'Sign in' }))
    await screen.findByRole('heading', { level: 1, name: 'Sign in' })
    expect(screen.queryByRole('link', { name: 'Create one' })).toBeNull()
    expect(screen.queryByText(/No account yet/)).toBeNull()
    expect(within(primaryNav()).queryByRole('link', { name: 'Register' })).toBeNull()

    // Asked once, on arrival: moving between the pages asks nothing more.
    expect(policyReads(answered)).toHaveLength(1)
  })

  it.each(BOTH_ROLES)('asks the policy route nothing for an $role signed in, whose navigation has no link to /register', async (user) => {
    // The policy route is not served: a request to it would be refused, and fail the test.
    const answered = serveSignedIn(user, DASHBOARD.api)
    renderApp(dashboardPathForRole(user.role))

    await DASHBOARD.settled()
    const navigation = await primaryNavigationFor(user)
    expect(within(navigation).queryByRole('link', { name: 'Register' })).toBeNull()
    expect(requested(answered)).toEqual(expectedRequests(DASHBOARD))
  })

  it.each(BOTH_ROLES)('sends an $role signed in on from /register to their dashboard, asking the policy route nothing', async (user) => {
    const answered = serveSignedIn(user, DASHBOARD.api)
    const probe = renderApp('/register')

    await DASHBOARD.settled()
    await waitFor(() => expect(probe.location.pathname).toBe(dashboardPathForRole(user.role)))
    expect(requested(answered)).toEqual(expectedRequests(DASHBOARD))
  })
})

describe('CR-07: the register page in each state', () => {
  it('while the policy request is pending, shows a polite status that it is checking, and no form', async () => {
    const policy = heldResponse()
    const answered = serveSignedOut(policy.route)
    renderApp('/register')

    await waitFor(() => expect(policyReads(answered)).toHaveLength(1))
    const status = await within(main()).findByRole('status')
    expect(status.textContent).toBe(TEXT.registrationChecking)
    expect(within(main()).getByRole('heading', { level: 1, name: REGISTER_HEADING })).toBeTruthy()
    expectNoForm()
    expect(screen.queryByText(TEXT.registrationClosedHeading)).toBeNull()
    expect(screen.queryByText(TEXT.registrationCheckFailedTitle)).toBeNull()

    policy.release({ body: lockoutPolicy() })
    await closedNotice()
    expect(screen.queryByText(TEXT.registrationChecking)).toBeNull()
  })

  it.each(NOT_TRUE)(
    'when the policy says $what, says so under the page heading in the main region, with no field, button or alert',
    async ({ reply }) => {
      // The register route is not served: anything sent to it would fail the test.
      const answered = serveSignedOut(reply)
      renderApp('/register')

      await closedNotice()
      expect(within(main()).getByText(TEXT.registrationClosedBody).tagName).toBe('P')
      expectNoForm()
      expect(within(main()).queryAllByRole('button')).toEqual([])
      expect(within(main()).queryByRole('alert')).toBeNull()
      // The way forward is to sign in, and it is the page's one link.
      expect(within(main()).getAllByRole('link').map((link) => [link.textContent, link.getAttribute('href')])).toEqual([
        ['Sign in', '/login'],
      ])
      expect(screen.queryByText(TEXT.registrationCheckFailedTitle)).toBeNull()
      expect(document.body.textContent).not.toContain(REGISTRATION_CLOSED_MESSAGE)
      expect(policyReads(answered)).toHaveLength(1)
      expect(registrations(answered)).toEqual([])
    },
  )

  it('when the policy request fails, says it could not check, shows neither the form nor a closed notice, and Try again asks again', async () => {
    const second = heldResponse()
    const third = heldResponse()
    let read = 0
    const answered = serveSignedOut(() => {
      read += 1
      if (read === 1) return Promise.reject(new TypeError('Failed to fetch'))
      return read === 2 ? second.route() : third.route()
    })
    renderApp('/register')

    // The first read gets no answer at all.
    const notice = (await checkFailed()).closest('.notice')
    expect(notice.getAttribute('role')).toBe('alert')
    expect(notice.textContent).toContain(TEXT.registrationCheckFailed)
    expect(within(main()).getByRole('heading', { level: 1, name: REGISTER_HEADING })).toBeTruthy()
    expectNoForm()
    expect(screen.queryByText(TEXT.registrationClosedHeading)).toBeNull()
    expect(screen.queryByText(TEXT.registrationClosedBody)).toBeNull()

    // Try again asks again, and the page says it is checking while it waits. The button has
    // gone, so focus starts again at the heading.
    fireEvent.click(within(main()).getByRole('button', { name: TEXT.registrationCheckRetry }))
    await waitFor(() => expect(policyReads(answered)).toHaveLength(2))
    expect(within(main()).getByRole('status').textContent).toBe(TEXT.registrationChecking)
    expect(screen.queryByText(TEXT.registrationCheckFailedTitle)).toBeNull()
    await waitFor(() =>
      expect(document.activeElement).toBe(within(main()).getByRole('heading', { level: 1, name: REGISTER_HEADING })),
    )

    // The second read fails with a 500, whose words are never shown: the same notice again.
    second.release({ status: 500, body: { detail: 'Traceback (most recent call last): OperationalError' } })
    await checkFailed()
    expect(document.body.textContent).not.toContain('Traceback')
    expectNoForm()

    // The third answers open: the form, and the navigation's link with it.
    fireEvent.click(within(main()).getByRole('button', { name: TEXT.registrationCheckRetry }))
    await waitFor(() => expect(policyReads(answered)).toHaveLength(3))
    third.release(OPEN)
    expect(await screen.findByLabelText('Full name')).toBeTruthy()
    expect(screen.queryByText(TEXT.registrationCheckFailedTitle)).toBeNull()
    expect(within(primaryNav()).getByRole('link', { name: 'Register' }).getAttribute('href')).toBe('/register')
  })

  it('when the policy says registration_open: true, shows the form as before', async () => {
    serveSignedOut(OPEN)
    renderApp('/register')

    await screen.findByLabelText('Full name')
    expect(within(main()).getByRole('heading', { level: 1, name: REGISTER_HEADING })).toBeTruthy()
    expect(screen.getByText('New accounts start with the Applicant role. An Administrator can change it later.')).toBeTruthy()
    expect(screen.getByLabelText('Email').type).toBe('email')
    expect(screen.getByLabelText('Password').type).toBe('password')
    expect(screen.getByLabelText('Confirm password').type).toBe('password')
    expect(screen.getByRole('button', { name: 'Create account' }).disabled).toBe(true)
    expect(screen.queryByText(TEXT.registrationClosedHeading)).toBeNull()
    expect(screen.queryByText(TEXT.registrationChecking)).toBeNull()
  })
})

describe('CR-07: a submit the server refuses because registration closed meanwhile', () => {
  it("replaces the form with the closed notice, moves focus to its heading, and shows nothing of the server's sentence", async () => {
    const answered = serveSignedOut(OPEN, { 'POST /api/auth/register': REGISTRATION_CLOSED_REPLY })
    const probe = renderApp('/register')
    await fillForm()
    expect(within(primaryNav()).getByRole('link', { name: 'Register' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    const heading = await closedNotice()
    expect(within(main()).getByText(TEXT.registrationClosedBody)).toBeTruthy()
    expectNoForm()
    await waitFor(() => expect(document.activeElement).toBe(heading))
    // The page's own words: not the server's sentence, and not the generic refusal either.
    expect(document.body.textContent).not.toContain(REGISTRATION_CLOSED_MESSAGE)
    expect(screen.queryByText('Could not create your account')).toBeNull()
    expect(document.body.textContent).not.toContain('You do not have permission to do that.')
    expect(screen.queryByRole('alert')).toBeNull()
    // Still here, nobody signed in, and the navigation no longer offers the page.
    expect(probe.location.pathname).toBe('/register')
    expect(within(primaryNav()).queryByRole('link', { name: 'Register' })).toBeNull()
    expect(registrations(answered)).toHaveLength(1)
    expect(policyReads(answered)).toHaveLength(1)
  })

  it('closes on the code alone, whatever sentence comes with it', async () => {
    const reply = { status: 403, body: { detail: 'Some other sentence entirely.', code: REGISTRATION_CLOSED_REPLY.body.code } }
    serveSignedOut(OPEN, { 'POST /api/auth/register': reply })
    renderApp('/register')
    await fillForm()

    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    await closedNotice()
    expectNoForm()
    expect(document.body.textContent).not.toContain('Some other sentence entirely.')
    expect(within(primaryNav()).queryByRole('link', { name: 'Register' })).toBeNull()
  })

  it.each([
    { what: 'without a code', body: { detail: 'CSRF Failed: CSRF token missing.' } },
    { what: 'with another code', body: { detail: 'A refusal of some other kind.', code: 'some_other_code' } },
    // The sentence alone closes nothing: the page tells the closed 403 by its code.
    { what: "with the server's closed sentence but another code", body: { detail: REGISTRATION_CLOSED_MESSAGE, code: 'some_other_code' } },
  ])('keeps the form, as before, for a 403 $what: the fixed permission text in its banner', async ({ body }) => {
    serveSignedOut(OPEN, { 'POST /api/auth/register': { status: 403, body } })
    renderApp('/register')
    await fillForm()

    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    const banner = (await screen.findByText('Could not create your account')).closest('[role="alert"]')
    expect(banner.textContent).toContain('You do not have permission to do that.')
    expect(document.body.textContent).not.toContain(body.detail)
    expect(screen.getByLabelText('Full name').value).toBe(VALID.name)
    expect(screen.queryByText(TEXT.registrationClosedHeading)).toBeNull()
    expect(within(primaryNav()).getByRole('link', { name: 'Register' })).toBeTruthy()
  })
})
