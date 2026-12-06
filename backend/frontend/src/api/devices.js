/**
 * Device-token session endpoints (CR-06 / S7-1f), per backend/docs/api-contract.md
 * ("CallReady — CR-06 device tokens"). Thin wrappers over the one API client;
 * session cookie + CSRF only, never a phone Bearer token and never the token
 * sign-in or self-revoke routes.
 */
import { del, get } from './client.js'

/**
 * `GET /api/devices` — the signed-in caller's own device tokens (newest first
 * by `created_at`, then by `id`, live and dead alike). Neither paginated nor
 * throttled; 401 without a valid session.
 */
export function listDevices(options = {}) {
  return get('/devices', options)
}

/**
 * `DELETE /api/devices/{id}` — revokes and deletes one of the signed-in caller's
 * own device tokens, with `X-CSRFToken`. 204 on success; 401 when signed out;
 * 403 on CSRF failure; 429 past the `devices` rate; 404 when missing or owned
 * by another account.
 */
export function revokeDevice(deviceId, options = {}) {
  return del(`/devices/${encodeURIComponent(deviceId)}`, options)
}
