/**
 * CR-06 / S7-1f (C-02): Signed-in devices page (/devices).
 *
 * Exercises the full App shell, routing and auth provider against `serveApi`
 * (mocked at fetch) using synthetic device tokens only.
 */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { useLayoutEffect } from 'react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import App from '../src/App.jsx'
import { DEVICE_USE_RECORD_HOURS, ROLES, TEXT } from '../src/constants.js'
import { formatDateTime } from '../src/utils/dates.js'
import { heldResponse, REGISTRATION_CLOSED_POLICY, serveApi } from './fakeApi.js'
import { hidingCauses, resolve, rulesMatching } from './stylesheets.js'

const NOT_SIGNED_IN = { status: 401, body: { detail: 'Authentication credentials were not provided.' } }

const APPLICANT = {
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

function makeDevice(overrides = {}) {
  return {
    id: 'dev-1',
    name: 'Pixel 8',
    created_at: '2026-12-01T20:15:00+11:00',
    last_used_at: '2026-12-03T08:02:41+11:00',
    valid: true,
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

function renderDevices(path = '/devices') {
  LOCATION.current = null
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <LocationProbe />
    </MemoryRouter>,
  )
}

function declaredOn(element) {
  return Object.fromEntries(
    rulesMatching(element)
      .flatMap((rule) => rule.declarations)
      .map((declaration) => [declaration.property, resolve(declaration.value).trim()]),
  )
}

describe('formatDateTime', () => {
  it('formats a fixed ISO timestamp as date and medium time with seconds, and returns "" for missing or unparseable values', () => {
    expect(formatDateTime('2026-12-01T20:15:09')).toBe('1 Dec 2026, 8:15:09 pm')
    expect(formatDateTime('2026-12-01T20:15:00')).toBe('1 Dec 2026, 8:15:00 pm')
    expect(formatDateTime(null)).toBe('')
    expect(formatDateTime(undefined)).toBe('')
    expect(formatDateTime('')).toBe('')
    expect(formatDateTime('not-a-timestamp')).toBe('')
  })
})

describe('CR-06 / S7-1f: /devices list and revocation', () => {
  describe('access, roles and navigation', () => {
    it.each([APPLICANT, ADMINISTRATOR])(
      'lets a signed-in $role open /devices without role gating, shows Last used intro note, and places Devices after Knowledge map',
      async (user) => {
        const device = makeDevice()
        serveApi({
          'GET /api/auth/me': { body: user },
          'GET /api/devices': { body: [device] },
        })
        renderDevices('/devices')

        expect(await screen.findByRole('heading', { level: 1, name: TEXT.devicesHeading })).toBeTruthy()
        await waitFor(() => expect(document.title).toBe('Devices - CallReady'))
        expect(DEVICE_USE_RECORD_HOURS).toBe(1)
        expect(TEXT.devicesFeedbackRegion).toBe('Device list messages')
        const expectedIntro =
          'Phones signed in with the CallReady app. Web browser sign-ins are not listed here. Revoking a device stops it reaching your account from its next request; anything it has already synced stays on it. Changing your password ends access for every device and signs out every other web browser. Last used can be up to an hour behind.'
        expect(TEXT.devicesIntro).toBe(expectedIntro)
        expect(screen.getByText(expectedIntro)).toBeTruthy()
        expect(await screen.findByRole('rowheader', { name: device.name })).toBeTruthy()

        const nav = screen.getByRole('navigation', { name: 'Primary' })
        const devicesLink = within(nav).getByRole('link', { name: TEXT.devicesHeading })
        expect(devicesLink.getAttribute('href')).toBe('/devices')
        expect(devicesLink.getAttribute('aria-current')).toBe('page')
        const names = within(nav)
          .getAllByRole('link')
          .map((link) => link.textContent)
        expect(names.indexOf(TEXT.devicesHeading)).toBe(names.indexOf(TEXT.mapHeading) + 1)
        expect(names.at(-1)).toBe('Profile')
      },
    )

    it('redirects a signed-out visitor to /login', async () => {
      serveApi({ 'GET /api/auth/me': NOT_SIGNED_IN, ...REGISTRATION_CLOSED_POLICY })
      renderDevices('/devices')

      expect(await screen.findByRole('heading', { level: 1, name: 'Sign in' })).toBeTruthy()
      await waitFor(() => expect(LOCATION.current.pathname).toBe('/login'))
    })
  })

  describe('loading, empty and read-failure states', () => {
    it('shows loading status with aria-busy while fetching and renders rows once resolved', async () => {
      const held = heldResponse()
      const device = makeDevice()
      serveApi({
        'GET /api/auth/me': { body: APPLICANT },
        'GET /api/devices': held.route,
      })
      renderDevices('/devices')

      expect(await screen.findByText(TEXT.loadingDevices)).toBeTruthy()
      const region = screen.getByRole('region', { name: TEXT.devicesTableCaption })
      expect(region.getAttribute('aria-busy')).toBe('true')

      held.release({ status: 200, body: [device] })
      expect(await screen.findByRole('rowheader', { name: device.name })).toBeTruthy()
      expect(screen.getByRole('region', { name: TEXT.devicesTableCaption }).getAttribute('aria-busy')).toBeNull()
    })

    it('shows the empty notice with no table when no devices exist', async () => {
      serveApi({
        'GET /api/auth/me': { body: APPLICANT },
        'GET /api/devices': { body: [] },
      })
      renderDevices('/devices')

      expect(await screen.findByText(TEXT.noDevicesTitle)).toBeTruthy()
      expect(screen.getByText(TEXT.noDevices)).toBeTruthy()
      expect(screen.queryByRole('table', { name: TEXT.devicesTableCaption })).toBeNull()
    })

    it('shows a safe error notice without leaking server detail and reloads when Try again is clicked', async () => {
      let attempt = 0
      const device = makeDevice()
      serveApi({
        'GET /api/auth/me': { body: APPLICANT },
        'GET /api/devices': () => {
          attempt += 1
          if (attempt === 1) {
            return { status: 500, body: { detail: 'Internal traceback leaked' } }
          }
          return { status: 200, body: [device] }
        },
      })
      renderDevices('/devices')

      expect(await screen.findByText(TEXT.devicesLoadFailed)).toBeTruthy()
      expect(document.body.textContent).not.toContain('Internal traceback leaked')

      fireEvent.click(screen.getByRole('button', { name: TEXT.uploadRetry }))
      expect(await screen.findByRole('rowheader', { name: device.name })).toBeTruthy()
      expect(attempt).toBe(2)
    })

    it('handles a 401 read response by expiring the session and redirecting to /login', async () => {
      serveApi({
        'GET /api/auth/me': { body: APPLICANT },
        'GET /api/devices': NOT_SIGNED_IN,
        // Signed out, the page asks the policy once (CR-07).
        ...REGISTRATION_CLOSED_POLICY,
      })
      renderDevices('/devices')

      expect(await screen.findByText(TEXT.sessionExpired)).toBeTruthy()
      await waitFor(() => expect(LOCATION.current.pathname).toBe('/login'))
    })

    it('shows NotPermitted if a read unexpectedly answers 403', async () => {
      serveApi({
        'GET /api/auth/me': { body: APPLICANT },
        'GET /api/devices': { status: 403, body: { detail: 'Forbidden' } },
      })
      renderDevices('/devices')

      expect(await screen.findByText(TEXT.notPermittedTitle)).toBeTruthy()
    })
  })

  describe('server order, fail-closed valid, untrusted names and wrapping', () => {
    it('keeps exact server order, formats timestamps, fails closed on valid, and renders untrusted names safely', async () => {
      const oldestFirst = makeDevice({
        id: 'dev-oldest-active',
        name: '<img src=x onerror=alert(1)> <script>alert(1)</script> Phone',
        created_at: '2026-10-01T09:00:12',
        last_used_at: '2026-10-02T11:30:45',
        valid: true,
      })
      const newestMissingValid = {
        id: 'dev-missing-valid',
        name: 'Tablet (missing valid)',
        created_at: '2026-12-04T14:20:00+11:00',
        last_used_at: '2026-12-04T14:20:00+11:00',
      }
      const stringTrue = makeDevice({
        id: 'dev-string-true',
        name: 'Watch (string true)',
        created_at: '2026-11-10T08:00:00+11:00',
        last_used_at: null,
        valid: 'true',
      })
      const numericOne = makeDevice({
        id: 'dev-num-one',
        name: 'Laptop (number one)',
        created_at: '2026-11-12T16:45:00+11:00',
        last_used_at: '2026-11-12T16:45:00+11:00',
        valid: 1,
      })
      const endedFalse = makeDevice({
        id: 'dev-ended-false',
        name: 'Old Pixel',
        created_at: '2026-11-01T10:00:00+11:00',
        last_used_at: '2026-11-05T12:00:00+11:00',
        valid: false,
      })
      const list = [oldestFirst, newestMissingValid, stringTrue, numericOne, endedFalse]
      serveApi({
        'GET /api/auth/me': { body: APPLICANT },
        'GET /api/devices': { body: list },
      })
      renderDevices('/devices')

      const table = await screen.findByRole('table', { name: TEXT.devicesTableCaption })
      for (const heading of [
        TEXT.devicesColumnDevice,
        TEXT.devicesColumnStatus,
        TEXT.devicesColumnSignedIn,
        TEXT.devicesColumnLastUsed,
        TEXT.devicesColumnAction,
      ]) {
        expect(within(table).getByRole('columnheader', { name: heading })).toBeTruthy()
      }

      const rows = within(table).getAllByRole('row').slice(1)
      expect(rows.map((row) => within(row).getByRole('rowheader').textContent)).toEqual(list.map((d) => d.name))

      // Untrusted HTML stays plain text and every device name is wrapped in <bdi>.
      expect(table.querySelector('img')).toBeNull()
      expect(table.querySelector('script')).toBeNull()
      for (const [index, device] of list.entries()) {
        const headerCell = within(rows[index]).getByRole('rowheader')
        const bdi = headerCell.querySelector('bdi')
        expect(bdi).toBeTruthy()
        expect(bdi.textContent).toBe(device.name)
      }

      // valid === true is Active + Revoke.
      expect(within(rows[0]).getByText(TEXT.deviceStatusActive)).toBeTruthy()
      expect(
        within(rows[0]).getByRole('button', {
          name: TEXT.deviceRevokeLabel(oldestFirst.name, '1 Oct 2026, 9:00:12 am'),
        }).textContent,
      ).toBe(TEXT.deviceRevoke)
      expect(within(rows[0]).getByText('1 Oct 2026, 9:00:12 am')).toBeTruthy()
      expect(within(rows[0]).getByText('2 Oct 2026, 11:30:45 am')).toBeTruthy()

      // Missing, 'true', and 1 are each Unknown + Revoke (never hidden as Ended).
      for (const [offset, device] of list.slice(1, 4).entries()) {
        const row = rows[offset + 1]
        expect(within(row).getByText(TEXT.deviceStatusUnknown)).toBeTruthy()
        expect(
          within(row).getByRole('button', {
            name: TEXT.deviceRevokeLabel(device.name, formatDateTime(device.created_at)),
          }).textContent,
        ).toBe(TEXT.deviceRevoke)
      }
      expect(within(rows[2]).getByText('—')).toBeTruthy()

      // valid === false is Ended + Remove.
      expect(within(rows[4]).getByText(TEXT.deviceStatusEnded)).toBeTruthy()
      expect(
        within(rows[4]).getByRole('button', {
          name: TEXT.deviceRemoveLabel(endedFalse.name, formatDateTime(endedFalse.created_at)),
        }).textContent,
      ).toBe(TEXT.deviceRemove)

      // An Unknown row opens the Revoke dialogue with <bdi> in its title and Cancel keeps the row.
      const unknownBtn = within(rows[1]).getByRole('button', {
        name: TEXT.deviceRevokeLabel(newestMissingValid.name, formatDateTime(newestMissingValid.created_at)),
      })
      unknownBtn.focus()
      fireEvent.click(unknownBtn)
      const unknownDialog = await screen.findByRole('dialog', {
        name: TEXT.deviceRevokeConfirmTitle(newestMissingValid.name),
      })
      expect(within(unknownDialog).getByRole('heading', { level: 2 }).querySelector('bdi')?.textContent).toBe(
        newestMissingValid.name,
      )
      expect(within(unknownDialog).getByRole('button', { name: TEXT.deviceRevoke })).toBeTruthy()
      expect(unknownDialog.textContent).toContain(
        `Signed in ${formatDateTime(newestMissingValid.created_at)}. ${TEXT.deviceRevokeConfirmBody}`,
      )
      fireEvent.click(within(unknownDialog).getByRole('button', { name: TEXT.deviceActionCancel }))
      expect(screen.queryByRole('dialog')).toBeNull()
      await waitFor(() => expect(document.activeElement).toBe(unknownBtn))
    })

    it('wraps a 100-character device name inside its table cell without widening the page', async () => {
      // Length matches the server's DEVICE_NAME_MAX_LENGTH in backend/apps/core/constants.py, not a front-end limit.
      const longName = 'A'.repeat(100)
      serveApi({
        'GET /api/auth/me': { body: APPLICANT },
        'GET /api/devices': { body: [makeDevice({ id: 'dev-long', name: longName })] },
      })
      renderDevices('/devices')

      const cell = await screen.findByRole('rowheader', { name: longName })
      expect(cell.textContent).toBe(longName)
      expect(cell.children).toHaveLength(1)
      const bdi = cell.querySelector('bdi')
      expect(bdi).toBeTruthy()
      expect(bdi.textContent).toBe(longName)
      expect(bdi.children).toHaveLength(0)

      const cellRules = declaredOn(cell)
      expect(cellRules['overflow-wrap']).toBe('anywhere')
      expect(cellRules['word-break']).toBe('break-word')
      expect(parseFloat(cellRules['max-width'])).toBeGreaterThan(0)

      const scrollRegion = screen.getByRole('region', { name: TEXT.devicesTableCaption })
      expect(scrollRegion.tabIndex).toBe(0)
      const regionRules = declaredOn(scrollRegion)
      expect(regionRules['overflow-x']).toBe('auto')
      expect(hidingCauses(scrollRegion)).toEqual([])
      expect(hidingCauses(cell)).toEqual([])
    })
  })

  describe('duplicate names, confirmation dialogue, double-submit guard and route boundary', () => {
    it('distinguishes duplicate device names, confirms revocation, guards double-submit and never calls phone token routes or sends Authorization', async () => {
      const firstCreated = '2026-12-01T20:15:09'
      const secondCreated = '2026-12-01T20:15:42'
      const endedCreated = '2026-11-15T14:05:33'
      const first = makeDevice({ id: 'dev-first', name: 'Pixel 8', created_at: firstCreated, last_used_at: firstCreated })
      const second = makeDevice({ id: 'dev-second/part', name: 'Pixel 8', created_at: secondCreated, last_used_at: secondCreated })
      const ended = makeDevice({ id: 'dev-ended', name: 'Old Phone', created_at: endedCreated, last_used_at: endedCreated, valid: false })
      const heldDelete = heldResponse()

      document.cookie = 'csrftoken=test-csrf-token-123; path=/'
      try {
        const answered = serveApi({
          'GET /api/auth/me': { body: APPLICANT },
          'GET /api/devices': { body: [first, second, ended] },
          'DELETE /api/devices/dev-second%2Fpart': heldDelete.route,
          'DELETE /api/devices/dev-ended': { status: 204 },
        })
        renderDevices('/devices')

        const firstLabel = 'Revoke Pixel 8, signed in 1 Dec 2026, 8:15:09 pm'
        const secondLabel = 'Revoke Pixel 8, signed in 1 Dec 2026, 8:15:42 pm'
        const endedLabel = 'Remove Old Phone, signed in 15 Nov 2026, 2:05:33 pm'
        expect(firstLabel).not.toBe(secondLabel)

        const firstBtn = await screen.findByRole('button', { name: firstLabel })
        const secondBtn = screen.getByRole('button', { name: secondLabel })
        const endedBtn = screen.getByRole('button', { name: endedLabel })

        // Opening the first device shows Signed in <formatted created_at>. first, the approved
        // revoke body verbatim, and <bdi> around the title name; Cancel sends nothing.
        firstBtn.focus()
        fireEvent.click(firstBtn)
        const firstDialog = await screen.findByRole('dialog', { name: TEXT.deviceRevokeConfirmTitle('Pixel 8') })
        expect(within(firstDialog).getByRole('heading', { level: 2 }).querySelector('bdi')?.textContent).toBe('Pixel 8')
        expect(firstDialog.textContent).toContain(
          'Signed in 1 Dec 2026, 8:15:09 pm. This device will stop reaching your account on its next request, and will need your email and password to sign in again. Anything it has already synced stays on it. For a lost or stolen phone, also change your password and erase the phone remotely.',
        )
        fireEvent.click(within(firstDialog).getByRole('button', { name: TEXT.deviceActionCancel }))
        expect(screen.queryByRole('dialog')).toBeNull()
        await waitFor(() => expect(document.activeElement).toBe(firstBtn))

        // Opening the ended device shows Signed in <formatted created_at>. + ended body; Escape cancels cleanly.
        endedBtn.focus()
        fireEvent.click(endedBtn)
        const endedDialog = await screen.findByRole('dialog', { name: TEXT.deviceRemoveConfirmTitle('Old Phone') })
        expect(within(endedDialog).getByRole('heading', { level: 2 }).querySelector('bdi')?.textContent).toBe(
          'Old Phone',
        )
        expect(endedDialog.textContent).toContain(
          'Signed in 15 Nov 2026, 2:05:33 pm. This ended device entry will be removed from the list.',
        )
        fireEvent.keyDown(document, { key: 'Escape' })
        expect(screen.queryByRole('dialog')).toBeNull()
        await waitFor(() => expect(document.activeElement).toBe(endedBtn))

        // Two presses of Confirm before the first re-render send one DELETE for dev-second%2Fpart with no body.
        secondBtn.focus()
        fireEvent.click(secondBtn)
        const secondDialog = await screen.findByRole('dialog', { name: TEXT.deviceRevokeConfirmTitle('Pixel 8') })
        expect(secondDialog.textContent).toContain('Signed in 1 Dec 2026, 8:15:42 pm.')
        const confirmBtn = within(secondDialog).getByRole('button', { name: TEXT.deviceRevoke })
        act(() => {
          confirmBtn.click()
          confirmBtn.click()
        })
        expect(answered.filter((call) => call.method === 'DELETE')).toHaveLength(1)

        const busyBtn = await within(secondDialog).findByRole('button', { name: TEXT.deviceRevoking })
        expect(within(secondDialog).getByRole('button', { name: TEXT.deviceActionCancel }).disabled).toBe(true)
        fireEvent.click(busyBtn)
        expect(answered.filter((call) => call.method === 'DELETE')).toHaveLength(1)

        heldDelete.release({ status: 204 })

        expect(await screen.findByText(TEXT.deviceRevokedTitle)).toBeTruthy()
        const revokedNotice = within(screen.getByRole('region', { name: TEXT.devicesFeedbackRegion })).getByRole('status')
        expect(revokedNotice.querySelector('bdi')?.textContent).toBe('Pixel 8')
        expect(revokedNotice.textContent).toContain(
          '“Pixel 8”, signed in 1 Dec 2026, 8:15:42 pm, has been revoked. It can no longer reach your account from its next request. Anything it has already synced stays on it.',
        )
        expect(screen.queryByRole('dialog')).toBeNull()
        expect(screen.getByRole('button', { name: firstLabel })).toBeTruthy()
        expect(screen.queryByRole('button', { name: secondLabel })).toBeNull()

        // Removing the ended device shows Device removed with <bdi> and signed-in time.
        fireEvent.click(screen.getByRole('button', { name: endedLabel }))
        const removeDialog = await screen.findByRole('dialog', { name: TEXT.deviceRemoveConfirmTitle('Old Phone') })
        fireEvent.click(within(removeDialog).getByRole('button', { name: TEXT.deviceRemove }))
        expect(await screen.findByText(TEXT.deviceRemovedTitle)).toBeTruthy()
        const removedNotice = within(screen.getByRole('region', { name: TEXT.devicesFeedbackRegion })).getByRole('status')
        expect(removedNotice.querySelector('bdi')?.textContent).toBe('Old Phone')
        expect(removedNotice.textContent).toContain(
          '“Old Phone”, signed in 15 Nov 2026, 2:05:33 pm, has been removed from the list.',
        )
        expect(screen.queryByRole('button', { name: endedLabel })).toBeNull()

        // Route & header invariants: only auth/me, GET /api/devices, and DELETE /api/devices/{id};
        // no token routes, no Authorization header, credentials 'same-origin', and X-CSRFToken on DELETE.
        expect(answered.map((call) => `${call.method} ${call.path}`)).toEqual([
          'GET /api/auth/me',
          'GET /api/devices',
          'DELETE /api/devices/dev-second%2Fpart',
          'DELETE /api/devices/dev-ended',
        ])
        for (const call of answered) {
          expect(call.path).not.toContain('/auth/device-token')
          if (call.method === 'DELETE') expect(call.body).toBeUndefined()
        }
        expect(globalThis.fetch.mock.calls.length).toBeGreaterThan(0)
        for (const [, init = {}] of globalThis.fetch.mock.calls) {
          expect(new Headers(init.headers).has('authorization')).toBe(false)
          expect(init.credentials).toBe('same-origin')
        }
        const deleteCalls = globalThis.fetch.mock.calls.filter(
          ([, init = {}]) => (init.method ?? 'GET').toUpperCase() === 'DELETE',
        )
        expect(deleteCalls).toHaveLength(2)
        for (const [, init = {}] of deleteCalls) {
          expect(new Headers(init.headers).get('X-CSRFToken')).toBe('test-csrf-token-123')
          expect(init.credentials).toBe('same-origin')
        }
      } finally {
        document.cookie = 'csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/'
      }
    })

    it('renders the empty state and focuses the feedback notice when 204 removes the last row', async () => {
      const device = makeDevice({ id: 'dev-last', name: 'Pixel 8' })
      serveApi({
        'GET /api/auth/me': { body: APPLICANT },
        'GET /api/devices': { body: [device] },
        'DELETE /api/devices/dev-last': { status: 204 },
      })
      renderDevices('/devices')

      const revokeBtn = await screen.findByRole('button', { name: /^Revoke Pixel 8/ })
      revokeBtn.focus()
      fireEvent.click(revokeBtn)
      fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRevoke }))

      expect(await screen.findByText(TEXT.deviceRevokedTitle)).toBeTruthy()
      const feedbackRegion = screen.getByRole('region', { name: TEXT.devicesFeedbackRegion })
      expect(within(feedbackRegion).getByRole('status').querySelector('bdi')?.textContent).toBe('Pixel 8')
      expect(screen.getByText(TEXT.noDevicesTitle)).toBeTruthy()
      expect(screen.getByText(TEXT.noDevices)).toBeTruthy()
      expect(screen.queryByRole('table', { name: TEXT.devicesTableCaption })).toBeNull()
      await waitFor(() => expect(document.activeElement).toBe(feedbackRegion))
    })

    it('reloads devices and refreshes auth on 404, showing the empty state when no devices remain for the same account', async () => {
      const device = makeDevice({ id: 'dev-gone', name: 'Pixel 8' })
      let devicesCalls = 0
      let meCalls = 0
      serveApi({
        'GET /api/auth/me': () => {
          meCalls += 1
          return { body: APPLICANT }
        },
        'GET /api/devices': () => {
          devicesCalls += 1
          return { body: devicesCalls === 1 ? [device] : [] }
        },
        'DELETE /api/devices/dev-gone': { status: 404, body: { detail: 'No DeviceToken matches the given query.' } },
      })
      renderDevices('/devices')

      expect(await screen.findByText('Signed in as Erin Employee')).toBeTruthy()
      fireEvent.click(await screen.findByRole('button', { name: /^Revoke Pixel 8/ }))
      fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRevoke }))

      const feedbackRegion = await screen.findByRole('region', { name: 'Device list messages' })
      const alert = within(feedbackRegion).getByRole('alert')
      expect(alert.textContent).toContain(TEXT.deviceRevokeFailed)
      expect(alert.textContent).toContain(TEXT.deviceNotFound)
      expect(alert.textContent).not.toContain(TEXT.deviceAccountChanged)
      expect(document.body.textContent).not.toContain('No DeviceToken matches the given query.')
      expect(screen.queryByRole('dialog')).toBeNull()

      await waitFor(() => {
        expect(devicesCalls).toBe(2)
        expect(meCalls).toBe(2)
      })
      expect(await screen.findByText(TEXT.noDevicesTitle)).toBeTruthy()
      expect(screen.queryByRole('table', { name: TEXT.devicesTableCaption })).toBeNull()
      await waitFor(() => expect(document.activeElement).toBe(feedbackRegion))
    })

    it('reloads devices and refreshes auth on 404, comparing accounts by id rather than name when keeping a remaining row', async () => {
      const device = makeDevice({ id: 'dev-gone', name: 'Pixel 8' })
      let devicesCalls = 0
      let meCalls = 0
      serveApi({
        'GET /api/auth/me': () => {
          meCalls += 1
          return { body: meCalls === 1 ? APPLICANT : { ...APPLICANT, name: 'Erin Renamed' } }
        },
        'GET /api/devices': () => {
          devicesCalls += 1
          return { body: [device] }
        },
        'DELETE /api/devices/dev-gone': { status: 404, body: { detail: 'No DeviceToken matches the given query.' } },
      })
      renderDevices('/devices')

      fireEvent.click(await screen.findByRole('button', { name: /^Revoke Pixel 8/ }))
      fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRevoke }))

      const feedbackRegion = await screen.findByRole('region', { name: 'Device list messages' })
      const alert = within(feedbackRegion).getByRole('alert')
      expect(alert.textContent).toContain(TEXT.deviceRevokeFailed)
      expect(alert.textContent).toContain(TEXT.deviceNotFound)
      expect(alert.textContent).not.toContain(TEXT.deviceAccountChanged)
      expect(document.body.textContent).not.toContain('No DeviceToken matches the given query.')
      expect(screen.queryByRole('dialog')).toBeNull()

      await waitFor(() => {
        expect(devicesCalls).toBe(2)
        expect(meCalls).toBe(2)
      })
      expect(await screen.findByText('Signed in as Erin Renamed')).toBeTruthy()
      expect(await screen.findByRole('rowheader', { name: 'Pixel 8' })).toBeTruthy()
      const tableRegion = screen.getByRole('region', { name: TEXT.devicesTableCaption })
      expect(feedbackRegion.compareDocumentPosition(tableRegion) & Node.DOCUMENT_POSITION_FOLLOWING).toBe(
        Node.DOCUMENT_POSITION_FOLLOWING,
      )
      await waitFor(() => expect(document.activeElement).toBe(feedbackRegion))
    })

    it('on 404 after an account switch (same name, different id), reloads the list, shows deviceAccountChanged, and focuses the feedback region', async () => {
      const firstAccountDevice = makeDevice({ id: 'dev-gone', name: 'Pixel 8' })
      const otherAccountDevice = makeDevice({ id: 'dev-other', name: 'Other Account Phone' })
      let devicesCalls = 0
      let meCalls = 0
      serveApi({
        'GET /api/auth/me': () => {
          meCalls += 1
          return {
            body: meCalls === 1 ? APPLICANT : { ...APPLICANT, id: 'user-other', name: APPLICANT.name },
          }
        },
        'GET /api/devices': () => {
          devicesCalls += 1
          return { body: devicesCalls === 1 ? [firstAccountDevice] : [otherAccountDevice] }
        },
        'DELETE /api/devices/dev-gone': { status: 404, body: { detail: 'No DeviceToken matches the given query.' } },
      })
      renderDevices('/devices')

      fireEvent.click(await screen.findByRole('button', { name: /^Revoke Pixel 8/ }))
      fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRevoke }))

      const feedbackRegion = await screen.findByRole('region', { name: 'Device list messages' })
      const alert = within(feedbackRegion).getByRole('alert')
      expect(alert.textContent).toContain(TEXT.deviceRevokeFailed)
      expect(alert.textContent).toContain(
        "You are now signed in as a different account, so this list shows that account's devices. Nothing was changed.",
      )
      expect(alert.textContent).not.toContain(TEXT.deviceNotFound)
      expect(document.body.textContent).not.toContain('No DeviceToken matches the given query.')
      expect(screen.queryByRole('dialog')).toBeNull()

      await waitFor(() => {
        expect(devicesCalls).toBe(2)
        expect(meCalls).toBe(2)
      })
      expect(await screen.findByRole('rowheader', { name: 'Other Account Phone' })).toBeTruthy()
      expect(screen.queryByRole('rowheader', { name: 'Pixel 8' })).toBeNull()
      await waitFor(() => expect(document.activeElement).toBe(feedbackRegion))
    })

    it('keeps the not-found message and shows the load-error state with Try again when the post-404 reload fails', async () => {
      const device = makeDevice({ id: 'dev-gone', name: 'Pixel 8' })
      let devicesCalls = 0
      let meCalls = 0
      serveApi({
        'GET /api/auth/me': () => {
          meCalls += 1
          return { body: APPLICANT }
        },
        'GET /api/devices': () => {
          devicesCalls += 1
          if (devicesCalls === 1) return { body: [device] }
          if (devicesCalls === 2) return { status: 500, body: { detail: 'Reload database outage' } }
          return { body: [] }
        },
        'DELETE /api/devices/dev-gone': { status: 404, body: { detail: 'No DeviceToken matches the given query.' } },
      })
      renderDevices('/devices')

      fireEvent.click(await screen.findByRole('button', { name: /^Revoke Pixel 8/ }))
      fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRevoke }))

      const feedbackRegion = await screen.findByRole('region', { name: 'Device list messages' })
      const deleteAlert = within(feedbackRegion).getByRole('alert')
      expect(deleteAlert.textContent).toContain(TEXT.deviceRevokeFailed)
      expect(deleteAlert.textContent).toContain(TEXT.deviceNotFound)
      expect(screen.queryByRole('dialog')).toBeNull()

      await waitFor(() => {
        expect(devicesCalls).toBe(2)
        expect(meCalls).toBe(2)
      })
      expect(await screen.findByText(TEXT.devicesLoadFailed)).toBeTruthy()
      expect(screen.getByText('Something went wrong. Please try again.')).toBeTruthy()
      const retryButton = screen.getByRole('button', { name: TEXT.uploadRetry })
      expect(screen.getAllByRole('alert')).toHaveLength(2)
      expect(document.body.textContent).not.toContain('Reload database outage')
      expect(within(feedbackRegion).getByRole('alert').textContent).toContain(TEXT.deviceNotFound)
      await waitFor(() => expect(document.activeElement).toBe(feedbackRegion))

      fireEvent.click(retryButton)
      await waitFor(() => expect(devicesCalls).toBe(3))
      expect(await screen.findByText(TEXT.noDevicesTitle)).toBeTruthy()
      expect(within(feedbackRegion).getByRole('alert').textContent).toContain(TEXT.deviceNotFound)
    })
  })

  describe('DELETE refusals', () => {
    it.each([
      ['45', 'in 45 seconds'],
      ['90', 'in 2 minutes'],
      [null, 'later'],
    ])(
      'handles 429 rate limits (Retry-After: %s -> %s) without leaking raw DRF text and keeps the row',
      async (retryAfter, expectedWhen) => {
        const device = makeDevice({ id: 'dev-rate', name: 'Pixel 8' })
        serveApi({
          'GET /api/auth/me': { body: APPLICANT },
          'GET /api/devices': { body: [device] },
          'DELETE /api/devices/dev-rate': {
            status: 429,
            headers: retryAfter ? { 'Retry-After': retryAfter } : {},
            body: { detail: 'Request was throttled. Expected available in 45 seconds.' },
          },
        })
        renderDevices('/devices')

        const trigger = await screen.findByRole('button', { name: /^Revoke Pixel 8/ })
        trigger.focus()
        fireEvent.click(trigger)
        fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRevoke }))

        const alert = await screen.findByRole('alert')
        expect(alert.textContent).toContain(TEXT.deviceRevokeFailed)
        expect(alert.textContent).toContain(TEXT.deviceRevokeRateLimited(expectedWhen))
        expect(document.body.textContent).not.toContain('Request was throttled')
        expect(screen.getByRole('rowheader', { name: 'Pixel 8' })).toBeTruthy()
        await waitFor(() => expect(document.activeElement).toBe(trigger))
      },
    )

    it('says the server could not be reached on a network failure, leaks no raw error text, keeps the row, and returns focus', async () => {
      const device = makeDevice({ id: 'dev-net', name: 'Pixel 8' })
      serveApi({
        'GET /api/auth/me': { body: APPLICANT },
        'GET /api/devices': { body: [device] },
        'DELETE /api/devices/dev-net': () => Promise.reject(new TypeError('Failed to fetch')),
      })
      renderDevices('/devices')

      const trigger = await screen.findByRole('button', { name: /^Revoke Pixel 8/ })
      trigger.focus()
      fireEvent.click(trigger)
      fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRevoke }))

      const alert = await screen.findByRole('alert')
      expect(alert.textContent).toContain(TEXT.deviceRevokeFailed)
      expect(alert.textContent).toContain('Could not reach the server. Check your connection and try again.')
      expect(document.body.textContent).not.toContain('Failed to fetch')
      expect(screen.getByRole('rowheader', { name: 'Pixel 8' })).toBeTruthy()
      await waitFor(() => expect(document.activeElement).toBe(trigger))
    })

    it('treats 403 on DELETE as stale CSRF, shows page-out-of-date message without reading detail, keeps row, returns focus, renews via refresh, and lets retry succeed', async () => {
      const activeDevice = makeDevice({ id: 'dev-csrf', name: 'Pixel 8' })
      const endedDevice = makeDevice({ id: 'dev-csrf-ended', name: 'Old Phone', valid: false })
      let meCalls = 0
      let devicesCalls = 0
      let activeDeletes = 0

      document.cookie = 'csrftoken=stale-csrf; path=/'
      try {
        serveApi({
          'GET /api/auth/me': () => {
            meCalls += 1
            if (meCalls >= 2) document.cookie = 'csrftoken=fresh-csrf; path=/'
            return { body: APPLICANT }
          },
          'GET /api/devices': () => {
            devicesCalls += 1
            return { body: [activeDevice, endedDevice] }
          },
          'DELETE /api/devices/dev-csrf': () => {
            activeDeletes += 1
            return activeDeletes === 1
              ? { status: 403, body: { detail: 'CSRF Failed: CSRF token missing.' } }
              : { status: 204 }
          },
          'DELETE /api/devices/dev-csrf-ended': { status: 403, body: {} },
        })
        renderDevices('/devices')

        const activeTrigger = await screen.findByRole('button', { name: /^Revoke Pixel 8/ })
        activeTrigger.focus()
        fireEvent.click(activeTrigger)
        fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRevoke }))

        const alert = await screen.findByRole('alert')
        expect(screen.queryByRole('dialog')).toBeNull()
        expect(alert.textContent).toContain(TEXT.deviceRevokeFailed)
        expect(alert.textContent).toContain('This page is out of date. Reload it and try again.')
        expect(alert.textContent).not.toContain(TEXT.deviceAccountChanged)
        expect(document.body.textContent).not.toContain('CSRF Failed')
        expect(document.body.textContent).not.toContain('You do not have permission to do that.')
        expect(screen.getByRole('rowheader', { name: 'Pixel 8' })).toBeTruthy()
        await waitFor(() => expect(document.activeElement).toBe(activeTrigger))
        await waitFor(() => expect(meCalls).toBe(2))
        expect(devicesCalls).toBe(1)

        // Ended device 403 with empty body shows the same message under Remove failed (decided by status alone).
        const endedTrigger = screen.getByRole('button', { name: /^Remove Old Phone/ })
        endedTrigger.focus()
        fireEvent.click(endedTrigger)
        fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRemove }))

        await screen.findByText(TEXT.deviceRemoveFailed)
        const endedAlert = screen.getByRole('alert')
        expect(screen.queryByRole('dialog')).toBeNull()
        expect(endedAlert.textContent).toContain(TEXT.deviceRemoveFailed)
        expect(endedAlert.textContent).toContain('This page is out of date. Reload it and try again.')
        expect(endedAlert.textContent).not.toContain(TEXT.deviceAccountChanged)
        expect(screen.getByRole('rowheader', { name: 'Old Phone' })).toBeTruthy()
        await waitFor(() => expect(document.activeElement).toBe(endedTrigger))
        await waitFor(() => expect(meCalls).toBe(3))
        expect(devicesCalls).toBe(1)

        // Second attempt on Active device uses the renewed CSRF cookie and succeeds.
        activeTrigger.focus()
        fireEvent.click(activeTrigger)
        fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRevoke }))

        expect(await screen.findByText(TEXT.deviceRevokedTitle)).toBeTruthy()
        expect(screen.queryByRole('rowheader', { name: 'Pixel 8' })).toBeNull()
        expect(screen.getByRole('rowheader', { name: 'Old Phone' })).toBeTruthy()

        const csrfDeletes = globalThis.fetch.mock.calls.filter(
          ([url, init = {}]) =>
            (init.method ?? 'GET').toUpperCase() === 'DELETE' && String(url).endsWith('/devices/dev-csrf'),
        )
        expect(csrfDeletes).toHaveLength(2)
        expect(new Headers(csrfDeletes[0][1].headers).get('X-CSRFToken')).toBe('stale-csrf')
        expect(new Headers(csrfDeletes[1][1].headers).get('X-CSRFToken')).toBe('fresh-csrf')
      } finally {
        document.cookie = 'csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/'
      }
    })

    it('on 403 after an account switch, reloads the list, shows deviceAccountChanged under the failure title, and focuses the feedback region', async () => {
      const endedDevice = makeDevice({ id: 'dev-ended-old', name: 'Old Phone', valid: false })
      const adminDevice = makeDevice({ id: 'dev-admin', name: 'Admin Phone' })
      let meCalls = 0
      let devicesCalls = 0
      serveApi({
        'GET /api/auth/me': () => {
          meCalls += 1
          return { body: meCalls === 1 ? APPLICANT : ADMINISTRATOR }
        },
        'GET /api/devices': () => {
          devicesCalls += 1
          return { body: devicesCalls === 1 ? [endedDevice] : [adminDevice] }
        },
        'DELETE /api/devices/dev-ended-old': {
          status: 403,
          body: { detail: 'CSRF Failed: CSRF token from a different session.' },
        },
      })
      renderDevices('/devices')

      fireEvent.click(await screen.findByRole('button', { name: /^Remove Old Phone/ }))
      fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRemove }))

      const feedbackRegion = await screen.findByRole('region', { name: 'Device list messages' })
      const alert = within(feedbackRegion).getByRole('alert')
      expect(alert.textContent).toContain(TEXT.deviceRemoveFailed)
      expect(alert.textContent).toContain(
        "You are now signed in as a different account, so this list shows that account's devices. Nothing was changed.",
      )
      expect(alert.textContent).not.toContain(TEXT.devicePageOutOfDate)
      expect(document.body.textContent).not.toContain('CSRF Failed')
      expect(screen.queryByRole('dialog')).toBeNull()

      await waitFor(() => {
        expect(meCalls).toBe(2)
        expect(devicesCalls).toBe(2)
      })
      expect(await screen.findByText('Signed in as Ada Administrator')).toBeTruthy()
      expect(await screen.findByRole('rowheader', { name: 'Admin Phone' })).toBeTruthy()
      expect(screen.queryByRole('rowheader', { name: 'Old Phone' })).toBeNull()
      await waitFor(() => expect(document.activeElement).toBe(feedbackRegion))
    })

    it('handles 500 server failure and 401 session expiry on DELETE', async () => {
      const device = makeDevice({ id: 'dev-err', name: 'Pixel 8' })
      let reply = { status: 500, body: { detail: 'Database error' } }
      serveApi({
        'GET /api/auth/me': { body: APPLICANT },
        'GET /api/devices': { body: [device] },
        'DELETE /api/devices/dev-err': () => reply,
        // Signed out by the 401 at the end, the page asks the policy once (CR-07).
        ...REGISTRATION_CLOSED_POLICY,
      })
      renderDevices('/devices')

      const trigger = await screen.findByRole('button', { name: /^Revoke Pixel 8/ })
      trigger.focus()
      fireEvent.click(trigger)
      fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRevoke }))

      const alert = await screen.findByRole('alert')
      expect(alert.textContent).toContain('Something went wrong. Please try again.')
      expect(document.body.textContent).not.toContain('Database error')
      expect(screen.getByRole('rowheader', { name: 'Pixel 8' })).toBeTruthy()

      reply = NOT_SIGNED_IN
      fireEvent.click(screen.getByRole('button', { name: /^Revoke Pixel 8/ }))
      fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: TEXT.deviceRevoke }))

      expect(await screen.findByText(TEXT.sessionExpired)).toBeTruthy()
      await waitFor(() => expect(LOCATION.current.pathname).toBe('/login'))
    })
  })
})
