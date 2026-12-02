/**
 * Application endpoints (CR-01 / CR-08), per backend/docs/api-contract.md.
 * Thin wrappers over the one API client; no fetch and no XMLHttpRequest here.
 */
import { del, get, patch, post } from './client.js'
import {
  normaliseApplicationFields,
  normaliseContactScalarFields,
  normalisePhoneRows,
} from '../utils/applications.js'

/**
 * The 409 `code` POST /api/applications answers when the caller already holds
 * `MAXIMUM_APPLICATIONS_PER_OWNER`. Branched on by `error.code`, never shown.
 */
export const TOO_MANY_APPLICATIONS_CODE = 'too_many_applications'
/** The 400 `code` PATCH /api/applications/{id} answers if `status` is sent. */
export const STATUS_ROUTE_CODE = 'use_status_route'
/** The 409 `code` POST /api/applications/{id}/status answers at the history cap. */
export const TOO_MANY_STATUS_CHANGES_CODE = 'too_many_status_changes'
/** The 409 `code` POST /api/applications/{id}/contacts answers at the contact cap. */
export const TOO_MANY_CONTACTS_CODE = 'too_many_contacts'
/** The 409 `code` POST /api/applications/{id}/status answers when Applied lacks a job ad. */
export const JOB_AD_REQUIRED_CODE = 'job_ad_required'

/**
 * `GET /api/applications` — every application owned by the signed-in caller,
 * newest first by `created_at` then `application_id`, without contacts or
 * history. Neither paginated nor throttled; 401 when signed out.
 */
export function listApplications(options = {}) {
  return get('/applications', options)
}

/**
 * `GET /api/applications/{application_id}` — full application detail including
 * status history and contacts with normalised phone numbers; 404 when missing
 * or owned by another user.
 */
export function fetchApplication(applicationId, options = {}) {
  return get(`/applications/${encodeURIComponent(applicationId)}`, options)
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
  return post('/applications', normaliseApplicationFields(values), options)
}

/**
 * `PATCH /api/applications/{application_id}` — updates changed editable fields.
 * Never includes `status`, `owner`, or `owner_id`.
 */
export function updateApplication(applicationId, changes, options = {}) {
  const body = {}
  for (const [key, value] of Object.entries(changes ?? {})) {
    if (key === 'status' || key === 'owner' || key === 'owner_id') continue
    body[key] = value
  }
  return patch(`/applications/${encodeURIComponent(applicationId)}`, body, options)
}

/** `DELETE /api/applications/{application_id}` — permanently removes an application. */
export function deleteApplication(applicationId, options = {}) {
  return del(`/applications/${encodeURIComponent(applicationId)}`, options)
}

/**
 * `POST /api/applications/{application_id}/status` — transitions status via the
 * dedicated status route and records a status event.
 */
export function changeApplicationStatus(applicationId, status, options = {}) {
  return post(`/applications/${encodeURIComponent(applicationId)}/status`, { status }, options)
}

/**
 * `POST /api/applications/{application_id}/contacts` — creates a contact,
 * sending phone rows 1-to-1 with the form so 0-based errors land accurately.
 */
export function createContact(applicationId, values, phoneRows, options = {}) {
  const body = {
    ...normaliseContactScalarFields(values),
    phone_numbers: normalisePhoneRows(phoneRows),
  }
  return post(`/applications/${encodeURIComponent(applicationId)}/contacts`, body, options)
}

/**
 * `PATCH /api/applications/{application_id}/contacts/{contact_id}` — updates
 * changed scalar keys and, only when modified, replaces `phone_numbers`.
 */
export function updateContact(applicationId, contactId, changes, options = {}) {
  return patch(
    `/applications/${encodeURIComponent(applicationId)}/contacts/${encodeURIComponent(contactId)}`,
    changes,
    options,
  )
}

/** `DELETE /api/applications/{application_id}/contacts/{contact_id}` — deletes a contact. */
export function deleteContact(applicationId, contactId, options = {}) {
  return del(`/applications/${encodeURIComponent(applicationId)}/contacts/${encodeURIComponent(contactId)}`, options)
}
