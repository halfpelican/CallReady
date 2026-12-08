import { createContext } from 'react'

/**
 * What the web app knows of whether this server takes new accounts (CR-07, C-06, S3-3):
 *
 * - `checking`: no answer yet. Nothing has been asked, or the first read, or a retry after a
 *   failure, is in flight.
 * - `open`: `GET /api/auth/lockout-policy` said `registration_open: true`.
 * - `closed`: it said anything else, the field missing included, or the register route answered
 *   403 `registration_closed`.
 * - `failed`: the read failed, so the app does not know.
 */
export const REGISTRATION = Object.freeze({
  checking: 'checking',
  open: 'open',
  closed: 'closed',
  failed: 'failed',
})

/**
 * Shape: { status, policy, check, markClosed } (src/auth/RegistrationProvider.jsx).
 * `status` is one of REGISTRATION; `policy` is the last successful reply of GET
 * /api/auth/lockout-policy, or null: null before any reply has arrived, and null again after a
 * successful reply that is not an object. A read that fails leaves it as it was. `check()` asks
 * the route, sharing a read already in flight, and
 * resolves with the reply, or null when the read failed; it never rejects. `markClosed()` records
 * the register route's 403 `registration_closed`.
 */
export const RegistrationContext = createContext(null)
