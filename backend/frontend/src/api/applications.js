/**
 * Application endpoints (CR-01 / CR-08), per backend/docs/api-contract.md.
 * Thin wrappers over the one API client; no fetch and no XMLHttpRequest here.
 */
import { get, post } from './client.js'

/**
 * The 409 `code` POST /api/applications answers when the caller already holds
 * `MAXIMUM_APPLICATIONS_PER_OWNER`. Branched on by `error.code`, never shown.
 */
export const TOO_MANY_APPLICATIONS_CODE = 'too_many_applications'

/**
 * `GET /api/applications` — every application owned by the signed-in caller,
 * newest first by `created_at` then `application_id`, without contacts or
 * history. Neither paginated nor throttled; 401 when signed out.
 */
export function listApplications(options = {}) {
  return get('/applications', options)
}

/**
 * `POST /api/applications` — creates a new application for the signed-in user.
 *
 * `status` is omitted so the server creates every new application as Draft and
 * writes its first status event. Optional text fields are sent as strings
 * (`""` when empty, never `null`); optional dates are sent as `YYYY-MM-DD` or
 * `null` (never `""`). `owner` / `owner_id` is never sent.
 *
 * Refusals per the contract: 401; 403 (CSRF); 429 (`applications` throttle with
 * `Retry-After`); 409 (`code: "too_many_applications"`); 400 field errors.
 */
export function createApplication(values, options = {}) {
  const body = {
    role_title: String(values.role_title ?? '').trim(),
    employer: String(values.employer ?? '').trim(),
    role_type: String(values.role_type ?? '').trim(),
    source: typeof values.source === 'string' ? values.source : '',
    source_url: String(values.source_url ?? '').trim(),
    applied_on: values.applied_on ? String(values.applied_on).trim() || null : null,
    closes_on: values.closes_on ? String(values.closes_on).trim() || null : null,
    next_step: typeof values.next_step === 'string' ? values.next_step : '',
    next_step_due: values.next_step_due ? String(values.next_step_due).trim() || null : null,
    resume_version_label: String(values.resume_version_label ?? '').trim(),
    notes: typeof values.notes === 'string' ? values.notes : '',
  }
  return post('/applications', body, options)
}
