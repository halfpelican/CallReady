/**
 * CR-02 / CR-08 (S7-1d): Documents, Calls & interviews, upload, pasted TXT ad
 * and "Mark as applied" 3-step flow on `/applications/:applicationId`.
 *
 * Uses synthetic data only (including a fictional employer in pasted job ads)
 * and exercises the full App shell against `serveApi`.
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { useLayoutEffect } from 'react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import {
  COVER_LETTER_ALREADY_LINKED_CODE,
  DOCUMENT_ALREADY_LINKED_CODE,
  JOB_AD_ALREADY_LINKED_CODE,
  JOB_AD_REQUIRED_CODE,
  MEETING_ALREADY_LINKED_CODE,
  RESUME_ALREADY_LINKED_CODE,
  SNAPSHOT_LOCKED_CODE,
  TOO_MANY_DOCUMENTS_CODE,
  TOO_MANY_MEETINGS_CODE,
  TOO_MANY_STATUS_CHANGES_CODE,
} from '../src/api/applications.js'
import { INGESTION_IN_FLIGHT_CODE } from '../src/api/ingestion.js'
import App from '../src/App.jsx'
import {
  APPLICATION_DOCUMENT_JOB_AD,
  APPLICATION_DOCUMENT_KINDS,
  DOCUMENT_STATUS,
  ROLES,
  TEXT,
  VALIDATION,
} from '../src/constants.js'
import {
  canUnlinkDocument,
  defaultDocumentKindFor,
  documentHasExtractedText,
  documentKindLabel,
  isSnapshotKind,
  safeJobAdFilename,
  snapshotKindAlreadyLinkedMessage,
  sortLinkedDocuments,
  sortLinkedMeetings,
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

const SYNTHETIC_AD_TEXT =
  'Example Harbour Analytics Pty Ltd is recruiting a Graduate Data Analyst in Melbourne. ' +
  'Responsibilities include preparing weekly reporting packs, querying SQL warehouses, ' +
  'maintaining data quality checks, collaborating with operations teams, and presenting ' +
  'clear findings to stakeholders throughout the graduate rotation program.'

function makeDocumentItem(overrides = {}) {
  return {
    doc_id: 'doc-1',
    title: 'Synthetic Job Ad: Graduate Analyst',
    file_type: 'pdf',
    status: DOCUMENT_STATUS.indexed,
    uploaded_at: '2026-11-20T09:15:00+11:00',
    department: '',
    visible_to_roles: [ROLES.employee, ROLES.administrator],
    file_size_bytes: 1200,
    uploaded_by: 'erin@example.com',
    ...overrides,
  }
}

function makeLinkedDocument(overrides = {}) {
  return {
    document_id: 'doc-1',
    title: 'Synthetic Job Ad: Graduate Analyst',
    file_type: 'pdf',
    status: DOCUMENT_STATUS.indexed,
    kind: 'job_ad',
    linked_at: '2026-11-20T09:18:02+11:00',
    ...overrides,
  }
}

function makeMeetingItem(overrides = {}) {
  return {
    meeting_id: 'mtg-1',
    title: 'Synthetic Phone Screen',
    meeting_date: '2026-11-25',
    status: DOCUMENT_STATUS.indexed,
    created_at: '2026-11-25T16:30:00+11:00',
    visible_to_roles: [ROLES.employee, ROLES.administrator],
    attendees: ['erin@example.com'],
    ...overrides,
  }
}

function makeLinkedMeeting(overrides = {}) {
  return {
    meeting_id: 'mtg-1',
    title: 'Synthetic Phone Screen',
    meeting_date: '2026-11-25',
    linked_at: '2026-11-25T16:40:00+11:00',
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
    applied_on: null,
    closes_on: '2026-12-15',
    next_step: 'Prepare screening notes.',
    next_step_due: '2026-12-05',
    resume_version_label: 'Data v2',
    notes: '',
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
    contacts: [],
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

function sectionNamed(headingText) {
  return screen.getByRole('heading', { level: 2, name: headingText }).closest('section')
}

function summaryParagraphs(wrap) {
  return [...wrap.querySelectorAll('p')].map((p) => p.textContent)
}

describe('CR-02 / S7-1d helpers: extracted text, kinds, lock rules and contract sorting', () => {
  it('identifies usable extracted-text statuses, snapshot kinds and unlock rules', () => {
    expect(documentHasExtractedText(DOCUMENT_STATUS.indexed)).toBe(true)
    expect(documentHasExtractedText(DOCUMENT_STATUS.partiallyIndexed)).toBe(true)
    expect(documentHasExtractedText(DOCUMENT_STATUS.indexingFailed)).toBe(true)
    expect(documentHasExtractedText(DOCUMENT_STATUS.extractionFailed)).toBe(false)
    expect(documentHasExtractedText(DOCUMENT_STATUS.insufficientContent)).toBe(false)
    expect(documentHasExtractedText(DOCUMENT_STATUS.tooLargeToIndex)).toBe(false)
    expect(documentHasExtractedText(DOCUMENT_STATUS.processing)).toBe(false)

    expect(isSnapshotKind('job_ad')).toBe(true)
    expect(isSnapshotKind('resume')).toBe(true)
    expect(isSnapshotKind('cover_letter')).toBe(true)
    expect(isSnapshotKind('other')).toBe(false)
    expect(isSnapshotKind('')).toBe(false)
    expect(isSnapshotKind('legacy_kind')).toBe(false)

    expect(canUnlinkDocument('job_ad', 'Draft')).toBe(true)
    expect(canUnlinkDocument('resume', 'Applied')).toBe(false)
    expect(canUnlinkDocument('other', 'Applied')).toBe(true)
    expect(canUnlinkDocument('', 'Applied')).toBe(true)
    expect(canUnlinkDocument('legacy_kind', 'Interview')).toBe(true)

    expect(documentKindLabel('job_ad')).toBe('Job ad')
    expect(documentKindLabel('')).toBe('Other')
    expect(documentKindLabel('legacy_kind')).toBe('Other')
    expect(documentKindLabel('constructor')).toBe('Other')
  })

  it('sortLinkedDocuments sorts by kind (blank/unknown last), instant linked_at, and code-point document_id', () => {
    const sorted = sortLinkedDocuments([
      makeLinkedDocument({ document_id: 'doc-unknown', kind: 'legacy', linked_at: '2026-11-01T00:00:00Z' }),
      makeLinkedDocument({ document_id: 'doc-blank', kind: '', linked_at: '2026-11-01T00:00:00Z' }),
      makeLinkedDocument({ document_id: 'a-id', kind: 'other', linked_at: '2026-11-20T09:00:00+00:00' }),
      makeLinkedDocument({ document_id: 'B-id', kind: 'other', linked_at: '2026-11-20T09:00:00+00:00' }),
      // 10:00+11:00 equals 23:00Z on 19 Nov, which is BEFORE 09:00Z on 20 Nov despite "10" > "09".
      makeLinkedDocument({ document_id: 'doc-earlier-instant', kind: 'other', linked_at: '2026-11-20T10:00:00+11:00' }),
      makeLinkedDocument({ document_id: 'doc-cover', kind: 'cover_letter', linked_at: '2026-11-22T09:00:00Z' }),
      makeLinkedDocument({ document_id: 'doc-resume', kind: 'resume', linked_at: '2026-11-23T09:00:00Z' }),
      makeLinkedDocument({ document_id: 'doc-ad', kind: 'job_ad', linked_at: '2026-11-24T09:00:00Z' }),
    ])

    expect(sorted.map((item) => item.document_id)).toEqual([
      'doc-ad',
      'doc-resume',
      'doc-cover',
      'doc-earlier-instant',
      // Code-point comparison puts uppercase 'B' before lowercase 'a'.
      'B-id',
      'a-id',
      // Same kind rank (after 'other') and same instant -> code-point document_id tie-break.
      'doc-blank',
      'doc-unknown',
    ])
  })

  it('sortLinkedMeetings sorts by meeting_date ascending, instant linked_at, and code-point meeting_id', () => {
    const sorted = sortLinkedMeetings([
      makeLinkedMeeting({ meeting_id: 'a-mtg', meeting_date: '2026-11-25', linked_at: '2026-11-25T10:00:00Z' }),
      makeLinkedMeeting({ meeting_id: 'B-mtg', meeting_date: '2026-11-25', linked_at: '2026-11-25T10:00:00Z' }),
      // 12:00+11:00 == 01:00Z (earlier instant than 10:00Z despite "12" > "10").
      makeLinkedMeeting({ meeting_id: 'mtg-tz', meeting_date: '2026-11-25', linked_at: '2026-11-25T12:00:00+11:00' }),
      makeLinkedMeeting({ meeting_id: 'mtg-earliest', meeting_date: '2026-11-21', linked_at: '2026-11-26T09:00:00Z' }),
    ])

    expect(sorted.map((item) => item.meeting_id)).toEqual([
      'mtg-earliest',
      'mtg-tz',
      'B-mtg',
      'a-mtg',
    ])
  })

  it('builds safe .txt filenames and defaults link kind to the first unlinked snapshot kind', () => {
    expect(safeJobAdFilename('Graduate Data Analyst — job ad')).toBe('job-ad-graduate-data-analyst-job-ad.txt')
    expect(safeJobAdFilename('con')).toBe('job-ad-con.txt')
    expect(safeJobAdFilename('   ---   ')).toBe('job-ad.txt')

    expect(snapshotKindAlreadyLinkedMessage('job_ad')).toBe(TEXT.applicationJobAdAlreadyLinked)
    expect(snapshotKindAlreadyLinkedMessage('resume')).toBe(TEXT.applicationResumeAlreadyLinked)
    expect(snapshotKindAlreadyLinkedMessage('cover_letter')).toBe(TEXT.applicationCoverLetterAlreadyLinked)
    expect(snapshotKindAlreadyLinkedMessage('other')).toBeNull()

    expect(defaultDocumentKindFor([])).toBe(APPLICATION_DOCUMENT_JOB_AD)
    expect(defaultDocumentKindFor([{ kind: 'job_ad' }])).toBe('resume')
    expect(defaultDocumentKindFor([{ kind: 'job_ad' }, { kind: 'resume' }])).toBe('cover_letter')
    expect(
      defaultDocumentKindFor([{ kind: 'job_ad' }, { kind: 'resume' }, { kind: 'cover_letter' }]),
    ).toBe('other')
  })

  it('keeps applicationDocumentKinds keys equal to APPLICATION_DOCUMENT_KINDS and avoids "current" in already-linked texts', () => {
    expect(Object.keys(TEXT.applicationDocumentKinds)).toEqual(APPLICATION_DOCUMENT_KINDS)
    for (const msg of [
      TEXT.applicationJobAdAlreadyLinked,
      TEXT.applicationResumeAlreadyLinked,
      TEXT.applicationCoverLetterAlreadyLinked,
      TEXT.applicationDocumentAlreadyLinked,
      TEXT.applicationMeetingAlreadyLinked,
    ]) {
      expect(msg).not.toMatch(/current/i)
    }
  })
})

describe('CR-02 / S7-1d Step 1: Documents section (existing-item link & unlink)', () => {
  it('displays linked documents in contract order, warns on unusable job_ad, handles blank/unknown kinds safely, and enforces Draft lock', async () => {
    const detail = makeDetail({
      status: 'Applied',
      documents: [
        makeLinkedDocument({
          document_id: 'doc-unknown',
          title: 'Legacy Appendix',
          file_type: 'txt',
          status: DOCUMENT_STATUS.indexed,
          kind: 'portfolio_extra',
          linked_at: '2026-11-18T10:00:00+11:00',
        }),
        makeLinkedDocument({
          document_id: 'doc-blank',
          title: 'Unclassified File',
          file_type: 'txt',
          status: DOCUMENT_STATUS.indexed,
          kind: '',
          linked_at: '2026-11-17T10:00:00+11:00',
        }),
        makeLinkedDocument({
          document_id: 'doc-ad',
          title: '<img src=x> Broken Scan Job Ad',
          file_type: 'pdf',
          status: DOCUMENT_STATUS.extractionFailed,
          kind: 'job_ad',
          linked_at: '2026-11-20T09:18:02+11:00',
        }),
        makeLinkedDocument({
          document_id: 'doc-other',
          title: 'Portfolio Notes',
          file_type: 'docx',
          status: DOCUMENT_STATUS.insufficientContent,
          kind: 'other',
          linked_at: '2026-11-19T08:00:00+11:00',
        }),
      ],
    })

    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: detail },
    })

    renderDetail('/applications/app-1')
    await screen.findByRole('heading', { level: 1, name: 'Graduate Data Analyst' })

    const section = sectionNamed(TEXT.applicationDocumentsHeading)
    const rows = within(section).getAllByRole('listitem')
    expect(rows).toHaveLength(4)
    expect(document.querySelector('img')).toBeNull()

    // Order: job_ad first, then other, then blank (2026-11-17), then unknown (2026-11-18).
    expect(within(rows[0]).getByRole('link', { name: '<img src=x> Broken Scan Job Ad' }).getAttribute('href')).toBe(
      '/documents/doc-ad',
    )
    expect(rows[0].textContent).toContain('Job ad')
    expect(rows[0].textContent).toContain(DOCUMENT_STATUS.extractionFailed)
    expect(rows[0].textContent).toContain(formatDate('2026-11-20T09:18:02+11:00'))
    expect(rows[0].textContent).toContain(TEXT.applicationJobAdNoTextWarning)
    expect(within(rows[0]).queryByRole('button', { name: /Remove/ })).toBeNull()
    expect(rows[0].textContent).toContain(TEXT.applicationDocumentLockedNote)

    // Non-job_ad with Insufficient content must not show job_ad Applied warning.
    expect(within(rows[1]).getByRole('link', { name: 'Portfolio Notes' }).getAttribute('href')).toBe('/documents/doc-other')
    expect(rows[1].textContent).not.toContain(TEXT.applicationJobAdNoTextWarning)
    expect(within(rows[1]).getByRole('button', { name: TEXT.applicationDocumentRemoveLabel('Portfolio Notes') })).toBeTruthy()

    // Blank and unknown kinds fall back to Other label, sort last, and allow Remove outside Draft.
    expect(rows[2].textContent).toContain('Other')
    expect(within(rows[2]).getByRole('link', { name: 'Unclassified File' })).toBeTruthy()
    expect(within(rows[2]).getByRole('button', { name: TEXT.applicationDocumentRemoveLabel('Unclassified File') })).toBeTruthy()

    expect(rows[3].textContent).toContain('Other')
    expect(within(rows[3]).getByRole('link', { name: 'Legacy Appendix' })).toBeTruthy()
    expect(within(rows[3]).getByRole('button', { name: TEXT.applicationDocumentRemoveLabel('Legacy Appendix') })).toBeTruthy()

    // Initial load never calls GET /api/documents until Link a document is clicked.
    cleanup()
    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': {
        body: makeDetail({
          status: 'Draft',
          documents: [
            makeLinkedDocument({ document_id: 'doc-indexing-failed', status: DOCUMENT_STATUS.indexingFailed, kind: 'job_ad' }),
          ],
        }),
      },
    })
    renderDetail('/applications/app-1')
    const draftSection = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
    const draftRow = within(draftSection).getByRole('listitem')
    expect(draftRow.textContent).not.toContain(TEXT.applicationJobAdNoTextWarning)
    expect(within(draftRow).getByRole('button', { name: TEXT.applicationDocumentRemoveLabel('Synthetic Job Ad: Graduate Analyst') })).toBeTruthy()
    expect(answered.filter((call) => call.path === '/api/documents')).toHaveLength(0)
  })

  it('lazily loads documents on Link a document, retries load failure, omits already-linked items, shows pre-submit warnings, proves sorted insert before other, and unlinks cleanly', async () => {
    let docListReply = () => ({ status: 500, body: { detail: 'List DB error' } })
    let linkReply = heldResponse()
    let unlinkReply = heldResponse()

    const alreadyLinkedOther = makeLinkedDocument({
      document_id: 'doc-existing-other',
      title: 'Existing Portfolio',
      file_type: 'pdf',
      status: DOCUMENT_STATUS.indexed,
      kind: 'other',
      linked_at: '2026-11-20T08:00:00+11:00',
    })

    const detail = makeDetail({
      status: 'Interview',
      documents: [alreadyLinkedOther],
    })

    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: detail },
      'GET /api/documents': () => docListReply(),
      'POST /api/applications/app-1/documents': () => linkReply.route(),
      'DELETE /api/applications/app-1/documents/doc-existing-other': () => unlinkReply.route(),
    })

    renderDetail('/applications/app-1')
    const section = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))

    // Opening lazily calls GET /api/documents and shows Retry on failure.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    expect(await within(section).findByText(TEXT.applicationDocumentsListFailed)).toBeTruthy()
    expect(document.body.textContent).not.toContain('List DB error')
    expect(document.body.textContent).not.toContain(TEXT.visibilityFixed)

    // Retry loads documents; alreadyLinkedOther (matched via doc_id vs document_id) is omitted from picker.
    docListReply = () => ({
      body: [
        makeDocumentItem({ doc_id: 'doc-existing-other', title: 'Existing Portfolio', status: DOCUMENT_STATUS.indexed }),
        makeDocumentItem({
          doc_id: 'doc-unextracted',
          title: 'Scanned Handout',
          status: DOCUMENT_STATUS.extractionFailed,
        }),
        makeDocumentItem({
          doc_id: 'doc-resume-2',
          title: 'Synthetic Resume v2',
          status: DOCUMENT_STATUS.indexed,
        }),
      ],
    })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.uploadRetry }))

    const docSelect = await within(section).findByRole('combobox', { name: TEXT.applicationDocumentSelectLabel })
    expect(within(section).getByText(TEXT.applicationLinkVisibilityNote)).toBeTruthy()
    expect(within(section).queryByText(TEXT.visibilityFixed)).toBeNull()
    expect([...docSelect.options].map((opt) => opt.value)).toEqual(['', 'doc-unextracted', 'doc-resume-2'])

    // Pre-submit Change 3c notes: snapshot kind outside Draft shows lock warning; job_ad + unextracted shows Applied warning.
    const kindSelect = within(section).getByRole('combobox', { name: TEXT.applicationDocumentKindLabel })
    expect(kindSelect.value).toBe('job_ad')
    expect(within(section).getByText(TEXT.applicationDocumentLockWarning)).toBeTruthy()

    // Submitting without choosing a document triggers client validation and focuses form error summary.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    expect(await within(section).findByText(VALIDATION.applicationDocumentRequired)).toBeTruthy()
    const validationSummary = within(section).getByText(TEXT.checkHighlightedFields).closest('.applications-form__summary')
    expect(summaryParagraphs(validationSummary)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.checkHighlightedFields,
    ])
    await waitFor(() => expect(document.activeElement).toBe(validationSummary))

    fireEvent.change(docSelect, { target: { value: 'doc-resume-2' } })
    expect(within(section).queryByText(TEXT.applicationJobAdPickerNoTextWarning)).toBeNull()

    fireEvent.change(docSelect, { target: { value: 'doc-unextracted' } })
    expect(within(section).getByText(TEXT.applicationJobAdPickerNoTextWarning)).toBeTruthy()

    // Switching kind to 'other' hides Draft lock warning and job_ad Applied warning.
    fireEvent.change(kindSelect, { target: { value: 'other' } })
    expect(within(section).queryByText(TEXT.applicationDocumentLockWarning)).toBeNull()
    expect(within(section).queryByText(TEXT.applicationJobAdPickerNoTextWarning)).toBeNull()

    // Cancel closes the form and returns focus to Link a document button.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationEditCancel }))
    expect(within(section).queryByRole('combobox', { name: TEXT.applicationDocumentSelectLabel })).toBeNull()
    await waitFor(() =>
      expect(document.activeElement).toBe(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen })),
    )

    // Re-open, link Synthetic Resume v2 as 'resume' with double-submit guard; sorted insert places resume BEFORE other!
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    const activeKind = await within(section).findByRole('combobox', { name: TEXT.applicationDocumentKindLabel })
    const activeDoc = await within(section).findByRole('combobox', { name: TEXT.applicationDocumentSelectLabel })
    fireEvent.change(activeKind, { target: { value: 'resume' } })
    fireEvent.change(activeDoc, { target: { value: 'doc-resume-2' } })

    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinking }))
    expect(answered.filter((call) => call.method === 'POST' && call.path.endsWith('/documents'))).toHaveLength(1)
    expect(answered.at(-1).body).toEqual({ document: 'doc-resume-2', kind: 'resume' })

    const createdResume = makeLinkedDocument({
      document_id: 'doc-resume-2',
      title: 'Synthetic Resume v2',
      file_type: 'pdf',
      status: DOCUMENT_STATUS.indexed,
      kind: 'resume',
      // Later timestamp than Existing Portfolio to prove kind order puts resume first regardless of timestamp.
      linked_at: '2026-11-25T10:00:00+11:00',
    })
    linkReply.release({ status: 201, body: createdResume })

    expect(await within(section).findByText(TEXT.applicationDocumentLinked('Synthetic Resume v2'))).toBeTruthy()
    const linkNoticeWrap = within(section)
      .getByText(TEXT.applicationDocumentLinked('Synthetic Resume v2'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(linkNoticeWrap)).toEqual([TEXT.applicationDocumentLinked('Synthetic Resume v2')])
    await waitFor(() => expect(document.activeElement).toBe(linkNoticeWrap))

    // Sorted insert puts newly linked 'resume' row FIRST, ahead of initial 'other' row.
    const linkedRows = within(section).getAllByRole('listitem')
    expect(linkedRows).toHaveLength(2)
    expect(within(linkedRows[0]).getByRole('link', { name: 'Synthetic Resume v2' })).toBeTruthy()
    expect(linkedRows[0].textContent).toContain('Resume')
    expect(within(linkedRows[1]).getByRole('link', { name: 'Existing Portfolio' })).toBeTruthy()
    expect(linkedRows[1].textContent).toContain('Other')

    // Unlink 'other' at Interview status: sends DELETE with document_id, guards double-submit, removes row, focuses notice.
    fireEvent.click(
      within(section).getByRole('button', { name: TEXT.applicationDocumentRemoveLabel('Existing Portfolio') }),
    )
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentRemoving }))
    const deletes = answered.filter((call) => call.method === 'DELETE')
    expect(deletes).toHaveLength(1)
    expect(deletes[0].path).toBe('/api/applications/app-1/documents/doc-existing-other')

    unlinkReply.release({ status: 204 })
    expect(await within(section).findByText(TEXT.applicationDocumentRemoved('Existing Portfolio'))).toBeTruthy()
    const removeNoticeWrap = within(section)
      .getByText(TEXT.applicationDocumentRemoved('Existing Portfolio'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(removeNoticeWrap)).toEqual([TEXT.applicationDocumentRemoved('Existing Portfolio')])
    await waitFor(() => expect(document.activeElement).toBe(removeNoticeWrap))
    expect(within(section).getAllByRole('listitem')).toHaveLength(1)

    // Unlinked item becomes selectable again on re-open.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    const reloadedDocSelect = await within(section).findByRole('combobox', { name: TEXT.applicationDocumentSelectLabel })
    expect([...reloadedDocSelect.options].map((opt) => opt.value)).toEqual([
      '',
      'doc-existing-other',
      'doc-unextracted',
    ])
  })

  it('shows empty and all-already-linked states in the document picker', async () => {
    let docsBody = []
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail({ documents: [makeLinkedDocument({ document_id: 'doc-1' })] }) },
      'GET /api/documents': () => ({ body: docsBody }),
    })

    renderDetail('/applications/app-1')
    const section = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))

    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    expect(await within(section).findByText(TEXT.applicationDocumentsNoneAvailable)).toBeTruthy()
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationEditCancel }))

    docsBody = [makeDocumentItem({ doc_id: 'doc-1', title: 'Synthetic Job Ad: Graduate Analyst' })]
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    expect(await within(section).findByText(TEXT.applicationDocumentsAllLinked)).toBeTruthy()
  })

  it('handles every document link and unlink refusal (400, 403, all five 409 codes, snapshot_locked, 429 with Retry-After, 404 + back link, 500, 401)', async () => {
    let linkReply = () => ({ status: 400, body: { document: ['Not a valid id.'], kind: ['Not one of the allowed values.'] } })
    let unlinkReply = () => ({ status: 409, body: { detail: 'RAW locked detail', code: SNAPSHOT_LOCKED_CODE } })

    const detail = makeDetail({
      status: 'Draft',
      documents: [
        makeLinkedDocument({ document_id: 'doc-linked', title: 'Linked Draft Ad', kind: 'job_ad' }),
      ],
    })

    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: detail },
      'GET /api/documents': {
        body: [makeDocumentItem({ doc_id: 'doc-candidate', title: 'Candidate Document' })],
      },
      'POST /api/applications/app-1/documents': () => linkReply(),
      'DELETE /api/applications/app-1/documents/doc-linked': () => unlinkReply(),
      // Signed out by the 401 at the end, the page asks the policy once (CR-07).
      ...REGISTRATION_CLOSED_POLICY,
    })

    renderDetail({ pathname: '/applications/app-1', state: { from: '?status=Draft' } })
    const section = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))

    // Unlink refusals first: 409 snapshot_locked, 429, 500, 404.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentRemoveLabel('Linked Draft Ad') }))
    const unlinkNotice = (await within(section).findByText(TEXT.applicationSnapshotLocked)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(unlinkNotice)).toEqual([
      TEXT.applicationDocumentRemoveFailedTitle,
      TEXT.applicationSnapshotLocked,
    ])
    expect(document.body.textContent).not.toContain('RAW locked detail')
    await waitFor(() => expect(document.activeElement).toBe(unlinkNotice))

    unlinkReply = () => ({
      status: 429,
      headers: { 'Retry-After': '30' },
      body: { detail: 'Request was throttled. Expected available in 30 seconds.' },
    })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentRemoveLabel('Linked Draft Ad') }))
    const unlink429Wrap = (
      await within(section).findByText(TEXT.applicationDocumentRemoveRateLimited('in 30 seconds'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(unlink429Wrap)).toEqual([
      TEXT.applicationDocumentRemoveFailedTitle,
      TEXT.applicationDocumentRemoveRateLimited('in 30 seconds'),
    ])
    expect(document.body.textContent).not.toContain('Request was throttled')

    unlinkReply = () => ({ status: 500, body: { detail: 'SQL trace' } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentRemoveLabel('Linked Draft Ad') }))
    const unlink500Wrap = (await within(section).findByText('Something went wrong. Please try again.')).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(unlink500Wrap)).toEqual([
      TEXT.applicationDocumentRemoveFailedTitle,
      'Something went wrong. Please try again.',
    ])
    expect(document.body.textContent).not.toContain('SQL trace')

    unlinkReply = () => ({ status: 403, body: { detail: 'CSRF verification failed' } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentRemoveLabel('Linked Draft Ad') }))
    const unlink403Wrap = (await within(section).findByText('You do not have permission to do that.')).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(unlink403Wrap)).toEqual([
      TEXT.applicationDocumentRemoveFailedTitle,
      'You do not have permission to do that.',
    ])
    expect(document.body.textContent).not.toContain('CSRF verification failed')

    // Wrong HTTP status with known code shows generic message, not the code's own.
    unlinkReply = () => ({ status: 400, body: { detail: 'RAW locked on 400', code: SNAPSHOT_LOCKED_CODE } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentRemoveLabel('Linked Draft Ad') }))
    const unlink400Wrap = (
      await within(section).findByText('Some of the information provided is not valid. Please check it and try again.')
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(unlink400Wrap)).toEqual([
      TEXT.applicationDocumentRemoveFailedTitle,
      'Some of the information provided is not valid. Please check it and try again.',
    ])
    expect(within(section).queryByText(TEXT.applicationSnapshotLocked)).toBeNull()
    expect(document.body.textContent).not.toContain('RAW locked on 400')

    unlinkReply = () => ({ status: 404, body: { detail: 'Not found.' } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentRemoveLabel('Linked Draft Ad') }))
    const unlinkNotFound = await within(section).findByText(TEXT.applicationDocumentNotFound)
    const unlinkNotFoundWrap = unlinkNotFound.closest('.applications-form__summary')
    expect(summaryParagraphs(unlinkNotFoundWrap)).toEqual([
      TEXT.applicationDocumentRemoveFailedTitle,
      TEXT.applicationDocumentNotFound,
      TEXT.applicationBackToList,
    ])
    expect(within(unlinkNotFoundWrap).getByRole('link', { name: TEXT.applicationBackToList }).getAttribute('href')).toBe(
      '/applications?status=Draft',
    )

    // Open Link form and test every POST refusal.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    const docSelect = await within(section).findByRole('combobox', { name: TEXT.applicationDocumentSelectLabel })
    fireEvent.change(docSelect, { target: { value: 'doc-candidate' } })

    const submitLink = () =>
      fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))

    // 400 field errors.
    submitLink()
    expect(await within(section).findByText('Not a valid id.')).toBeTruthy()
    expect(within(section).getByText('Not one of the allowed values.')).toBeTruthy()
    const formErrorWrap = within(section).getByText(TEXT.checkHighlightedFields).closest('.applications-form__summary')
    expect(summaryParagraphs(formErrorWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.checkHighlightedFields,
    ])
    await waitFor(() => expect(document.activeElement).toBe(formErrorWrap))

    // 400 non-field.
    linkReply = () => ({ status: 400, body: { non_field_errors: ['Bad request object.'] } })
    submitLink()
    const link400Wrap = (await within(section).findByText(TEXT.applicationDocumentLinkRejected)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(link400Wrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationDocumentLinkRejected,
    ])

    // Known 409 code arriving on a 400 shows generic rejected wording, not the code's own message.
    linkReply = () => ({ status: 400, body: { detail: 'RAW wrong status', code: JOB_AD_ALREADY_LINKED_CODE } })
    submitLink()
    const linkWrongStatusWrap = (await within(section).findByText(TEXT.applicationDocumentLinkRejected)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(linkWrongStatusWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationDocumentLinkRejected,
    ])
    expect(within(section).queryByText(TEXT.applicationJobAdAlreadyLinked)).toBeNull()
    expect(document.body.textContent).not.toContain('RAW wrong status')

    // 403 permission.
    linkReply = () => ({ status: 403, body: { detail: "Your role does not hold the 'manage_documents' permission." } })
    submitLink()
    const link403Wrap = (await within(section).findByText(TEXT.applicationDocumentLinkNotPermitted)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(link403Wrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationDocumentLinkNotPermitted,
      TEXT.applicationUnchanged,
    ])
    expect(document.body.textContent).not.toContain('manage_documents')

    // All five 409 codes with exact Change #8 hidden-holder-safe wording + Nothing was changed on already-linked codes.
    for (const [code, expectedText, expectsUnchanged] of [
      [JOB_AD_ALREADY_LINKED_CODE, TEXT.applicationJobAdAlreadyLinked, true],
      [RESUME_ALREADY_LINKED_CODE, TEXT.applicationResumeAlreadyLinked, true],
      [COVER_LETTER_ALREADY_LINKED_CODE, TEXT.applicationCoverLetterAlreadyLinked, true],
      [DOCUMENT_ALREADY_LINKED_CODE, TEXT.applicationDocumentAlreadyLinked, true],
      [TOO_MANY_DOCUMENTS_CODE, TEXT.applicationTooManyDocuments, false],
    ]) {
      linkReply = () => ({ status: 409, body: { detail: `RAW ${code}`, code } })
      submitLink()
      const conflictWrap = (await within(section).findByText(expectedText)).closest('.applications-form__summary')
      expect(summaryParagraphs(conflictWrap)).toEqual(
        expectsUnchanged
          ? [TEXT.applicationDocumentLinkFailedTitle, expectedText, TEXT.applicationUnchanged]
          : [TEXT.applicationDocumentLinkFailedTitle, expectedText],
      )
      expect(document.body.textContent).not.toContain(`RAW ${code}`)
    }

    // 429 rate limit with Retry-After.
    linkReply = () => ({
      status: 429,
      headers: { 'Retry-After': '45' },
      body: { detail: 'Request was throttled. Expected available in 45 seconds.' },
    })
    submitLink()
    const link429Wrap = (
      await within(section).findByText(TEXT.applicationDocumentLinkRateLimited('in 45 seconds'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(link429Wrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationDocumentLinkRateLimited('in 45 seconds'),
    ])
    expect(document.body.textContent).not.toContain('Request was throttled')

    // 404 with scoped Back to applications link.
    linkReply = () => ({ status: 404, body: { detail: 'No Application matches the given query.' } })
    submitLink()
    const linkNotFound = await within(section).findByText(TEXT.applicationDocumentNotFound)
    const linkNotFoundWrap = linkNotFound.closest('.applications-form__summary')
    expect(summaryParagraphs(linkNotFoundWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationDocumentNotFound,
      TEXT.applicationBackToList,
    ])
    expect(within(linkNotFoundWrap).getByRole('link', { name: TEXT.applicationBackToList }).getAttribute('href')).toBe(
      '/applications?status=Draft',
    )

    // 500 server failure.
    linkReply = () => ({ status: 500, body: { detail: 'Internal error' } })
    submitLink()
    const link500Wrap = (await within(section).findByText('Something went wrong. Please try again.')).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(link500Wrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      'Something went wrong. Please try again.',
    ])

    // 401 session expiry redirects to /login.
    linkReply = () => NOT_SIGNED_IN
    submitLink()
    await waitFor(() => expect(LOCATION.current?.pathname).toBe('/login'))
  })

  it('redirects to /login on 401 during document unlink', async () => {
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': {
        body: makeDetail({ status: 'Draft', documents: [makeLinkedDocument()] }),
      },
      'DELETE /api/applications/app-1/documents/doc-1': NOT_SIGNED_IN,
      ...REGISTRATION_CLOSED_POLICY,
    })

    renderDetail('/applications/app-1')
    const section = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
    fireEvent.click(
      within(section).getByRole('button', {
        name: TEXT.applicationDocumentRemoveLabel('Synthetic Job Ad: Graduate Analyst'),
      }),
    )
    await waitFor(() => expect(LOCATION.current?.pathname).toBe('/login'))
  })
})

describe('CR-02 / S7-1d Step 1: Calls and interviews section (existing-item link & unlink)', () => {
  it('displays linked calls in contract order, allows Remove outside Draft, omits already-linked calls, and handles link/unlink with exact focus and requests', async () => {
    let listReply = () => ({ status: 500, body: { detail: 'Meetings SQL error' } })
    let linkReply = heldResponse()
    let unlinkReply = heldResponse()

    const initialMeetings = [
      makeLinkedMeeting({
        meeting_id: 'mtg-later',
        title: '<script>alert(1)</script> Hiring Panel',
        meeting_date: '2026-11-28',
        linked_at: '2026-11-28T10:00:00+11:00',
      }),
      makeLinkedMeeting({
        meeting_id: 'mtg-early',
        title: 'Initial Recruiter Screen',
        meeting_date: '2026-11-21',
        linked_at: '2026-11-21T09:00:00+11:00',
      }),
    ]

    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': {
        body: makeDetail({ status: 'Applied', meetings: initialMeetings }),
      },
      'GET /api/meetings': () => listReply(),
      'POST /api/applications/app-1/meetings': () => linkReply.route(),
      'DELETE /api/applications/app-1/meetings/mtg-mid': () => unlinkReply.route(),
    })

    renderDetail('/applications/app-1')
    const section = await waitFor(() => sectionNamed(TEXT.applicationMeetingsHeading))
    expect(document.querySelector('script')).toBeNull()

    // Verify order: mtg-early first, then mtg-later; both removable outside Draft.
    const rows = within(section).getAllByRole('listitem')
    expect(rows).toHaveLength(2)
    expect(within(rows[0]).getByRole('link', { name: 'Initial Recruiter Screen' }).getAttribute('href')).toBe(
      '/meetings/mtg-early',
    )
    expect(rows[0].textContent).toContain(formatDate('2026-11-21'))
    expect(rows[0].textContent).toContain(formatDate('2026-11-21T09:00:00+11:00'))
    expect(within(rows[1]).getByRole('link', { name: '<script>alert(1)</script> Hiring Panel' }).getAttribute('href')).toBe(
      '/meetings/mtg-later',
    )
    expect(answered.filter((call) => call.path === '/api/meetings')).toHaveLength(0)

    // Open lazily calls GET /api/meetings and recovers cleanly on Retry.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingLinkOpen }))
    expect(await within(section).findByText(TEXT.applicationMeetingsListFailed)).toBeTruthy()
    expect(document.body.textContent).not.toContain('Meetings SQL error')

    listReply = () => ({
      body: [
        makeMeetingItem({ meeting_id: 'mtg-early', title: 'Initial Recruiter Screen', meeting_date: '2026-11-21' }),
        makeMeetingItem({ meeting_id: 'mtg-mid', title: 'Technical Chat', meeting_date: '2026-11-24' }),
      ],
    })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.uploadRetry }))

    const select = await within(section).findByRole('combobox', { name: TEXT.applicationMeetingSelectLabel })
    expect(within(section).getByText(TEXT.applicationLinkVisibilityNote)).toBeTruthy()
    expect(within(section).queryByText(TEXT.visibilityFixed)).toBeNull()
    expect([...select.options].map((opt) => opt.value)).toEqual(['', 'mtg-mid'])

    // Client validation when no meeting chosen focuses error summary.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingLinkSubmit }))
    expect(await within(section).findByText(VALIDATION.applicationMeetingRequired)).toBeTruthy()
    const validationSummary = within(section).getByText(TEXT.checkHighlightedFields).closest('.applications-form__summary')
    expect(summaryParagraphs(validationSummary)).toEqual([
      TEXT.applicationMeetingLinkFailedTitle,
      TEXT.checkHighlightedFields,
    ])
    await waitFor(() => expect(document.activeElement).toBe(validationSummary))

    // Cancel focuses Link a call or interview button.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationEditCancel }))
    await waitFor(() =>
      expect(document.activeElement).toBe(within(section).getByRole('button', { name: TEXT.applicationMeetingLinkOpen })),
    )

    // Link mtg-mid with double-submit guard; inserts sorted between 2026-11-21 and 2026-11-28.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingLinkOpen }))
    const openSelect = await within(section).findByRole('combobox', { name: TEXT.applicationMeetingSelectLabel })
    fireEvent.change(openSelect, { target: { value: 'mtg-mid' } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingLinkSubmit }))
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingLinking }))

    const posts = answered.filter((call) => call.method === 'POST' && call.path.endsWith('/meetings'))
    expect(posts).toHaveLength(1)
    expect(posts[0].body).toEqual({ meeting: 'mtg-mid' })

    linkReply.release({
      status: 201,
      body: makeLinkedMeeting({
        meeting_id: 'mtg-mid',
        title: 'Technical Chat',
        meeting_date: '2026-11-24',
        linked_at: '2026-11-25T08:00:00+11:00',
      }),
    })

    expect(await within(section).findByText(TEXT.applicationMeetingLinked('Technical Chat'))).toBeTruthy()
    const linkNoticeWrap = within(section)
      .getByText(TEXT.applicationMeetingLinked('Technical Chat'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(linkNoticeWrap)).toEqual([TEXT.applicationMeetingLinked('Technical Chat')])
    await waitFor(() => expect(document.activeElement).toBe(linkNoticeWrap))

    const updatedLinks = within(section)
      .getAllByRole('listitem')
      .map((item) => within(item).getByRole('link').textContent)
    expect(updatedLinks).toEqual([
      'Initial Recruiter Screen',
      'Technical Chat',
      '<script>alert(1)</script> Hiring Panel',
    ])

    // Unlink mtg-mid with double-submit guard and focus restoration to notice.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingRemoveLabel('Technical Chat') }))
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingRemoving }))
    expect(answered.filter((call) => call.method === 'DELETE')).toHaveLength(1)

    unlinkReply.release({ status: 204 })
    expect(await within(section).findByText(TEXT.applicationMeetingRemoved('Technical Chat'))).toBeTruthy()
    const removeNoticeWrap = within(section)
      .getByText(TEXT.applicationMeetingRemoved('Technical Chat'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(removeNoticeWrap)).toEqual([TEXT.applicationMeetingRemoved('Technical Chat')])
    await waitFor(() => expect(document.activeElement).toBe(removeNoticeWrap))
    expect(within(section).getAllByRole('listitem')).toHaveLength(2)

    // Unlinked meeting re-appears in picker.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingLinkOpen }))
    const finalSelect = await within(section).findByRole('combobox', { name: TEXT.applicationMeetingSelectLabel })
    expect([...finalSelect.options].map((opt) => opt.value)).toEqual(['', 'mtg-mid'])
  })

  it('shows empty and all-already-linked states in the meeting picker', async () => {
    let meetingsBody = []
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail({ meetings: [makeLinkedMeeting({ meeting_id: 'mtg-1' })] }) },
      'GET /api/meetings': () => ({ body: meetingsBody }),
    })

    renderDetail('/applications/app-1')
    const section = await waitFor(() => sectionNamed(TEXT.applicationMeetingsHeading))

    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingLinkOpen }))
    expect(await within(section).findByText(TEXT.applicationMeetingsNoneAvailable)).toBeTruthy()
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationEditCancel }))

    meetingsBody = [makeMeetingItem({ meeting_id: 'mtg-1', title: 'Synthetic Phone Screen' })]
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingLinkOpen }))
    expect(await within(section).findByText(TEXT.applicationMeetingsAllLinked)).toBeTruthy()
  })

  it('handles every call/interview link and unlink refusal (400, 403, 409 codes, 429 with Retry-After, 404 + back link, 500, 401)', async () => {
    let linkReply = () => ({ status: 400, body: { meeting: ['Not a valid id.'] } })
    let unlinkReply = () => ({
      status: 429,
      headers: { 'Retry-After': '25' },
      body: { detail: 'Request was throttled. Expected available in 25 seconds.' },
    })

    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': {
        body: makeDetail({ status: 'Applied', meetings: [makeLinkedMeeting({ meeting_id: 'mtg-linked', title: 'Existing Screen' })] }),
      },
      'GET /api/meetings': {
        body: [makeMeetingItem({ meeting_id: 'mtg-candidate', title: 'Candidate Screen' })],
      },
      'POST /api/applications/app-1/meetings': () => linkReply(),
      'DELETE /api/applications/app-1/meetings/mtg-linked': () => unlinkReply(),
      // Signed out by the 401 at the end, the page asks the policy once (CR-07).
      ...REGISTRATION_CLOSED_POLICY,
    })

    renderDetail({ pathname: '/applications/app-1', state: { from: '?status=Applied' } })
    const section = await waitFor(() => sectionNamed(TEXT.applicationMeetingsHeading))

    // Unlink 429, 500, 404.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingRemoveLabel('Existing Screen') }))
    const unlinkNoticeWrap = (
      await within(section).findByText(TEXT.applicationMeetingRemoveRateLimited('in 25 seconds'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(unlinkNoticeWrap)).toEqual([
      TEXT.applicationMeetingRemoveFailedTitle,
      TEXT.applicationMeetingRemoveRateLimited('in 25 seconds'),
    ])
    await waitFor(() => expect(document.activeElement).toBe(unlinkNoticeWrap))

    unlinkReply = () => ({ status: 500, body: { detail: 'Crash trace' } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingRemoveLabel('Existing Screen') }))
    const unlink500Wrap = (await within(section).findByText('Something went wrong. Please try again.')).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(unlink500Wrap)).toEqual([
      TEXT.applicationMeetingRemoveFailedTitle,
      'Something went wrong. Please try again.',
    ])
    expect(document.body.textContent).not.toContain('Crash trace')

    unlinkReply = () => ({ status: 403, body: { detail: 'CSRF verification failed' } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingRemoveLabel('Existing Screen') }))
    const unlink403Wrap = (await within(section).findByText('You do not have permission to do that.')).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(unlink403Wrap)).toEqual([
      TEXT.applicationMeetingRemoveFailedTitle,
      'You do not have permission to do that.',
    ])
    expect(document.body.textContent).not.toContain('CSRF verification failed')

    // Wrong HTTP status with known code shows generic message, not the code's own.
    unlinkReply = () => ({ status: 400, body: { detail: 'RAW unlink wrong status', code: MEETING_ALREADY_LINKED_CODE } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingRemoveLabel('Existing Screen') }))
    const unlink400Wrap = (
      await within(section).findByText('Some of the information provided is not valid. Please check it and try again.')
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(unlink400Wrap)).toEqual([
      TEXT.applicationMeetingRemoveFailedTitle,
      'Some of the information provided is not valid. Please check it and try again.',
    ])
    expect(within(section).queryByText(TEXT.applicationMeetingAlreadyLinked)).toBeNull()
    expect(document.body.textContent).not.toContain('RAW unlink wrong status')

    unlinkReply = () => ({ status: 404, body: { detail: 'Not found.' } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingRemoveLabel('Existing Screen') }))
    const unlinkNotFound = await within(section).findByText(TEXT.applicationMeetingNotFound)
    const unlinkNotFoundWrap = unlinkNotFound.closest('.applications-form__summary')
    expect(summaryParagraphs(unlinkNotFoundWrap)).toEqual([
      TEXT.applicationMeetingRemoveFailedTitle,
      TEXT.applicationMeetingNotFound,
      TEXT.applicationBackToList,
    ])
    expect(within(unlinkNotFoundWrap).getByRole('link', { name: TEXT.applicationBackToList }).getAttribute('href')).toBe(
      '/applications?status=Applied',
    )

    // Open Link form and exercise POST refusals.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingLinkOpen }))
    const select = await within(section).findByRole('combobox', { name: TEXT.applicationMeetingSelectLabel })
    fireEvent.change(select, { target: { value: 'mtg-candidate' } })
    const submitLink = () =>
      fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingLinkSubmit }))

    submitLink()
    expect(await within(section).findByText('Not a valid id.')).toBeTruthy()
    const errorWrap = within(section).getByText(TEXT.checkHighlightedFields).closest('.applications-form__summary')
    expect(summaryParagraphs(errorWrap)).toEqual([
      TEXT.applicationMeetingLinkFailedTitle,
      TEXT.checkHighlightedFields,
    ])
    await waitFor(() => expect(document.activeElement).toBe(errorWrap))

    linkReply = () => ({ status: 400, body: { non_field_errors: ['Invalid object.'] } })
    submitLink()
    const link400Wrap = (await within(section).findByText(TEXT.applicationMeetingLinkRejected)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(link400Wrap)).toEqual([
      TEXT.applicationMeetingLinkFailedTitle,
      TEXT.applicationMeetingLinkRejected,
    ])

    // Known 409 code arriving on a 400 shows generic rejected wording, not the code's own message.
    linkReply = () => ({ status: 400, body: { detail: 'RAW meeting wrong status', code: MEETING_ALREADY_LINKED_CODE } })
    submitLink()
    const linkWrongStatusWrap = (await within(section).findByText(TEXT.applicationMeetingLinkRejected)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(linkWrongStatusWrap)).toEqual([
      TEXT.applicationMeetingLinkFailedTitle,
      TEXT.applicationMeetingLinkRejected,
    ])
    expect(within(section).queryByText(TEXT.applicationMeetingAlreadyLinked)).toBeNull()
    expect(document.body.textContent).not.toContain('RAW meeting wrong status')

    linkReply = () => ({ status: 403, body: { detail: "Your role does not hold the 'manage_meetings' permission." } })
    submitLink()
    const link403Wrap = (await within(section).findByText(TEXT.applicationMeetingLinkNotPermitted)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(link403Wrap)).toEqual([
      TEXT.applicationMeetingLinkFailedTitle,
      TEXT.applicationMeetingLinkNotPermitted,
    ])
    expect(document.body.textContent).not.toContain('manage_meetings')

    linkReply = () => ({ status: 409, body: { detail: 'RAW already', code: MEETING_ALREADY_LINKED_CODE } })
    submitLink()
    const linkAlreadyWrap = (await within(section).findByText(TEXT.applicationMeetingAlreadyLinked)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(linkAlreadyWrap)).toEqual([
      TEXT.applicationMeetingLinkFailedTitle,
      TEXT.applicationMeetingAlreadyLinked,
    ])

    linkReply = () => ({ status: 409, body: { detail: 'RAW limit', code: TOO_MANY_MEETINGS_CODE } })
    submitLink()
    const linkCapWrap = (await within(section).findByText(TEXT.applicationTooManyMeetings)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(linkCapWrap)).toEqual([
      TEXT.applicationMeetingLinkFailedTitle,
      TEXT.applicationTooManyMeetings,
    ])

    linkReply = () => ({
      status: 429,
      headers: { 'Retry-After': '60' },
      body: { detail: 'Request was throttled. Expected available in 60 seconds.' },
    })
    submitLink()
    const link429Wrap = (
      await within(section).findByText(TEXT.applicationMeetingLinkRateLimited('in 1 minute'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(link429Wrap)).toEqual([
      TEXT.applicationMeetingLinkFailedTitle,
      TEXT.applicationMeetingLinkRateLimited('in 1 minute'),
    ])

    linkReply = () => ({ status: 404, body: { detail: 'Not found.' } })
    submitLink()
    const linkNotFound = await within(section).findByText(TEXT.applicationMeetingNotFound)
    const linkNotFoundWrap = linkNotFound.closest('.applications-form__summary')
    expect(summaryParagraphs(linkNotFoundWrap)).toEqual([
      TEXT.applicationMeetingLinkFailedTitle,
      TEXT.applicationMeetingNotFound,
      TEXT.applicationBackToList,
    ])
    expect(within(linkNotFoundWrap).getByRole('link', { name: TEXT.applicationBackToList }).getAttribute('href')).toBe(
      '/applications?status=Applied',
    )

    linkReply = () => ({ status: 500, body: { detail: 'DB crash' } })
    submitLink()
    const link500Wrap = (await within(section).findByText('Something went wrong. Please try again.')).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(link500Wrap)).toEqual([
      TEXT.applicationMeetingLinkFailedTitle,
      'Something went wrong. Please try again.',
    ])

    linkReply = () => NOT_SIGNED_IN
    submitLink()
    await waitFor(() => expect(LOCATION.current?.pathname).toBe('/login'))
  })

  it('redirects to /login on 401 during meeting unlink', async () => {
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': {
        body: makeDetail({ status: 'Draft', meetings: [makeLinkedMeeting()] }),
      },
      'DELETE /api/applications/app-1/meetings/mtg-1': NOT_SIGNED_IN,
      ...REGISTRATION_CLOSED_POLICY,
    })

    renderDetail('/applications/app-1')
    const section = await waitFor(() => sectionNamed(TEXT.applicationMeetingsHeading))
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMeetingRemoveLabel('Synthetic Phone Screen') }))
    await waitFor(() => expect(LOCATION.current?.pathname).toBe('/login'))
  })
})

describe('CR-02 / S7-1d Step 2: Documents upload, paste and smart default kind', () => {
  function pickFile(container, picked) {
    fireEvent.change(within(container).getByLabelText(TEXT.applicationDocumentFileLabel), {
      target: { files: [picked] },
    })
  }

  it('defaults Document type to the first unlinked snapshot kind and falls back to other', async () => {
    for (const [linkedKinds, expectedDefault] of [
      [[], 'job_ad'],
      [['job_ad'], 'resume'],
      [['job_ad', 'resume'], 'cover_letter'],
      [['job_ad', 'resume', 'cover_letter'], 'other'],
    ]) {
      const documents = linkedKinds.map((kind, index) =>
        makeLinkedDocument({
          document_id: `doc-${index}`,
          title: `Linked ${kind}`,
          kind,
          linked_at: `2026-11-2${index}T09:00:00+11:00`,
        }),
      )
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: makeDetail({ documents }) },
        'GET /api/documents': { body: [] },
      })

      renderDetail('/applications/app-1')
      const section = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
      fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))

      const kindSelect = await within(section).findByRole('combobox', { name: TEXT.applicationDocumentKindLabel })
      expect(kindSelect.value).toBe(expectedDefault)
      // Negative check: lock note stays absent on a Draft application.
      expect(within(section).queryByText(TEXT.applicationDocumentLockWarning)).toBeNull()
      cleanup()
    }
  })

  it.each([EMPLOYEE, ADMINISTRATOR])(
    'uploads a file visible to $role only, links in sorted order, and omits TEXT.visibilityFixed',
    async (user) => {
      const answered = serveApi({
        'GET /api/auth/me': { body: user },
        'GET /api/applications/app-1': {
          body: makeDetail({
            documents: [makeLinkedDocument({ document_id: 'doc-other', title: 'Old Portfolio', kind: 'other' })],
          }),
        },
        'GET /api/documents': { body: [] },
        'POST /api/documents': {
          status: 201,
          body: makeDocumentItem({ doc_id: 'doc-uploaded-resume', title: 'Tailored Resume', file_type: 'pdf' }),
        },
        'POST /api/applications/app-1/documents': {
          status: 201,
          body: makeLinkedDocument({
            document_id: 'doc-uploaded-resume',
            title: 'Tailored Resume',
            file_type: 'pdf',
            kind: 'resume',
            linked_at: '2026-11-28T09:00:00+11:00',
          }),
        },
      })

      renderDetail('/applications/app-1')
      const section = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
      fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))

      fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
      expect(within(section).getByText(TEXT.applicationUploadVisibilityNote)).toBeTruthy()
      expect(document.body.textContent).not.toContain(TEXT.visibilityFixed)

      // Client-side unsupported format rejection sends zero requests.
      pickFile(section, new File(['MZ'], 'script.exe', { type: 'application/octet-stream' }))
      fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
      expect(await within(section).findByText(VALIDATION.fileTypeUnsupported)).toBeTruthy()
      const exeSummaryWrap = within(section)
        .getByText(TEXT.checkHighlightedFields)
        .closest('.applications-form__summary')
      expect(summaryParagraphs(exeSummaryWrap)).toEqual([
        TEXT.applicationDocumentLinkFailedTitle,
        TEXT.checkHighlightedFields,
      ])
      expect(answered.filter((call) => call.path === '/api/documents' && call.method === 'POST')).toHaveLength(0)

      // Valid PDF upload + link as 'resume' sends visible_to_roles: [user.role].
      const pdfFile = new File(['%PDF-1.4 resume'], 'graduate-resume.pdf', { type: 'application/pdf' })
      pickFile(section, pdfFile)
      const titleInput = within(section).getByLabelText(TEXT.applicationDocumentTitleLabel)
      expect(titleInput.value).toBe('graduate-resume')
      fireEvent.change(titleInput, { target: { value: '  Tailored Resume  ' } })
      fireEvent.change(within(section).getByRole('combobox', { name: TEXT.applicationDocumentKindLabel }), {
        target: { value: 'resume' },
      })

      fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))

      expect(await within(section).findByText(TEXT.applicationDocumentLinked('Tailored Resume'))).toBeTruthy()
      const noticeWrap = within(section)
        .getByText(TEXT.applicationDocumentLinked('Tailored Resume'))
        .closest('.applications-form__summary')
      expect(summaryParagraphs(noticeWrap)).toEqual([TEXT.applicationDocumentLinked('Tailored Resume')])
      await waitFor(() => expect(document.activeElement).toBe(noticeWrap))

      const uploadCall = answered.find((call) => call.path === '/api/documents' && call.method === 'POST')
      expect(uploadCall.body.get('title')).toBe('Tailored Resume')
      expect(uploadCall.body.getAll('visible_to_roles')).toEqual([user.role])

      const linkCall = answered.find((call) => call.path === '/api/applications/app-1/documents' && call.method === 'POST')
      expect(linkCall.body).toEqual({ document: 'doc-uploaded-resume', kind: 'resume' })

      const rows = within(section).getAllByRole('listitem')
      expect(rows.map((row) => within(row).getByRole('link').textContent)).toEqual([
        'Tailored Resume',
        'Old Portfolio',
      ])
    },
  )

  it('pastes job ad text as a .txt upload visible to the owner role only and links it as job_ad', async () => {
    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail() },
      'GET /api/documents': { body: [] },
      'POST /api/documents': {
        status: 201,
        body: makeDocumentItem({
          doc_id: 'doc-pasted-ad',
          title: 'Graduate Data Analyst — job ad',
          file_type: 'txt',
        }),
      },
      'POST /api/applications/app-1/documents': {
        status: 201,
        body: makeLinkedDocument({
          document_id: 'doc-pasted-ad',
          title: 'Graduate Data Analyst — job ad',
          file_type: 'txt',
          kind: APPLICATION_DOCUMENT_JOB_AD,
          linked_at: '2026-11-29T09:00:00+11:00',
        }),
      },
    })

    renderDetail('/applications/app-1')
    const section = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))

    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourcePaste }))
    expect(within(section).queryByRole('combobox', { name: TEXT.applicationDocumentKindLabel })).toBeNull()
    expect(within(section).getByText(TEXT.applicationUploadVisibilityNote)).toBeTruthy()
    expect(document.body.textContent).not.toContain(TEXT.visibilityFixed)

    const titleInput = within(section).getByLabelText(TEXT.applicationJobAdTitleLabel)
    expect(titleInput.value).toBe('Graduate Data Analyst — job ad')
    fireEvent.change(within(section).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })

    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    expect(await within(section).findByText(TEXT.applicationDocumentLinked('Graduate Data Analyst — job ad'))).toBeTruthy()
    const noticeWrap = within(section)
      .getByText(TEXT.applicationDocumentLinked('Graduate Data Analyst — job ad'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(noticeWrap)).toEqual([TEXT.applicationDocumentLinked('Graduate Data Analyst — job ad')])
    await waitFor(() => expect(document.activeElement).toBe(noticeWrap))

    const rows = within(section).getAllByRole('listitem')
    expect(rows).toHaveLength(1)
    expect(rows[0].textContent).toContain(documentKindLabel('job_ad'))
    expect(within(rows[0]).getByRole('link', { name: 'Graduate Data Analyst — job ad' }).getAttribute('href')).toBe(
      '/documents/doc-pasted-ad',
    )

    const uploadCall = answered.find((call) => call.path === '/api/documents' && call.method === 'POST')
    expect(uploadCall.body.get('title')).toBe('Graduate Data Analyst — job ad')
    const uploadedFile = uploadCall.body.get('file')
    expect(uploadedFile.name).toBe('job-ad-graduate-data-analyst-job-ad.txt')
    expect(uploadedFile.type).toBe('text/plain')
    expect(await uploadedFile.text()).toBe(SYNTHETIC_AD_TEXT)
    expect(uploadCall.body.getAll('visible_to_roles')).toEqual([EMPLOYEE.role])

    const linkCall = answered.find((call) => call.path === '/api/applications/app-1/documents' && call.method === 'POST')
    expect(linkCall.body).toEqual({ document: 'doc-pasted-ad', kind: APPLICATION_DOCUMENT_JOB_AD })

    // Trimmed custom pasted title + matching .txt filename.
    cleanup()
    const customAnswered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail() },
      'GET /api/documents': { body: [] },
      'POST /api/documents': {
        status: 201,
        body: makeDocumentItem({ doc_id: 'doc-custom-ad', title: 'Custom Role Job Ad', file_type: 'txt' }),
      },
      'POST /api/applications/app-1/documents': {
        status: 201,
        body: makeLinkedDocument({
          document_id: 'doc-custom-ad',
          title: 'Custom Role Job Ad',
          file_type: 'txt',
          kind: APPLICATION_DOCUMENT_JOB_AD,
        }),
      },
    })
    renderDetail('/applications/app-1')
    const customSection = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
    fireEvent.click(within(customSection).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    fireEvent.click(within(customSection).getByRole('radio', { name: TEXT.applicationAdSourcePaste }))
    fireEvent.change(within(customSection).getByLabelText(TEXT.applicationJobAdTitleLabel), {
      target: { value: '  Custom Role Job Ad  ' },
    })
    fireEvent.change(within(customSection).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    fireEvent.click(within(customSection).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const customNoticeWrap = (
      await within(customSection).findByText(TEXT.applicationDocumentLinked('Custom Role Job Ad'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(customNoticeWrap)).toEqual([TEXT.applicationDocumentLinked('Custom Role Job Ad')])
    const customUpload = customAnswered.find((call) => call.path === '/api/documents' && call.method === 'POST')
    expect(customUpload.body.get('title')).toBe('Custom Role Job Ad')
    expect(customUpload.body.get('file').name).toBe('job-ad-custom-role-job-ad.txt')
  })

  it('fails closed without uploading when user.role is missing in Link a document', async () => {
    const answered = serveApi({
      'GET /api/auth/me': { body: { id: 'user-no-role', name: 'Missing Role', email: 'norole@example.com' } },
      'GET /api/applications/app-1': { body: makeDetail() },
      'GET /api/documents': { body: [] },
    })

    renderDetail('/applications/app-1')
    const section = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourcePaste }))
    fireEvent.change(within(section).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))

    expect(await within(section).findByText(TEXT.applicationUploadRoleMissing)).toBeTruthy()
    const errorWrap = within(section).getByText(TEXT.applicationUploadRoleMissing).closest('.applications-form__summary')
    expect(summaryParagraphs(errorWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationUploadRoleMissing,
    ])
    await waitFor(() => expect(document.activeElement).toBe(errorWrap))
    expect(answered.filter((call) => call.method === 'POST')).toHaveLength(0)
  })

  it('handles 422 Indexing failed by keeping doc_id for retry without re-uploading, and non-text 422 by saving without linking', async () => {
    let uploadReply = () => ({
      status: 422,
      body: {
        doc_id: 'doc-422-idx',
        title: 'Indexing Failed Resume',
        file_type: 'pdf',
        status: DOCUMENT_STATUS.indexingFailed,
        detail: 'Embedding timed out.',
      },
    })

    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail() },
      'GET /api/documents': { body: [] },
      'POST /api/documents': () => uploadReply(),
      'POST /api/applications/app-1/documents': {
        status: 201,
        body: makeLinkedDocument({
          document_id: 'doc-422-idx',
          title: 'Indexing Failed Resume',
          status: DOCUMENT_STATUS.indexingFailed,
          kind: 'resume',
        }),
      },
    })

    renderDetail('/applications/app-1')
    const section = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
    pickFile(section, new File(['%PDF-1.4 sample'], 'resume.pdf', { type: 'application/pdf' }))
    fireEvent.change(within(section).getByLabelText(TEXT.applicationDocumentTitleLabel), {
      target: { value: 'Indexing Failed Resume' },
    })
    fireEvent.change(within(section).getByRole('combobox', { name: TEXT.applicationDocumentKindLabel }), {
      target: { value: 'resume' },
    })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))

    expect(await within(section).findByText(TEXT.applicationUpload422IndexingFailed('Indexing Failed Resume'))).toBeTruthy()
    expect(document.body.textContent).not.toContain('not stored')
    expect(within(section).getByRole('link', { name: TEXT.applicationViewDocument }).getAttribute('href')).toBe(
      '/documents/doc-422-idx',
    )
    const idxFailWrap = within(section)
      .getByText(TEXT.applicationUpload422IndexingFailed('Indexing Failed Resume'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(idxFailWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationUpload422IndexingFailed('Indexing Failed Resume'),
      TEXT.applicationViewDocument,
    ])
    await waitFor(() => expect(document.activeElement).toBe(idxFailWrap))
    expect(answered.filter((call) => call.path === '/api/applications/app-1/documents' && call.method === 'POST')).toHaveLength(0)

    // Retry continues from the link step without re-uploading, sending the kept doc_id.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMarkAppliedRetry }))
    const retryLinkedWrap = (
      await within(section).findByText(TEXT.applicationDocumentLinked('Indexing Failed Resume'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(retryLinkedWrap)).toEqual([TEXT.applicationDocumentLinked('Indexing Failed Resume')])
    expect(answered.filter((call) => call.path === '/api/documents' && call.method === 'POST')).toHaveLength(1)
    const linkPosts = answered.filter((call) => call.path === '/api/applications/app-1/documents' && call.method === 'POST')
    expect(linkPosts).toHaveLength(1)
    expect(linkPosts[0].body).toEqual({ document: 'doc-422-idx', kind: 'resume' })
    expect(within(section).getByRole('link', { name: 'Indexing Failed Resume' })).toBeTruthy()

    // Non-Indexing-failed 422 (e.g. Insufficient content) saves in Documents without usable text and does not link.
    uploadReply = () => ({
      status: 422,
      body: {
        doc_id: 'doc-422-short',
        title: 'Too Short Note',
        file_type: 'txt',
        status: DOCUMENT_STATUS.insufficientContent,
        detail: 'Document holds fewer than 50 words.',
      },
    })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
    pickFile(section, new File(['hi'], 'short.txt', { type: 'text/plain' }))
    fireEvent.change(within(section).getByLabelText(TEXT.applicationDocumentTitleLabel), {
      target: { value: 'Too Short Note' },
    })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))

    expect(await within(section).findByText(TEXT.applicationUpload422NoText('Too Short Note'))).toBeTruthy()
    expect(within(section).getByRole('link', { name: TEXT.applicationViewDocument }).getAttribute('href')).toBe(
      '/documents/doc-422-short',
    )
    const noTextWrap = within(section)
      .getByText(TEXT.applicationUpload422NoText('Too Short Note'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(noTextWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationUpload422NoText('Too Short Note'),
      TEXT.processingFailedInsufficient,
      TEXT.applicationViewDocument,
    ])
    await waitFor(() => expect(document.activeElement).toBe(noTextWrap))
    expect(answered.filter((call) => call.path === '/api/applications/app-1/documents' && call.method === 'POST')).toHaveLength(1)
  })

  it('maps upload 400 titleError to Title, handles 409/429s, and recovers from Upload 201 + Link failure without re-uploading', async () => {
    let uploadReply = () => ({ status: 400, body: { title: ['Title cannot exceed 255 characters.'] } })
    let linkReply = () => ({
      status: 429,
      headers: { 'Retry-After': '20' },
      body: { detail: 'Request was throttled.' },
    })

    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail() },
      'GET /api/documents': { body: [] },
      'POST /api/documents': () => uploadReply(),
      'POST /api/applications/app-1/documents': () => linkReply(),
    })

    renderDetail('/applications/app-1')
    const section = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
    pickFile(section, new File(['%PDF-1.4 content'], 'resume.pdf', { type: 'application/pdf' }))
    const titleInput = within(section).getByLabelText(TEXT.applicationDocumentTitleLabel)
    fireEvent.change(titleInput, { target: { value: 'Partial Doc' } })

    // 400 titleError lands on Title field.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    expect(await within(section).findByText('Title cannot exceed 255 characters.')).toBeTruthy()
    expect(titleInput.getAttribute('aria-invalid')).toBe('true')
    expect(titleInput.closest('.field').textContent).toContain('Title cannot exceed 255 characters.')
    const errorWrap = within(section).getByText(TEXT.checkHighlightedFields).closest('.applications-form__summary')
    expect(summaryParagraphs(errorWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.checkHighlightedFields,
    ])
    await waitFor(() => expect(document.activeElement).toBe(errorWrap))

    // 409 duplicate includes "file or text" guidance.
    uploadReply = () => ({ status: 409, body: { detail: 'Duplicate content hash.' } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const dupWrap = (await within(section).findByText(TEXT.uploadDuplicate)).closest('.applications-form__summary')
    expect(summaryParagraphs(dupWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.uploadDuplicate,
      TEXT.applicationUploadDuplicateUseExisting,
    ])

    // 429 rate limit uses application-page upload limit wording (no queue) with Retry-After.
    uploadReply = () => ({ status: 429, headers: { 'Retry-After': '75' }, body: { detail: 'Ingestion rate hit.' } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const rateWrap = (await within(section).findByText(TEXT.applicationUploadRateLimited('in 2 minutes'))).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(rateWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationUploadRateLimited('in 2 minutes'),
    ])
    expect(within(section).queryByText(TEXT.uploadLimitReached('in 2 minutes'))).toBeNull()
    expect(document.body.textContent).not.toContain('queue')

    // 429 ingestion_in_flight uses application-page in-flight wording.
    uploadReply = () => ({ status: 429, body: { detail: 'Busy', code: INGESTION_IN_FLIGHT_CODE } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const inFlightWrap = (await within(section).findByText(TEXT.applicationUploadInFlight)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(inFlightWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationUploadInFlight,
    ])
    expect(within(section).queryByText(TEXT.uploadInFlight)).toBeNull()

    // Upload 201 followed by Link 429 -> shows saved message + reason + not linked + link (NEVER "Nothing was changed."); Retry skips upload!
    uploadReply = () => ({ status: 201, body: makeDocumentItem({ doc_id: 'doc-partial', title: 'Partial Doc' }) })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    expect(await within(section).findByText(TEXT.applicationStepUploaded('Partial Doc'))).toBeTruthy()
    const link429Wrap = within(section)
      .getByText(TEXT.applicationStepUploaded('Partial Doc'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(link429Wrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationStepUploaded('Partial Doc'),
      TEXT.applicationDocumentLinkRateLimited('in 20 seconds'),
      TEXT.applicationNotLinked,
      TEXT.applicationViewDocument,
    ])
    expect(link429Wrap.textContent).not.toContain('Nothing was changed')
    expect(within(section).getByRole('link', { name: TEXT.applicationViewDocument }).getAttribute('href')).toBe(
      '/documents/doc-partial',
    )

    // Link 409 resume_already_linked after Upload 201 (hidden holder): asserts exact link body on Try again and exact summary.
    fireEvent.change(within(section).getByRole('combobox', { name: TEXT.applicationDocumentKindLabel }), {
      target: { value: 'resume' },
    })
    linkReply = () => ({ status: 409, body: { detail: 'RAW hidden resume holder', code: RESUME_ALREADY_LINKED_CODE } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMarkAppliedRetry }))
    expect(await within(section).findByText(TEXT.applicationResumeAlreadyLinked)).toBeTruthy()
    expect(answered.at(-1)).toMatchObject({
      method: 'POST',
      path: '/api/applications/app-1/documents',
      body: { document: 'doc-partial', kind: 'resume' },
    })
    const hiddenResumeWrap = within(section)
      .getByText(TEXT.applicationResumeAlreadyLinked)
      .closest('.applications-form__summary')
    expect(summaryParagraphs(hiddenResumeWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationStepUploaded('Partial Doc'),
      TEXT.applicationResumeAlreadyLinked,
      TEXT.applicationNotLinked,
      TEXT.applicationViewDocument,
    ])
    expect(hiddenResumeWrap.textContent).not.toContain('Nothing was changed')

    // Switch kind to cover_letter and retry -> sends exact kept doc_id without re-uploading.
    fireEvent.change(within(section).getByRole('combobox', { name: TEXT.applicationDocumentKindLabel }), {
      target: { value: 'cover_letter' },
    })
    const uploadsBeforeRetry = answered.filter((call) => call.path === '/api/documents' && call.method === 'POST').length
    linkReply = () => ({
      status: 201,
      body: makeLinkedDocument({ document_id: 'doc-partial', title: 'Partial Doc', kind: 'cover_letter' }),
    })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationMarkAppliedRetry }))
    const coverLetterLinkedWrap = (
      await within(section).findByText(TEXT.applicationDocumentLinked('Partial Doc'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(coverLetterLinkedWrap)).toEqual([TEXT.applicationDocumentLinked('Partial Doc')])
    expect(answered.filter((call) => call.path === '/api/documents' && call.method === 'POST')).toHaveLength(
      uploadsBeforeRetry,
    )
    expect(answered.at(-1)).toMatchObject({
      method: 'POST',
      path: '/api/applications/app-1/documents',
      body: { document: 'doc-partial', kind: 'cover_letter' },
    })
  })

  it('validates upload and paste inputs, handles Call 1 400+file/403/413/415/500/401, and handles Call 2 404 after upload 201', async () => {
    let uploadReply = () => ({
      status: 400,
      body: { title: ['Title must be unique.'], file: ['File failed check.'] },
    })
    let linkReply = () => ({ status: 404, body: { detail: 'Application gone.' } })

    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail() },
      'GET /api/documents': { body: [] },
      'POST /api/documents': () => uploadReply(),
      'POST /api/applications/app-1/documents': () => linkReply(),
      // Signed out by the 401 at the end, the page asks the policy once (CR-07).
      ...REGISTRATION_CLOSED_POLICY,
    })

    renderDetail({ pathname: '/applications/app-1', state: { from: '?status=Draft' } })
    const section = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))

    const submitLink = () =>
      fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))

    // Client-side Upload validation (missing file & blank title) sends zero POSTs.
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
    submitLink()
    expect(await within(section).findByText(VALIDATION.applicationFileRequired)).toBeTruthy()
    expect(within(section).getByText(VALIDATION.documentTitleRequired)).toBeTruthy()
    expect(
      summaryParagraphs(within(section).getByText(TEXT.checkHighlightedFields).closest('.applications-form__summary')),
    ).toEqual([TEXT.applicationDocumentLinkFailedTitle, TEXT.checkHighlightedFields])
    expect(answered.filter((call) => call.method === 'POST')).toHaveLength(0)

    // Client-side Paste validation (blank title & blank text) sends zero POSTs.
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourcePaste }))
    fireEvent.change(within(section).getByLabelText(TEXT.applicationJobAdTitleLabel), { target: { value: '   ' } })
    submitLink()
    expect(await within(section).findByText(VALIDATION.applicationJobAdTitleRequired)).toBeTruthy()
    expect(within(section).getByText(VALIDATION.applicationJobAdTextRequired)).toBeTruthy()
    expect(
      summaryParagraphs(within(section).getByText(TEXT.checkHighlightedFields).closest('.applications-form__summary')),
    ).toEqual([TEXT.applicationDocumentLinkFailedTitle, TEXT.checkHighlightedFields])
    expect(answered.filter((call) => call.method === 'POST')).toHaveLength(0)

    // Switch back to Upload with valid PDF and exercise remaining Call 1 failures.
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
    pickFile(section, new File(['%PDF-1.4 content'], 'resume.pdf', { type: 'application/pdf' }))
    const titleInput = within(section).getByLabelText(TEXT.applicationDocumentTitleLabel)
    fireEvent.change(titleInput, { target: { value: 'Checked Doc' } })

    // 400 with both title + file preserves both messages.
    submitLink()
    expect(await within(section).findByText('Title must be unique.')).toBeTruthy()
    const titleFileWrap = within(section).getByText('File failed check.').closest('.applications-form__summary')
    expect(summaryParagraphs(titleFileWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.checkHighlightedFields,
      'File failed check.',
    ])
    expect(titleInput.getAttribute('aria-invalid')).toBe('true')

    for (const [status, expectedText] of [
      [403, TEXT.uploadNotPermitted],
      [413, VALIDATION.fileTooLarge],
      [415, VALIDATION.fileTypeUnsupported],
      [500, 'Something went wrong. Please try again.'],
    ]) {
      uploadReply = () => ({ status, body: { detail: `RAW ${status}` } })
      submitLink()
      const errWrap = (await within(section).findByText(expectedText)).closest('.applications-form__summary')
      expect(summaryParagraphs(errWrap)).toEqual([TEXT.applicationDocumentLinkFailedTitle, expectedText])
      await waitFor(() => expect(document.activeElement).toBe(errWrap))
    }

    // Call 1 succeeds (201), Call 2 returns 404 -> exact partial summary (no "Nothing was changed.") + View + Back link.
    uploadReply = () => ({ status: 201, body: makeDocumentItem({ doc_id: 'doc-201-then-404', title: 'Checked Doc' }) })
    submitLink()
    expect(await within(section).findByText(TEXT.applicationStepUploaded('Checked Doc'))).toBeTruthy()
    expect(within(section).getByRole('link', { name: TEXT.applicationViewDocument }).getAttribute('href')).toBe(
      '/documents/doc-201-then-404',
    )
    const call2NotFoundWrap = within(section)
      .getByText(TEXT.applicationDocumentNotFound)
      .closest('.applications-form__summary')
    expect(summaryParagraphs(call2NotFoundWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationStepUploaded('Checked Doc'),
      TEXT.applicationDocumentNotFound,
      TEXT.applicationNotLinked,
      TEXT.applicationViewDocument,
      TEXT.applicationBackToList,
    ])
    expect(call2NotFoundWrap.textContent).not.toContain('Nothing was changed')
    expect(within(call2NotFoundWrap).getByRole('link', { name: TEXT.applicationBackToList }).getAttribute('href')).toBe(
      '/applications?status=Draft',
    )

    // Switch to Paste (clears pendingUploadedDoc) and test Call 1 401 redirect.
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourcePaste }))
    fireEvent.change(within(section).getByLabelText(TEXT.applicationJobAdTitleLabel), {
      target: { value: 'Graduate Data Analyst — job ad' },
    })
    fireEvent.change(within(section).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    uploadReply = () => NOT_SIGNED_IN
    submitLink()
    await waitFor(() => expect(LOCATION.current?.pathname).toBe('/login'))
  })

  it('discards kept documents and clears stale summary on edit, reloads existing docs on source switch, and refuses pre-upload when snapshot kind is linked', async () => {
    let availableList = [makeDocumentItem({ doc_id: 'doc-old-existing', title: 'Initial Existing Doc' })]
    let nextUploadReply = () => ({
      status: 422,
      body: { doc_id: 'doc-422-paste', title: 'Graduate Data Analyst — job ad', status: DOCUMENT_STATUS.indexingFailed },
    })
    let nextLinkReply = () => ({ status: 201, body: makeLinkedDocument({ document_id: 'doc-new', kind: 'job_ad' }) })

    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail({ status: 'Draft', documents: [] }) },
      'GET /api/documents': () => ({ body: availableList }),
      'POST /api/documents': () => nextUploadReply(),
      'POST /api/applications/app-1/documents': () => nextLinkReply(),
    })

    renderDetail('/applications/app-1')
    const section = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    expect(await within(section).findByRole('option', { name: 'Initial Existing Doc (Indexed)' })).toBeTruthy()

    // 1. After 422 Indexing failed (paste), editing pasted text clears summary & Retry and uploads new text.
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourcePaste }))
    fireEvent.change(within(section).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const paste422Wrap = (
      await within(section).findByText(TEXT.applicationUpload422IndexingFailed('Graduate Data Analyst — job ad'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(paste422Wrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationUpload422IndexingFailed('Graduate Data Analyst — job ad'),
      TEXT.applicationViewDocument,
    ])
    expect(within(section).getByRole('button', { name: TEXT.applicationMarkAppliedRetry })).toBeTruthy()

    fireEvent.change(within(section).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: `${SYNTHETIC_AD_TEXT} Updated paste revision.` },
    })
    expect(
      within(section).queryByText(TEXT.applicationUpload422IndexingFailed('Graduate Data Analyst — job ad')),
    ).toBeNull()
    expect(within(section).queryByRole('button', { name: TEXT.applicationMarkAppliedRetry })).toBeNull()

    nextUploadReply = () => ({
      status: 201,
      body: makeDocumentItem({ doc_id: 'doc-new-paste', title: 'Graduate Data Analyst — job ad', file_type: 'txt' }),
    })
    nextLinkReply = () => ({
      status: 201,
      body: makeLinkedDocument({ document_id: 'doc-new-paste', title: 'Graduate Data Analyst — job ad', kind: 'job_ad' }),
    })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const newPasteWrap = (
      await within(section).findByText(TEXT.applicationDocumentLinked('Graduate Data Analyst — job ad'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(newPasteWrap)).toEqual([TEXT.applicationDocumentLinked('Graduate Data Analyst — job ad')])
    const pasteUpload = answered.filter((c) => c.path === '/api/documents' && c.method === 'POST').at(-1)
    expect(await pasteUpload.body.get('file').text()).toBe(`${SYNTHETIC_AD_TEXT} Updated paste revision.`)
    expect(answered.filter((c) => c.path === '/api/applications/app-1/documents' && c.method === 'POST').at(-1).body).toEqual({
      document: 'doc-new-paste',
      kind: 'job_ad',
    })

    // 2. Item 10: switching back to Existing reloads GET /api/documents and shows newly uploaded document;
    // then 422 Indexing failed (file) -> replacing file clears summary & uploads replacement file.
    availableList = [
      makeDocumentItem({ doc_id: 'doc-old-existing', title: 'Initial Existing Doc' }),
      makeDocumentItem({ doc_id: 'doc-new-paste', title: 'Just Uploaded Doc' }),
    ]
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    expect(await within(section).findByRole('option', { name: 'Initial Existing Doc (Indexed)' })).toBeTruthy()
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
    availableList = [
      ...availableList,
      makeDocumentItem({ doc_id: 'doc-brand-new', title: 'Arrived While Open Doc' }),
    ]
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourceExisting }))
    expect(await within(section).findByRole('option', { name: 'Arrived While Open Doc (Indexed)' })).toBeTruthy()

    // Back to Upload: 422 Indexing failed -> pick new file clears summary and links new id.
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
    nextUploadReply = () => ({
      status: 422,
      body: { doc_id: 'doc-422-file', title: 'First Resume', status: DOCUMENT_STATUS.indexingFailed },
    })
    pickFile(section, new File(['%PDF-1.4 v1'], 'first-resume.pdf', { type: 'application/pdf' }))
    fireEvent.change(within(section).getByRole('combobox', { name: TEXT.applicationDocumentKindLabel }), {
      target: { value: 'resume' },
    })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const file422Wrap = (await within(section).findByText(TEXT.applicationUpload422IndexingFailed('First Resume'))).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(file422Wrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationUpload422IndexingFailed('First Resume'),
      TEXT.applicationViewDocument,
    ])

    pickFile(section, new File(['%PDF-1.4 v2'], 'second-resume.pdf', { type: 'application/pdf' }))
    expect(within(section).queryByText(TEXT.applicationUpload422IndexingFailed('First Resume'))).toBeNull()

    nextUploadReply = () => ({
      status: 201,
      body: makeDocumentItem({ doc_id: 'doc-new-file', title: 'second-resume' }),
    })
    nextLinkReply = () => ({
      status: 201,
      body: makeLinkedDocument({ document_id: 'doc-new-file', title: 'second-resume', kind: 'resume' }),
    })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const newFileWrap = (await within(section).findByText(TEXT.applicationDocumentLinked('second-resume'))).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(newFileWrap)).toEqual([TEXT.applicationDocumentLinked('second-resume')])
    const fileUpload = answered.filter((c) => c.path === '/api/documents' && c.method === 'POST').at(-1)
    expect(fileUpload.body.get('file').name).toBe('second-resume.pdf')
    expect(answered.filter((c) => c.path === '/api/applications/app-1/documents' && c.method === 'POST').at(-1).body).toEqual({
      document: 'doc-new-file',
      kind: 'resume',
    })

    // 3. After Upload 201 + Link 429 (both paste and file), editing clears summary and sends fresh upload.
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    fireEvent.click(within(section).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
    pickFile(section, new File(['%PDF-1.4 cl1'], 'cover-1.pdf', { type: 'application/pdf' }))
    fireEvent.change(within(section).getByRole('combobox', { name: TEXT.applicationDocumentKindLabel }), {
      target: { value: 'cover_letter' },
    })
    nextUploadReply = () => ({ status: 201, body: makeDocumentItem({ doc_id: 'doc-201-file', title: 'cover-1' }) })
    nextLinkReply = () => ({ status: 429, headers: { 'Retry-After': '10' }, body: { detail: 'Throttled.' } })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const file201Wrap = (await within(section).findByText(TEXT.applicationStepUploaded('cover-1'))).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(file201Wrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationStepUploaded('cover-1'),
      TEXT.applicationDocumentLinkRateLimited('in 10 seconds'),
      TEXT.applicationNotLinked,
      TEXT.applicationViewDocument,
    ])

    pickFile(section, new File(['%PDF-1.4 cl2'], 'cover-2.pdf', { type: 'application/pdf' }))
    expect(within(section).queryByText(TEXT.applicationStepUploaded('cover-1'))).toBeNull()
    nextUploadReply = () => ({ status: 201, body: makeDocumentItem({ doc_id: 'doc-new-file-2', title: 'cover-2' }) })
    nextLinkReply = () => ({ status: 201, body: makeLinkedDocument({ document_id: 'doc-new-file-2', title: 'cover-2', kind: 'cover_letter' }) })
    fireEvent.click(within(section).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const cover2Wrap = (await within(section).findByText(TEXT.applicationDocumentLinked('cover-2'))).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(cover2Wrap)).toEqual([TEXT.applicationDocumentLinked('cover-2')])
    expect(answered.filter((c) => c.path === '/api/applications/app-1/documents' && c.method === 'POST').at(-1).body).toEqual({
      document: 'doc-new-file-2',
      kind: 'cover_letter',
    })

    // 4. Item 11: job_ad, resume and cover_letter are visible in Documents -> upload/paste refuses pre-upload!
    cleanup()
    const blockedAnswered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': {
        body: makeDetail({
          documents: [
            makeLinkedDocument({ document_id: 'doc-linked-ad', title: 'Linked Ad', kind: 'job_ad' }),
            makeLinkedDocument({ document_id: 'doc-linked-res', title: 'Linked Resume', kind: 'resume' }),
            makeLinkedDocument({ document_id: 'doc-linked-cl', title: 'Linked Cover', kind: 'cover_letter' }),
          ],
        }),
      },
      'GET /api/documents': { body: [] },
    })
    renderDetail('/applications/app-1')
    const blockedSection = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
    fireEvent.click(within(blockedSection).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))

    // Upload as 'cover_letter' while 'cover_letter' is linked.
    fireEvent.click(within(blockedSection).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
    pickFile(blockedSection, new File(['%PDF-1.4 dup-cl'], 'dup-cover.pdf', { type: 'application/pdf' }))
    fireEvent.change(within(blockedSection).getByRole('combobox', { name: TEXT.applicationDocumentKindLabel }), {
      target: { value: 'cover_letter' },
    })
    fireEvent.click(within(blockedSection).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const coverLetterBlockedWrap = (
      await within(blockedSection).findByText(TEXT.applicationCoverLetterAlreadyLinked)
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(coverLetterBlockedWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationCoverLetterAlreadyLinked,
      TEXT.applicationUnchanged,
    ])
    await waitFor(() => expect(document.activeElement).toBe(coverLetterBlockedWrap))

    // Upload as 'resume' while 'resume' is linked.
    fireEvent.change(within(blockedSection).getByRole('combobox', { name: TEXT.applicationDocumentKindLabel }), {
      target: { value: 'resume' },
    })
    fireEvent.click(within(blockedSection).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const resumeBlockedWrap = (
      await within(blockedSection).findByText(TEXT.applicationResumeAlreadyLinked)
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(resumeBlockedWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationResumeAlreadyLinked,
      TEXT.applicationUnchanged,
    ])
    await waitFor(() => expect(document.activeElement).toBe(resumeBlockedWrap))

    // Paste as job_ad while 'job_ad' is linked.
    fireEvent.click(within(blockedSection).getByRole('radio', { name: TEXT.applicationAdSourcePaste }))
    fireEvent.change(within(blockedSection).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    fireEvent.click(within(blockedSection).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const jobAdBlockedWrap = (
      await within(blockedSection).findByText(TEXT.applicationJobAdAlreadyLinked)
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(jobAdBlockedWrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationJobAdAlreadyLinked,
      TEXT.applicationUnchanged,
    ])
    expect(blockedAnswered.filter((call) => call.method === 'POST')).toHaveLength(0)

    // 5. After Upload 201 + Link 429 on Paste (documents: []), editing pasted text clears summary & skips old id.
    cleanup()
    let pasteStage = 0
    const pasteDiscardAnswered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail({ documents: [] }) },
      'GET /api/documents': { body: [] },
      'POST /api/documents': () => {
        pasteStage += 1
        return {
          status: 201,
          body: makeDocumentItem({
            doc_id: pasteStage === 1 ? 'doc-201-paste' : 'doc-new-paste-2',
            title: 'Graduate Data Analyst — job ad',
          }),
        }
      },
      'POST /api/applications/app-1/documents': () =>
        pasteStage === 1
          ? { status: 429, headers: { 'Retry-After': '15' }, body: { detail: 'Throttled.' } }
          : {
              status: 201,
              body: makeLinkedDocument({
                document_id: 'doc-new-paste-2',
                title: 'Graduate Data Analyst — job ad',
                kind: 'job_ad',
              }),
            },
    })
    renderDetail('/applications/app-1')
    const pasteSec = await waitFor(() => sectionNamed(TEXT.applicationDocumentsHeading))
    fireEvent.click(within(pasteSec).getByRole('button', { name: TEXT.applicationDocumentLinkOpen }))
    fireEvent.click(within(pasteSec).getByRole('radio', { name: TEXT.applicationAdSourcePaste }))
    fireEvent.change(within(pasteSec).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    fireEvent.click(within(pasteSec).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const paste201Wrap = (
      await within(pasteSec).findByText(TEXT.applicationStepUploaded('Graduate Data Analyst — job ad'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(paste201Wrap)).toEqual([
      TEXT.applicationDocumentLinkFailedTitle,
      TEXT.applicationStepUploaded('Graduate Data Analyst — job ad'),
      TEXT.applicationDocumentLinkRateLimited('in 15 seconds'),
      TEXT.applicationNotLinked,
      TEXT.applicationViewDocument,
    ])

    fireEvent.change(within(pasteSec).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: `${SYNTHETIC_AD_TEXT} Second draft.` },
    })
    expect(within(pasteSec).queryByText(TEXT.applicationStepUploaded('Graduate Data Analyst — job ad'))).toBeNull()
    fireEvent.click(within(pasteSec).getByRole('button', { name: TEXT.applicationDocumentLinkSubmit }))
    const pasteFinalWrap = (
      await within(pasteSec).findByText(TEXT.applicationDocumentLinked('Graduate Data Analyst — job ad'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(pasteFinalWrap)).toEqual([TEXT.applicationDocumentLinked('Graduate Data Analyst — job ad')])
    const finalPasteUpload = pasteDiscardAnswered.filter((c) => c.path === '/api/documents' && c.method === 'POST').at(-1)
    expect(await finalPasteUpload.body.get('file').text()).toBe(`${SYNTHETIC_AD_TEXT} Second draft.`)
    expect(
      pasteDiscardAnswered.filter((c) => c.path === '/api/applications/app-1/documents' && c.method === 'POST').at(-1).body,
    ).toEqual({ document: 'doc-new-paste-2', kind: 'job_ad' })
  })
})

describe('CR-02 / S7-1d Step 2: Mark as applied 3-step workflow and refusals', () => {
  it('hides Mark as applied when already Applied and shows updated job_ad_required wording on the Status dropdown', async () => {
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail({ status: 'Applied' }) },
      'GET /api/applications/app-2': { body: makeDetail({ application_id: 'app-2', status: 'Draft' }) },
      'POST /api/applications/app-2/status': {
        status: 409,
        body: { detail: 'RAW job ad required', code: JOB_AD_REQUIRED_CODE },
      },
    })

    renderDetail('/applications/app-1')
    await screen.findByRole('heading', { level: 1, name: 'Graduate Data Analyst' })
    expect(screen.queryByRole('button', { name: TEXT.applicationMarkAppliedOpen })).toBeNull()

    cleanup()
    renderDetail('/applications/app-2')
    const select = await screen.findByRole('combobox', { name: TEXT.applicationStatusLabel })
    fireEvent.change(select, { target: { value: 'Applied' } })
    fireEvent.click(screen.getByRole('button', { name: TEXT.applicationStatusSubmit }))

    const jobAdNotice = (await screen.findByText(TEXT.applicationStatusJobAdRequired)).closest('.applications-form__summary')
    expect(summaryParagraphs(jobAdNotice)).toEqual([
      TEXT.applicationStatusFailedTitle,
      TEXT.applicationStatusJobAdRequired,
      TEXT.applicationUnchanged,
    ])
    expect(TEXT.applicationStatusJobAdRequired).toContain('Mark as applied')
    expect(TEXT.applicationStatusJobAdRequired).not.toContain('not available in the web app yet')
  })

  it('runs the 3-call sequence (paste -> link -> Applied), updates pill, Documents list and focus', async () => {
    const detail = makeDetail({ status: 'Draft', documents: [] })
    const uploadHold = heldResponse()
    const linkHold = heldResponse()
    const statusHold = heldResponse()

    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: detail },
      'POST /api/documents': () => uploadHold.route(),
      'POST /api/applications/app-1/documents': () => linkHold.route(),
      'POST /api/applications/app-1/status': () => statusHold.route(),
    })

    renderDetail('/applications/app-1')
    const statusSection = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    const headerPill = () => document.querySelector('.application-detail__header-meta .application-status')
    expect(headerPill()?.textContent).toBe('Draft')

    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    const panelHeading = await within(statusSection).findByRole('heading', {
      level: 3,
      name: TEXT.applicationMarkAppliedHeading,
    })
    await waitFor(() => expect(document.activeElement).toBe(panelHeading))

    expect(within(statusSection).getByText(TEXT.applicationMarkAppliedSnapshotHint)).toBeTruthy()
    expect(within(statusSection).getByText(TEXT.applicationUploadVisibilityNote)).toBeTruthy()
    expect(document.body.textContent).not.toContain(TEXT.visibilityFixed)

    fireEvent.change(within(statusSection).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))

    // Observe step 1 progress, then release Call 1.
    expect(await within(statusSection).findByText(TEXT.applicationMarkAppliedUploading)).toBeTruthy()
    uploadHold.release({
      status: 201,
      body: makeDocumentItem({ doc_id: 'doc-ad-new', title: 'Graduate Data Analyst — job ad', file_type: 'txt' }),
    })

    // Observe step 2 progress, then release Call 2.
    expect(await within(statusSection).findByText(TEXT.applicationMarkAppliedLinking)).toBeTruthy()
    linkHold.release({
      status: 201,
      body: makeLinkedDocument({
        document_id: 'doc-ad-new',
        title: 'Graduate Data Analyst — job ad',
        file_type: 'txt',
        kind: APPLICATION_DOCUMENT_JOB_AD,
        linked_at: '2026-12-01T10:00:00+11:00',
      }),
    })

    // Observe step 3 progress, then release Call 3.
    expect(await within(statusSection).findByText(TEXT.applicationMarkAppliedUpdating)).toBeTruthy()
    statusHold.release({
      body: {
        ...detail,
        status: 'Applied',
        status_events: [
          ...detail.status_events,
          {
            status_event_id: 'event-2',
            sequence: 2,
            from_status: 'Draft',
            to_status: 'Applied',
            changed_at: '2026-12-01T10:00:05+11:00',
          },
        ],
        documents: [
          makeLinkedDocument({
            document_id: 'doc-ad-new',
            title: 'Graduate Data Analyst — job ad',
            file_type: 'txt',
            kind: APPLICATION_DOCUMENT_JOB_AD,
            linked_at: '2026-12-01T10:00:00+11:00',
          }),
        ],
      },
    })

    expect(await within(statusSection).findByText(TEXT.applicationStatusUpdated('Applied'))).toBeTruthy()
    expect(headerPill()?.textContent).toBe('Applied')
    expect(within(statusSection).queryByRole('button', { name: TEXT.applicationMarkAppliedOpen })).toBeNull()

    const statusNoticeWrap = within(statusSection)
      .getByText(TEXT.applicationStatusUpdated('Applied'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(statusNoticeWrap)).toEqual([TEXT.applicationStatusUpdated('Applied')])
    await waitFor(() => expect(document.activeElement).toBe(statusNoticeWrap))

    // History list ends with Draft to Applied in sequence order.
    const historyItems = within(within(statusSection).getByRole('list', { name: TEXT.applicationHistoryHeading }))
      .getAllByRole('listitem')
      .map((item) => item.textContent)
    expect(historyItems).toEqual([
      `${TEXT.applicationHistoryCreated('Draft')}${formatDate('2026-11-20T09:15:00+11:00')}`,
      `${TEXT.applicationHistoryChanged('Draft', 'Applied')}${formatDate('2026-12-01T10:00:05+11:00')}`,
    ])

    // Call order: 1. POST /api/documents, 2. POST /documents link, 3. POST /status.
    const writeCalls = answered.filter((call) => call.method === 'POST')
    expect(writeCalls.map((call) => call.path)).toEqual([
      '/api/documents',
      '/api/applications/app-1/documents',
      '/api/applications/app-1/status',
    ])
    expect(writeCalls[0].body.get('title')).toBe('Graduate Data Analyst — job ad')
    expect(writeCalls[0].body.getAll('visible_to_roles')).toEqual([EMPLOYEE.role])
    expect(await writeCalls[0].body.get('file').text()).toBe(SYNTHETIC_AD_TEXT)
    expect(writeCalls[1].body).toEqual({ document: 'doc-ad-new', kind: 'job_ad' })
    expect(writeCalls[2].body).toEqual({ status: 'Applied' })

    const docsSection = sectionNamed(TEXT.applicationDocumentsHeading)
    expect(within(docsSection).getByRole('link', { name: 'Graduate Data Analyst — job ad' })).toBeTruthy()

    // Trimmed custom pasted title + slugged filename in Mark as applied.
    cleanup()
    const customAnswered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail({ status: 'Draft', documents: [] }) },
      'POST /api/documents': {
        status: 201,
        body: makeDocumentItem({ doc_id: 'doc-custom-applied', title: 'Custom Applied Job Ad', file_type: 'txt' }),
      },
      'POST /api/applications/app-1/documents': {
        status: 201,
        body: makeLinkedDocument({
          document_id: 'doc-custom-applied',
          title: 'Custom Applied Job Ad',
          file_type: 'txt',
          kind: APPLICATION_DOCUMENT_JOB_AD,
        }),
      },
      'POST /api/applications/app-1/status': {
        body: makeDetail({
          status: 'Applied',
          documents: [makeLinkedDocument({ document_id: 'doc-custom-applied', title: 'Custom Applied Job Ad', kind: 'job_ad' })],
        }),
      },
    })
    renderDetail('/applications/app-1')
    const customStatus = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(customStatus).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.change(within(customStatus).getByLabelText(TEXT.applicationJobAdTitleLabel), {
      target: { value: '  Custom Applied Job Ad  ' },
    })
    fireEvent.change(within(customStatus).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    fireEvent.click(within(customStatus).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    const customStatusWrap = (await within(customStatus).findByText(TEXT.applicationStatusUpdated('Applied'))).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(customStatusWrap)).toEqual([TEXT.applicationStatusUpdated('Applied')])
    const customUpload = customAnswered.find((call) => call.path === '/api/documents' && call.method === 'POST')
    expect(customUpload.body.get('title')).toBe('Custom Applied Job Ad')
    expect(customUpload.body.get('file').name).toBe('job-ad-custom-applied-job-ad.txt')
  })

  it.each([EMPLOYEE, ADMINISTRATOR])(
    'runs the 3-call sequence via file upload for $role with visible_to_roles narrowed to [$role] and no visibilityFixed',
    async (user) => {
      const answered = serveApi({
        'GET /api/auth/me': { body: user },
        'GET /api/applications/app-1': { body: makeDetail({ status: 'Draft' }) },
        'POST /api/documents': {
          status: 201,
          body: makeDocumentItem({ doc_id: 'doc-pdf-ad', title: 'Job Ad PDF', file_type: 'pdf' }),
        },
        'POST /api/applications/app-1/documents': {
          status: 201,
          body: makeLinkedDocument({
            document_id: 'doc-pdf-ad',
            title: 'Job Ad PDF',
            file_type: 'pdf',
            kind: 'job_ad',
          }),
        },
        'POST /api/applications/app-1/status': {
          body: makeDetail({
            status: 'Applied',
            documents: [makeLinkedDocument({ document_id: 'doc-pdf-ad', title: 'Job Ad PDF', kind: 'job_ad' })],
          }),
        },
      })

      renderDetail('/applications/app-1')
      const statusSection = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
      fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))

      fireEvent.click(within(statusSection).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
      expect(document.body.textContent).not.toContain(TEXT.visibilityFixed)

      const fileInput = within(statusSection).getByLabelText(TEXT.applicationDocumentFileLabel)
      fireEvent.change(fileInput, {
        target: { files: [new File(['%PDF-1.4 job ad'], 'job-ad.pdf', { type: 'application/pdf' })] },
      })
      fireEvent.change(within(statusSection).getByLabelText(TEXT.applicationDocumentTitleLabel), {
        target: { value: 'Job Ad PDF' },
      })
      fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))

      expect(await within(statusSection).findByText(TEXT.applicationStatusUpdated('Applied'))).toBeTruthy()
      expect(document.querySelector('.application-detail__header-meta .application-status')?.textContent).toBe('Applied')
      const statusNoticeWrap = within(statusSection)
        .getByText(TEXT.applicationStatusUpdated('Applied'))
        .closest('.applications-form__summary')
      expect(summaryParagraphs(statusNoticeWrap)).toEqual([TEXT.applicationStatusUpdated('Applied')])
      await waitFor(() => expect(document.activeElement).toBe(statusNoticeWrap))
      expect(within(sectionNamed(TEXT.applicationDocumentsHeading)).getByRole('link', { name: 'Job Ad PDF' })).toBeTruthy()

      const uploadCall = answered.find((call) => call.path === '/api/documents' && call.method === 'POST')
      expect(uploadCall.body.get('title')).toBe('Job Ad PDF')
      expect(uploadCall.body.get('file').name).toBe('job-ad.pdf')
      expect(uploadCall.body.getAll('visible_to_roles')).toEqual([user.role])
      const linkCall = answered.find(
        (call) => call.path === '/api/applications/app-1/documents' && call.method === 'POST',
      )
      expect(linkCall.body).toEqual({ document: 'doc-pdf-ad', kind: 'job_ad' })
      const statusCall = answered.find(
        (call) => call.path === '/api/applications/app-1/status' && call.method === 'POST',
      )
      expect(statusCall.body).toEqual({ status: 'Applied' })
    },
  )

  it('shows non-text docs as unavailable in the Mark as applied picker, handles load/retry/reopen/empty/all-linked states, and links a usable existing doc in 2 calls', async () => {
    let listReply = () => ({ status: 500, body: { detail: 'Documents DB timeout' } })
    const allDocsPayload = [
      makeDocumentItem({ doc_id: 'doc-linked-other', title: 'Already Linked Doc', status: DOCUMENT_STATUS.indexed }),
      makeDocumentItem({ doc_id: 'doc-indexed', title: 'Indexed Ad', status: DOCUMENT_STATUS.indexed }),
      makeDocumentItem({ doc_id: 'doc-partial', title: 'Partial Ad', status: DOCUMENT_STATUS.partiallyIndexed }),
      makeDocumentItem({ doc_id: 'doc-idx-fail', title: 'Stored Text Ad', status: DOCUMENT_STATUS.indexingFailed }),
      makeDocumentItem({ doc_id: 'doc-ext-fail', title: 'Empty Scan', status: DOCUMENT_STATUS.extractionFailed }),
      makeDocumentItem({ doc_id: 'doc-short', title: 'Short File', status: DOCUMENT_STATUS.insufficientContent }),
      makeDocumentItem({ doc_id: 'doc-huge', title: 'Huge File', status: DOCUMENT_STATUS.tooLargeToIndex }),
    ]

    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': {
        body: makeDetail({
          status: 'Draft',
          documents: [makeLinkedDocument({ document_id: 'doc-linked-other', title: 'Already Linked Doc', kind: 'other' })],
        }),
      },
      'GET /api/documents': () => listReply(),
      'POST /api/applications/app-1/documents': {
        status: 201,
        body: makeLinkedDocument({ document_id: 'doc-idx-fail', title: 'Stored Text Ad', status: DOCUMENT_STATUS.indexingFailed, kind: 'job_ad' }),
      },
      'POST /api/applications/app-1/status': {
        body: makeDetail({
          status: 'Applied',
          documents: [
            makeLinkedDocument({ document_id: 'doc-idx-fail', title: 'Stored Text Ad', status: DOCUMENT_STATUS.indexingFailed, kind: 'job_ad' }),
            makeLinkedDocument({ document_id: 'doc-linked-other', title: 'Already Linked Doc', kind: 'other' }),
          ],
        }),
      },
    })

    renderDetail('/applications/app-1')
    const statusSection = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.click(within(statusSection).getByRole('radio', { name: TEXT.applicationAdSourceExisting }))

    // Initial 500 load error + Retry recovery.
    expect(await within(statusSection).findByText(TEXT.applicationDocumentsListFailed)).toBeTruthy()
    expect(document.body.textContent).not.toContain('Documents DB timeout')
    listReply = () => ({ body: allDocsPayload })
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.uploadRetry }))
    expect(await within(statusSection).findByRole('combobox', { name: TEXT.applicationDocumentSelectLabel })).toBeTruthy()

    // Cancel and re-open must discard cached list and fetch fresh docs.
    const loadsBeforeReopen = answered.filter((call) => call.path === '/api/documents' && call.method === 'GET').length
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationEditCancel }))
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.click(within(statusSection).getByRole('radio', { name: TEXT.applicationAdSourceExisting }))

    const docSelect = await within(statusSection).findByRole('combobox', { name: TEXT.applicationDocumentSelectLabel })
    expect(answered.filter((call) => call.path === '/api/documents' && call.method === 'GET').length).toBe(
      loadsBeforeReopen + 1,
    )
    const options = [...docSelect.options]
    // Omits doc-linked-other; leaves usable statuses enabled and disables the 3 non-text statuses with reason.
    expect(options.map((opt) => opt.value)).toEqual([
      '',
      'doc-indexed',
      'doc-partial',
      'doc-idx-fail',
      'doc-ext-fail',
      'doc-short',
      'doc-huge',
    ])
    expect(options.find((opt) => opt.value === 'doc-indexed').disabled).toBe(false)
    expect(options.find((opt) => opt.value === 'doc-partial').disabled).toBe(false)
    expect(options.find((opt) => opt.value === 'doc-idx-fail').disabled).toBe(false)
    for (const [val, title, statusText] of [
      ['doc-ext-fail', 'Empty Scan', DOCUMENT_STATUS.extractionFailed],
      ['doc-short', 'Short File', DOCUMENT_STATUS.insufficientContent],
      ['doc-huge', 'Huge File', DOCUMENT_STATUS.tooLargeToIndex],
    ]) {
      const opt = options.find((o) => o.value === val)
      expect(opt.disabled).toBe(true)
      expect(opt.textContent).toBe(TEXT.applicationDocumentUnavailableNoText(title, statusText))
    }

    // Item 10: switching away to Paste and back to Existing within the open panel reloads fresh docs.
    fireEvent.click(within(statusSection).getByRole('radio', { name: TEXT.applicationAdSourcePaste }))
    listReply = () => ({
      body: [
        ...allDocsPayload,
        makeDocumentItem({ doc_id: 'doc-arrived-late', title: 'Newly Uploaded Ad', status: DOCUMENT_STATUS.indexed }),
      ],
    })
    fireEvent.click(within(statusSection).getByRole('radio', { name: TEXT.applicationAdSourceExisting }))
    expect(await within(statusSection).findByRole('option', { name: 'Newly Uploaded Ad (Indexed)' })).toBeTruthy()
    const refreshedSelect = within(statusSection).getByRole('combobox', { name: TEXT.applicationDocumentSelectLabel })

    // Choosing Indexing failed (which has stored text) completes in 2 calls: link -> status with exact link body.
    fireEvent.change(refreshedSelect, { target: { value: 'doc-idx-fail' } })
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    const existingTwoCallWrap = (
      await within(statusSection).findByText(TEXT.applicationStatusUpdated('Applied'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(existingTwoCallWrap)).toEqual([TEXT.applicationStatusUpdated('Applied')])
    const twoCalls = answered.filter((call) => call.method === 'POST')
    expect(twoCalls.map((call) => call.path)).toEqual([
      '/api/applications/app-1/documents',
      '/api/applications/app-1/status',
    ])
    expect(twoCalls[0].body).toEqual({ document: 'doc-idx-fail', kind: 'job_ad' })

    // Empty list, all-already-linked, and none-usable states in the Mark as applied picker.
    for (const [docsList, expectedEmptyText] of [
      [[], TEXT.applicationDocumentsNoneAvailable],
      [
        [makeDocumentItem({ doc_id: 'doc-already', title: 'Already Linked', status: DOCUMENT_STATUS.indexed })],
        TEXT.applicationDocumentsAllLinked,
      ],
      [
        [makeDocumentItem({ doc_id: 'doc-only-short', title: 'Too Short', status: DOCUMENT_STATUS.insufficientContent })],
        TEXT.applicationDocumentsNoneUsable,
      ],
    ]) {
      cleanup()
      serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': {
          body: makeDetail({
            status: 'Draft',
            documents: [makeLinkedDocument({ document_id: 'doc-already', title: 'Already Linked', kind: 'other' })],
          }),
        },
        'GET /api/documents': { body: docsList },
      })
      renderDetail('/applications/app-1')
      const nextStatus = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
      fireEvent.click(within(nextStatus).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
      fireEvent.click(within(nextStatus).getByRole('radio', { name: TEXT.applicationAdSourceExisting }))
      expect(await within(nextStatus).findByText(expectedEmptyText)).toBeTruthy()
    }
  })

  it('uses 1 call when a usable job ad is already linked and refuses when linked job ad has no text', async () => {
    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': {
        body: makeDetail({
          status: 'Draft',
          documents: [makeLinkedDocument({ document_id: 'doc-ready', title: 'Ready Job Ad', kind: 'job_ad', status: DOCUMENT_STATUS.indexed })],
        }),
      },
      'POST /api/applications/app-1/status': {
        body: makeDetail({
          status: 'Applied',
          documents: [makeLinkedDocument({ document_id: 'doc-ready', title: 'Ready Job Ad', kind: 'job_ad', status: DOCUMENT_STATUS.indexed })],
        }),
      },
    })

    renderDetail('/applications/app-1')
    const statusSection = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    expect(await within(statusSection).findByText(TEXT.applicationMarkAppliedReady('Ready Job Ad'))).toBeTruthy()
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    const oneCallWrap = (await within(statusSection).findByText(TEXT.applicationStatusUpdated('Applied'))).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(oneCallWrap)).toEqual([TEXT.applicationStatusUpdated('Applied')])
    expect(answered.filter((call) => call.method === 'POST').map((call) => call.path)).toEqual([
      '/api/applications/app-1/status',
    ])

    cleanup()
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': {
        body: makeDetail({
          status: 'Draft',
          documents: [
            makeLinkedDocument({
              document_id: 'doc-bad-ad',
              title: 'Blank Scan Ad',
              kind: 'job_ad',
              status: DOCUMENT_STATUS.extractionFailed,
            }),
          ],
        }),
      },
    })
    renderDetail('/applications/app-1')
    const secondStatus = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(secondStatus).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    expect(await within(secondStatus).findByText(TEXT.applicationMarkAppliedUnusableAd('Blank Scan Ad'))).toBeTruthy()
    expect(within(secondStatus).queryByRole('button', { name: TEXT.applicationMarkAppliedSubmit })).toBeNull()
  })

  it('fails closed when user.role is missing in Mark as applied, validates blank paste, and restores focus on Cancel', async () => {
    const answered = serveApi({
      'GET /api/auth/me': { body: { id: 'user-no-role', name: 'No Role', email: 'norole@example.com' } },
      'GET /api/applications/app-1': { body: makeDetail({ status: 'Draft' }) },
    })

    renderDetail('/applications/app-1')
    const statusSection = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))

    // Empty text validation + focus on summary.
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    expect(await within(statusSection).findByText(VALIDATION.applicationJobAdTextRequired)).toBeTruthy()
    const valSummary = within(statusSection).getByText(TEXT.checkHighlightedFields).closest('.applications-form__summary')
    expect(summaryParagraphs(valSummary)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.checkHighlightedFields,
    ])
    await waitFor(() => expect(document.activeElement).toBe(valSummary))

    // Valid paste text with missing role fails closed before sending anything.
    fireEvent.change(within(statusSection).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    expect(await within(statusSection).findByText(TEXT.applicationUploadRoleMissing)).toBeTruthy()
    const roleSummary = within(statusSection)
      .getByText(TEXT.applicationUploadRoleMissing)
      .closest('.applications-form__summary')
    expect(summaryParagraphs(roleSummary)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationUploadRoleMissing,
    ])
    await waitFor(() => expect(document.activeElement).toBe(roleSummary))
    expect(answered.filter((call) => call.method === 'POST')).toHaveLength(0)

    // Cancel returns focus to Mark as applied button.
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationEditCancel }))
    await waitFor(() =>
      expect(document.activeElement).toBe(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedOpen })),
    )
  })

  it('handles Call 1 failures (422 Indexing failed retry, 422 non-text, 400 titleError, 409, 429s) without changing status', async () => {
    let uploadReply = () => ({ status: 400, body: { title: ['Provide a shorter title.'] } })

    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail({ status: 'Draft' }) },
      'POST /api/documents': () => uploadReply(),
      'POST /api/applications/app-1/documents': {
        status: 201,
        body: makeLinkedDocument({
          document_id: 'doc-422-ad',
          title: 'Graduate Data Analyst — job ad',
          file_type: 'txt',
          status: DOCUMENT_STATUS.indexingFailed,
          kind: 'job_ad',
        }),
      },
      'POST /api/applications/app-1/status': {
        body: makeDetail({
          status: 'Applied',
          documents: [
            makeLinkedDocument({
              document_id: 'doc-422-ad',
              title: 'Graduate Data Analyst — job ad',
              file_type: 'txt',
              status: DOCUMENT_STATUS.indexingFailed,
              kind: 'job_ad',
            }),
          ],
        }),
      },
    })

    renderDetail('/applications/app-1')
    const statusSection = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.change(within(statusSection).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })

    const submitPanel = () =>
      fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))

    // 400 titleError highlights Job ad title field and focuses error summary.
    submitPanel()
    expect(await within(statusSection).findByText('Provide a shorter title.')).toBeTruthy()
    const titleField = within(statusSection).getByLabelText(TEXT.applicationJobAdTitleLabel)
    expect(titleField.getAttribute('aria-invalid')).toBe('true')
    const titleErrWrap = within(statusSection)
      .getByText(TEXT.checkHighlightedFields)
      .closest('.applications-form__summary')
    expect(summaryParagraphs(titleErrWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.checkHighlightedFields,
      TEXT.applicationStatusLeftUnchanged,
    ])
    await waitFor(() => expect(document.activeElement).toBe(titleErrWrap))

    // 403, 413, 415, 500 refusals on Call 1 with focus on summary.
    for (const [status, expectedText] of [
      [403, TEXT.uploadNotPermitted],
      [413, VALIDATION.fileTooLarge],
      [415, VALIDATION.fileTypeUnsupported],
      [500, 'Something went wrong. Please try again.'],
    ]) {
      uploadReply = () => ({ status, body: { detail: `RAW ${status}` } })
      submitPanel()
      const errWrap = (await within(statusSection).findByText(expectedText)).closest('.applications-form__summary')
      expect(summaryParagraphs(errWrap)).toEqual([
        TEXT.applicationMarkAppliedFailedTitle,
        expectedText,
        TEXT.applicationStatusLeftUnchanged,
      ])
      await waitFor(() => expect(document.activeElement).toBe(errWrap))
    }

    // 409 duplicate.
    uploadReply = () => ({ status: 409, body: { detail: 'Dup' } })
    submitPanel()
    const dupWrap = (await within(statusSection).findByText(TEXT.uploadDuplicate)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(dupWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.uploadDuplicate,
      TEXT.applicationUploadDuplicateUseExisting,
      TEXT.applicationStatusLeftUnchanged,
    ])

    // 429 rate limit + 429 ingestion_in_flight use application-page upload limit wording (never queue wording).
    uploadReply = () => ({ status: 429, headers: { 'Retry-After': '45' }, body: { detail: 'Throttled.' } })
    submitPanel()
    const rateWrap = (await within(statusSection).findByText(TEXT.applicationUploadRateLimited('in 45 seconds'))).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(rateWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationUploadRateLimited('in 45 seconds'),
      TEXT.applicationStatusLeftUnchanged,
    ])
    expect(within(statusSection).queryByText(TEXT.uploadLimitReached('in 45 seconds'))).toBeNull()
    expect(document.body.textContent).not.toContain('queue')

    uploadReply = () => ({ status: 429, body: { detail: 'Busy', code: INGESTION_IN_FLIGHT_CODE } })
    submitPanel()
    const inFlightWrap = (await within(statusSection).findByText(TEXT.applicationUploadInFlight)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(inFlightWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationUploadInFlight,
      TEXT.applicationStatusLeftUnchanged,
    ])
    expect(within(statusSection).queryByText(TEXT.uploadInFlight)).toBeNull()

    // 422 Extraction failed -> saved without usable text, never linked, exact summary, focuses summary.
    uploadReply = () => ({
      status: 422,
      body: {
        doc_id: 'doc-422-bad',
        title: 'Graduate Data Analyst — job ad',
        file_type: 'txt',
        status: DOCUMENT_STATUS.extractionFailed,
      },
    })
    submitPanel()
    expect(await within(statusSection).findByText(TEXT.applicationUpload422NoText('Graduate Data Analyst — job ad'))).toBeTruthy()
    expect(within(statusSection).getByRole('link', { name: TEXT.applicationViewDocument }).getAttribute('href')).toBe(
      '/documents/doc-422-bad',
    )
    const extFailWrap = within(statusSection)
      .getByText(TEXT.applicationUpload422NoText('Graduate Data Analyst — job ad'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(extFailWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationUpload422NoText('Graduate Data Analyst — job ad'),
      TEXT.processingFailedExtraction,
      TEXT.applicationStatusLeftUnchanged,
      TEXT.applicationViewDocument,
    ])
    await waitFor(() => expect(document.activeElement).toBe(extFailWrap))
    expect(document.querySelector('.application-detail__header-meta .application-status')?.textContent).toBe('Draft')
    expect(answered.filter((call) => call.path === '/api/applications/app-1/documents')).toHaveLength(0)

    // 422 Indexing failed -> keeps doc_id, exact summary, focuses summary, Try again skips Call 1 and completes Call 2 + Call 3!
    uploadReply = () => ({
      status: 422,
      body: {
        doc_id: 'doc-422-ad',
        title: 'Graduate Data Analyst — job ad',
        file_type: 'txt',
        status: DOCUMENT_STATUS.indexingFailed,
      },
    })
    submitPanel()
    expect(
      await within(statusSection).findByText(TEXT.applicationUpload422IndexingFailed('Graduate Data Analyst — job ad')),
    ).toBeTruthy()
    expect(within(statusSection).getByRole('link', { name: TEXT.applicationViewDocument }).getAttribute('href')).toBe(
      '/documents/doc-422-ad',
    )
    const idx422Wrap = within(statusSection)
      .getByText(TEXT.applicationUpload422IndexingFailed('Graduate Data Analyst — job ad'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(idx422Wrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationUpload422IndexingFailed('Graduate Data Analyst — job ad'),
      TEXT.applicationStatusLeftUnchanged,
      TEXT.applicationViewDocument,
    ])
    await waitFor(() => expect(document.activeElement).toBe(idx422Wrap))

    const callsBeforeRetry = answered.length
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedRetry }))
    const appliedWrap = (await within(statusSection).findByText(TEXT.applicationStatusUpdated('Applied'))).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(appliedWrap)).toEqual([TEXT.applicationStatusUpdated('Applied')])
    const retryCalls = answered.slice(callsBeforeRetry)
    expect(retryCalls.map((call) => `${call.method} ${call.path}`)).toEqual([
      'POST /api/applications/app-1/documents',
      'POST /api/applications/app-1/status',
    ])
    expect(retryCalls[0].body).toEqual({ document: 'doc-422-ad', kind: 'job_ad' })
    expect(retryCalls[1].body).toEqual({ status: 'Applied' })
    expect(document.querySelector('.application-detail__header-meta .application-status')?.textContent).toBe('Applied')
  })

  it('handles Call 2 and Call 3 partial failures in Mark as applied and retries from the earliest incomplete step', async () => {
    let linkReply = () => ({
      status: 409,
      body: { detail: 'RAW ad already linked', code: JOB_AD_ALREADY_LINKED_CODE },
    })
    let statusReply = () => ({
      status: 429,
      headers: { 'Retry-After': '50' },
      body: { detail: 'Request was throttled.' },
    })

    const detail = makeDetail({ status: 'Draft' })
    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: detail },
      'POST /api/documents': {
        status: 201,
        body: makeDocumentItem({ doc_id: 'doc-saved-ad', title: 'Graduate Data Analyst — job ad', file_type: 'txt' }),
      },
      'POST /api/applications/app-1/documents': () => linkReply(),
      'POST /api/applications/app-1/status': () => statusReply(),
    })

    renderDetail({ pathname: '/applications/app-1', state: { from: '?status=Draft' } })
    const statusSection = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    const headerPill = () => document.querySelector('.application-detail__header-meta .application-status')

    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.change(within(statusSection).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))

    // Call 1 succeeded (201), Call 2 failed (409 job_ad_already_linked) -> exact summary, no "Nothing was changed.", stays Draft.
    expect(await within(statusSection).findByText(TEXT.applicationStepUploaded('Graduate Data Analyst — job ad'))).toBeTruthy()
    const call2ErrWrap = within(statusSection)
      .getByText(TEXT.applicationJobAdAlreadyLinked)
      .closest('.applications-form__summary')
    expect(summaryParagraphs(call2ErrWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationStepUploaded('Graduate Data Analyst — job ad'),
      TEXT.applicationJobAdAlreadyLinked,
      TEXT.applicationNotLinked,
      TEXT.applicationStatusLeftUnchanged,
      TEXT.applicationViewDocument,
    ])
    expect(call2ErrWrap.textContent).not.toContain('Nothing was changed')
    expect(within(statusSection).getByRole('link', { name: TEXT.applicationViewDocument }).getAttribute('href')).toBe(
      '/documents/doc-saved-ad',
    )
    expect(headerPill()?.textContent).toBe('Draft')
    await waitFor(() => expect(document.activeElement).toBe(call2ErrWrap))

    // Call 2 429 with Retry-After + 404 with back link without re-uploading, verifying kept id and exact summaries.
    linkReply = () => ({
      status: 429,
      headers: { 'Retry-After': '20' },
      body: { detail: 'Request was throttled.' },
    })
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedRetry }))
    const call2RateWrap = (
      await within(statusSection).findByText(TEXT.applicationDocumentLinkRateLimited('in 20 seconds'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(call2RateWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationStepUploaded('Graduate Data Analyst — job ad'),
      TEXT.applicationDocumentLinkRateLimited('in 20 seconds'),
      TEXT.applicationNotLinked,
      TEXT.applicationStatusLeftUnchanged,
      TEXT.applicationViewDocument,
    ])
    expect(call2RateWrap.textContent).not.toContain('Nothing was changed')
    expect(answered.filter((call) => call.path === '/api/documents' && call.method === 'POST')).toHaveLength(1)
    expect(answered.at(-1)).toMatchObject({
      method: 'POST',
      path: '/api/applications/app-1/documents',
      body: { document: 'doc-saved-ad', kind: 'job_ad' },
    })

    linkReply = () => ({ status: 404, body: { detail: 'Not found.' } })
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedRetry }))
    const call2NotFoundWrap = (await within(statusSection).findByText(TEXT.applicationDocumentNotFound)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(call2NotFoundWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationStepUploaded('Graduate Data Analyst — job ad'),
      TEXT.applicationDocumentNotFound,
      TEXT.applicationNotLinked,
      TEXT.applicationStatusLeftUnchanged,
      TEXT.applicationViewDocument,
      TEXT.applicationBackToList,
    ])
    expect(call2NotFoundWrap.textContent).not.toContain('Nothing was changed')
    expect(within(call2NotFoundWrap).getByRole('link', { name: TEXT.applicationBackToList }).getAttribute('href')).toBe(
      '/applications?status=Draft',
    )
    expect(answered.at(-1)).toMatchObject({
      method: 'POST',
      path: '/api/applications/app-1/documents',
      body: { document: 'doc-saved-ad', kind: 'job_ad' },
    })

    // Retry succeeds Call 2 (201), Call 3 fails 429 -> job ad is now shown in Documents, status stays Draft, retry runs Call 3 only!
    linkReply = () => ({
      status: 201,
      body: makeLinkedDocument({
        document_id: 'doc-saved-ad',
        title: 'Graduate Data Analyst — job ad',
        file_type: 'txt',
        kind: 'job_ad',
      }),
    })
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedRetry }))

    expect(
      await within(statusSection).findByText(TEXT.applicationStepUploadedAndLinked('Graduate Data Analyst — job ad')),
    ).toBeTruthy()
    expect(answered.slice(-2)).toMatchObject([
      { method: 'POST', path: '/api/applications/app-1/documents', body: { document: 'doc-saved-ad', kind: 'job_ad' } },
      { method: 'POST', path: '/api/applications/app-1/status', body: { status: 'Applied' } },
    ])
    const call3ErrWrap = within(statusSection)
      .getByText(TEXT.applicationStatusRateLimited('in 50 seconds'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(call3ErrWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationStepUploadedAndLinked('Graduate Data Analyst — job ad'),
      TEXT.applicationStatusRateLimited('in 50 seconds'),
      TEXT.applicationStatusLeftUnchanged,
    ])
    expect(call3ErrWrap.textContent).not.toContain('Nothing was changed')
    expect(headerPill()?.textContent).toBe('Draft')
    expect(within(sectionNamed(TEXT.applicationDocumentsHeading)).getByRole('link', { name: 'Graduate Data Analyst — job ad' })).toBeTruthy()
    await waitFor(() => expect(document.activeElement).toBe(call3ErrWrap))

    // Call 3 409 too_many_status_changes + 404 with back link, then 200 Applied -> ran Call 3 only!
    const linksBeforeCall3Retry = answered.filter((call) => call.path === '/api/applications/app-1/documents').length
    statusReply = () => ({ status: 409, body: { detail: 'Cap hit.', code: TOO_MANY_STATUS_CHANGES_CODE } })
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedRetry }))
    const call3LimitWrap = (await within(statusSection).findByText(TEXT.applicationStatusAtLimit)).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(call3LimitWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationStepUploadedAndLinked('Graduate Data Analyst — job ad'),
      TEXT.applicationStatusAtLimit,
      TEXT.applicationStatusLeftUnchanged,
    ])
    expect(call3LimitWrap.textContent).not.toContain('Nothing was changed')

    statusReply = () => ({ status: 404, body: { detail: 'Not found.' } })
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedRetry }))
    const call3NotFound = await within(statusSection).findByText(TEXT.applicationNotFound)
    const call3NotFoundWrap = call3NotFound.closest('.applications-form__summary')
    expect(summaryParagraphs(call3NotFoundWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationStepUploadedAndLinked('Graduate Data Analyst — job ad'),
      TEXT.applicationNotFound,
      TEXT.applicationStatusLeftUnchanged,
      TEXT.applicationBackToList,
    ])
    expect(call3NotFoundWrap.textContent).not.toContain('Nothing was changed')
    expect(within(call3NotFoundWrap).getByRole('link', { name: TEXT.applicationBackToList }).getAttribute('href')).toBe(
      '/applications?status=Draft',
    )

    statusReply = () => ({
      body: {
        ...detail,
        status: 'Applied',
        documents: [
          makeLinkedDocument({
            document_id: 'doc-saved-ad',
            title: 'Graduate Data Analyst — job ad',
            file_type: 'txt',
            kind: 'job_ad',
          }),
        ],
      },
    })
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedRetry }))
    const call3FinalWrap = (
      await within(statusSection).findByText(TEXT.applicationStatusUpdated('Applied'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(call3FinalWrap)).toEqual([TEXT.applicationStatusUpdated('Applied')])
    expect(answered.filter((call) => call.path === '/api/applications/app-1/documents')).toHaveLength(
      linksBeforeCall3Retry,
    )
  })

  it('retries existing-doc Call 2 success + Call 3 429 cleanly and handles remaining Call 2/Call 3 refusals', async () => {
    let linkReply = () => ({ status: 403, body: { detail: 'No manage_documents.' } })
    let statusReply = () => ({
      status: 429,
      headers: { 'Retry-After': '35' },
      body: { detail: 'Request was throttled.' },
    })

    const detail = makeDetail({ status: 'Draft' })
    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: detail },
      'GET /api/documents': {
        body: [makeDocumentItem({ doc_id: 'doc-existing-ad', title: 'Indexed Ad', status: DOCUMENT_STATUS.indexed })],
      },
      'POST /api/applications/app-1/documents': () => linkReply(),
      'POST /api/applications/app-1/status': () => statusReply(),
    })

    renderDetail('/applications/app-1')
    const statusSection = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    const headerPill = () => document.querySelector('.application-detail__header-meta .application-status')

    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.click(within(statusSection).getByRole('radio', { name: TEXT.applicationAdSourceExisting }))
    const docSelect = await within(statusSection).findByRole('combobox', { name: TEXT.applicationDocumentSelectLabel })
    fireEvent.change(docSelect, { target: { value: 'doc-existing-ad' } })

    const clickSubmit = () =>
      fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))

    // Remaining Call 2 refusals on existing doc: 403 (with Nothing was changed.), 409 too_many_documents, 500.
    for (const [reply, expectedParagraphs] of [
      [
        { status: 403, body: { detail: 'No manage_documents.' } },
        [TEXT.applicationDocumentLinkNotPermitted, TEXT.applicationUnchanged],
      ],
      [
        { status: 409, body: { detail: 'Cap.', code: TOO_MANY_DOCUMENTS_CODE } },
        [TEXT.applicationTooManyDocuments, TEXT.applicationStatusLeftUnchanged],
      ],
      [
        { status: 500, body: { detail: 'SQL' } },
        ['Something went wrong. Please try again.', TEXT.applicationStatusLeftUnchanged],
      ],
    ]) {
      linkReply = () => reply
      clickSubmit()
      const errWrap = (await within(statusSection).findByText(expectedParagraphs[0])).closest(
        '.applications-form__summary',
      )
      expect(summaryParagraphs(errWrap)).toEqual([TEXT.applicationMarkAppliedFailedTitle, ...expectedParagraphs])
      await waitFor(() => expect(document.activeElement).toBe(errWrap))
      expect(headerPill()?.textContent).toBe('Draft')
    }

    // Call 2 succeeds (201) -> Call 3 fails 429: exact body, exact summary (no "Nothing was changed."), Documents row!
    linkReply = () => ({
      status: 201,
      body: makeLinkedDocument({ document_id: 'doc-existing-ad', title: 'Indexed Ad', kind: 'job_ad' }),
    })
    clickSubmit()
    expect(await within(statusSection).findByText(TEXT.applicationStepLinked('Indexed Ad'))).toBeTruthy()
    const link429Call = answered.filter((c) => c.path === '/api/applications/app-1/documents' && c.method === 'POST').at(-1)
    expect(link429Call.body).toEqual({ document: 'doc-existing-ad', kind: 'job_ad' })
    const existingCall3Wrap = within(statusSection)
      .getByText(TEXT.applicationStatusRateLimited('in 35 seconds'))
      .closest('.applications-form__summary')
    expect(summaryParagraphs(existingCall3Wrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationStepLinked('Indexed Ad'),
      TEXT.applicationStatusRateLimited('in 35 seconds'),
      TEXT.applicationStatusLeftUnchanged,
    ])
    expect(existingCall3Wrap.textContent).not.toContain('Nothing was changed')
    expect(headerPill()?.textContent).toBe('Draft')
    expect(within(sectionNamed(TEXT.applicationDocumentsHeading)).getByRole('link', { name: 'Indexed Ad' })).toBeTruthy()
    await waitFor(() => expect(document.activeElement).toBe(existingCall3Wrap))

    const linkCallsAfterSuccess = answered.filter((call) => call.path === '/api/applications/app-1/documents').length
    const clickRetry = () =>
      fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedRetry }))

    // Remaining retryable Call 3 refusals: 403, 500 -> exact summary without "Nothing was changed.", Call 3 only!
    for (const [reply, expectedText] of [
      [{ status: 403, body: { detail: 'Forbidden.' } }, 'You do not have permission to do that.'],
      [{ status: 500, body: { detail: 'Crash.' } }, 'Something went wrong. Please try again.'],
    ]) {
      statusReply = () => reply
      clickRetry()
      const call3Wrap = (await within(statusSection).findByText(expectedText)).closest('.applications-form__summary')
      expect(summaryParagraphs(call3Wrap)).toEqual([
        TEXT.applicationMarkAppliedFailedTitle,
        TEXT.applicationStepLinked('Indexed Ad'),
        expectedText,
        TEXT.applicationStatusLeftUnchanged,
      ])
      expect(call3Wrap.textContent).not.toContain('Nothing was changed')
    }

    statusReply = () => ({
      body: {
        ...detail,
        status: 'Applied',
        documents: [makeLinkedDocument({ document_id: 'doc-existing-ad', title: 'Indexed Ad', kind: 'job_ad' })],
      },
    })
    clickRetry()
    const existingFinalWrap = (
      await within(statusSection).findByText(TEXT.applicationStatusUpdated('Applied'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(existingFinalWrap)).toEqual([TEXT.applicationStatusUpdated('Applied')])
    expect(headerPill()?.textContent).toBe('Applied')
    expect(answered.filter((call) => call.path === '/api/applications/app-1/documents')).toHaveLength(
      linkCallsAfterSuccess,
    )
  })

  it('redirects to /login on 401 during Call 1, Call 2 or Call 3 in Mark as applied', async () => {
    // Call 1 401. Each of the three ends signed out, so each serves the policy the page
    // then asks once (CR-07).
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail({ status: 'Draft' }) },
      'POST /api/documents': NOT_SIGNED_IN,
      ...REGISTRATION_CLOSED_POLICY,
    })
    renderDetail('/applications/app-1')
    const status1 = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(status1).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.change(within(status1).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    fireEvent.click(within(status1).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    await waitFor(() => expect(LOCATION.current?.pathname).toBe('/login'))

    // Call 2 401
    cleanup()
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail({ status: 'Draft' }) },
      'GET /api/documents': {
        body: [makeDocumentItem({ doc_id: 'doc-ad', title: 'Ad Doc', status: DOCUMENT_STATUS.indexed })],
      },
      'POST /api/applications/app-1/documents': NOT_SIGNED_IN,
      ...REGISTRATION_CLOSED_POLICY,
    })
    renderDetail('/applications/app-1')
    const status2 = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(status2).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.click(within(status2).getByRole('radio', { name: TEXT.applicationAdSourceExisting }))
    const docSelect2 = await within(status2).findByRole('combobox', { name: TEXT.applicationDocumentSelectLabel })
    fireEvent.change(docSelect2, { target: { value: 'doc-ad' } })
    fireEvent.click(within(status2).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    await waitFor(() => expect(LOCATION.current?.pathname).toBe('/login'))

    // Call 3 401
    cleanup()
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': {
        body: makeDetail({
          status: 'Draft',
          documents: [makeLinkedDocument({ document_id: 'doc-ad', title: 'Ad Doc', kind: 'job_ad', status: DOCUMENT_STATUS.indexed })],
        }),
      },
      'POST /api/applications/app-1/status': NOT_SIGNED_IN,
      ...REGISTRATION_CLOSED_POLICY,
    })
    renderDetail('/applications/app-1')
    const status3 = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(status3).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.click(within(status3).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    await waitFor(() => expect(LOCATION.current?.pathname).toBe('/login'))
  })

  it('shows unreadable linked job ad error and withholds Try again when step 3 answers job_ad_required after linking', async () => {
    // 1. Paste flow: Call 1 201 -> Call 2 201 -> Call 3 409 job_ad_required.
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail({ status: 'Draft', documents: [] }) },
      'POST /api/documents': {
        status: 201,
        body: makeDocumentItem({ doc_id: 'doc-unreadable', title: 'Graduate Data Analyst — job ad', file_type: 'txt' }),
      },
      'POST /api/applications/app-1/documents': {
        status: 201,
        body: makeLinkedDocument({
          document_id: 'doc-unreadable',
          title: 'Graduate Data Analyst — job ad',
          file_type: 'txt',
          kind: 'job_ad',
        }),
      },
      'POST /api/applications/app-1/status': {
        status: 409,
        body: { detail: 'Job ad text blank.', code: JOB_AD_REQUIRED_CODE },
      },
    })

    renderDetail('/applications/app-1')
    const pasteStatus = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(pasteStatus).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.change(within(pasteStatus).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    fireEvent.click(within(pasteStatus).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))

    const pasteWrap = (
      await within(pasteStatus).findByText(TEXT.applicationMarkAppliedJobAdUnreadable)
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(pasteWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationStepUploadedAndLinked('Graduate Data Analyst — job ad'),
      TEXT.applicationMarkAppliedJobAdUnreadable,
    ])
    expect(pasteWrap.textContent).not.toContain('Nothing was changed')
    expect(within(pasteStatus).queryByText(TEXT.applicationMarkAppliedReady('Graduate Data Analyst — job ad'))).toBeNull()
    expect(within(pasteStatus).queryByRole('button', { name: TEXT.applicationMarkAppliedRetry })).toBeNull()
    expect(within(pasteStatus).queryByRole('button', { name: TEXT.applicationMarkAppliedSubmit })).toBeNull()
    await waitFor(() => expect(document.activeElement).toBe(pasteWrap))

    // 2. Existing-doc flow: Call 2 201 -> Call 3 409 job_ad_required.
    cleanup()
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: makeDetail({ status: 'Draft', documents: [] }) },
      'GET /api/documents': {
        body: [makeDocumentItem({ doc_id: 'doc-existing-unreadable', title: 'Existing Indexed Ad' })],
      },
      'POST /api/applications/app-1/documents': {
        status: 201,
        body: makeLinkedDocument({
          document_id: 'doc-existing-unreadable',
          title: 'Existing Indexed Ad',
          kind: 'job_ad',
        }),
      },
      'POST /api/applications/app-1/status': {
        status: 409,
        body: { detail: 'Job ad text blank.', code: JOB_AD_REQUIRED_CODE },
      },
    })

    renderDetail('/applications/app-1')
    const existingStatus = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(existingStatus).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.click(within(existingStatus).getByRole('radio', { name: TEXT.applicationAdSourceExisting }))
    const docSelect = await within(existingStatus).findByRole('combobox', { name: TEXT.applicationDocumentSelectLabel })
    fireEvent.change(docSelect, { target: { value: 'doc-existing-unreadable' } })
    fireEvent.click(within(existingStatus).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))

    const existingWrap = (
      await within(existingStatus).findByText(TEXT.applicationMarkAppliedJobAdUnreadable)
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(existingWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationStepLinked('Existing Indexed Ad'),
      TEXT.applicationMarkAppliedJobAdUnreadable,
    ])
    expect(existingWrap.textContent).not.toContain('Nothing was changed')
    expect(within(existingStatus).queryByRole('button', { name: TEXT.applicationMarkAppliedRetry })).toBeNull()
    expect(within(existingStatus).queryByRole('button', { name: TEXT.applicationMarkAppliedSubmit })).toBeNull()

    // 3. Pre-linked usable job ad already shown on page -> status call answers 409 job_ad_required.
    cleanup()
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': {
        body: makeDetail({
          status: 'Draft',
          documents: [
            makeLinkedDocument({
              document_id: 'doc-prelinked-ad',
              title: 'Ready Job Ad',
              kind: 'job_ad',
              status: DOCUMENT_STATUS.indexed,
            }),
          ],
        }),
      },
      'POST /api/applications/app-1/status': {
        status: 409,
        body: { detail: 'Job ad removed.', code: JOB_AD_REQUIRED_CODE },
      },
    })

    renderDetail('/applications/app-1')
    const preLinkedStatus = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(preLinkedStatus).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    expect(await within(preLinkedStatus).findByText(TEXT.applicationMarkAppliedReady('Ready Job Ad'))).toBeTruthy()
    fireEvent.click(within(preLinkedStatus).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))

    const preLinkedWrap = (
      await within(preLinkedStatus).findByText(TEXT.applicationMarkAppliedJobAdUnreadable)
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(preLinkedWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationMarkAppliedJobAdUnreadable,
    ])
    expect(preLinkedWrap.textContent).not.toContain('Nothing was changed')
    expect(within(preLinkedStatus).queryByText(TEXT.applicationMarkAppliedReady('Ready Job Ad'))).toBeNull()
    expect(within(preLinkedStatus).queryByRole('button', { name: TEXT.applicationMarkAppliedRetry })).toBeNull()
    expect(within(preLinkedStatus).queryByRole('button', { name: TEXT.applicationMarkAppliedSubmit })).toBeNull()
    await waitFor(() => expect(document.activeElement).toBe(preLinkedWrap))
  })

  it('guards double-submit on Mark as applied and disables standalone status update while in flight', async () => {
    const uploadHold = heldResponse()
    const detail = makeDetail({ status: 'Draft', documents: [] })
    const answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: detail },
      'POST /api/documents': () => uploadHold.route(),
      'POST /api/applications/app-1/documents': {
        status: 201,
        body: makeLinkedDocument({ document_id: 'doc-guarded', title: 'Graduate Data Analyst — job ad', kind: 'job_ad' }),
      },
      'POST /api/applications/app-1/status': {
        body: {
          ...detail,
          status: 'Applied',
          documents: [makeLinkedDocument({ document_id: 'doc-guarded', title: 'Graduate Data Analyst — job ad', kind: 'job_ad' })],
        },
      },
    })

    renderDetail('/applications/app-1')
    const statusSection = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.change(within(statusSection).getByRole('combobox', { name: TEXT.applicationStatusLabel }), {
      target: { value: 'Contacted' },
    })

    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.change(within(statusSection).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })

    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    fireEvent.click(within(statusSection).getByRole('button', { name: TEXT.applicationMarkAppliedBusy }))
    const updateButton = within(statusSection).getByRole('button', { name: TEXT.applicationStatusSubmit })
    expect(updateButton.disabled).toBe(true)
    fireEvent.click(updateButton)

    expect(answered.filter((call) => call.path === '/api/documents' && call.method === 'POST')).toHaveLength(1)
    expect(answered.filter((call) => call.path === '/api/applications/app-1/status')).toHaveLength(0)

    uploadHold.release({
      status: 201,
      body: makeDocumentItem({ doc_id: 'doc-guarded', title: 'Graduate Data Analyst — job ad', file_type: 'txt' }),
    })
    const guardedWrap = (await within(statusSection).findByText(TEXT.applicationStatusUpdated('Applied'))).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(guardedWrap)).toEqual([TEXT.applicationStatusUpdated('Applied')])
  })

  it('discards kept job ad and clears stale summary when editing pasted text or file in Mark as applied', async () => {
    function pickStatusFile(section, picked) {
      fireEvent.change(within(section).getByLabelText(TEXT.applicationDocumentFileLabel), {
        target: { files: [picked] },
      })
    }

    // 1. 422 Indexing failed (paste) -> edit pasted text clears summary & Retry, uploads new text, links new id.
    let uploadStage = 0
    const detail = makeDetail({ status: 'Draft', documents: [] })
    const paste422Answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: detail },
      'POST /api/documents': () => {
        uploadStage += 1
        return uploadStage === 1
          ? {
              status: 422,
              body: {
                doc_id: 'doc-422-paste',
                title: 'Graduate Data Analyst — job ad',
                status: DOCUMENT_STATUS.indexingFailed,
              },
            }
          : {
              status: 201,
              body: makeDocumentItem({ doc_id: 'doc-new-paste', title: 'Graduate Data Analyst — job ad', file_type: 'txt' }),
            }
      },
      'POST /api/applications/app-1/documents': {
        status: 201,
        body: makeLinkedDocument({ document_id: 'doc-new-paste', title: 'Graduate Data Analyst — job ad', kind: 'job_ad' }),
      },
      'POST /api/applications/app-1/status': { body: { ...detail, status: 'Applied' } },
    })

    renderDetail('/applications/app-1')
    const paste422Sec = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(paste422Sec).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.change(within(paste422Sec).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: SYNTHETIC_AD_TEXT },
    })
    fireEvent.click(within(paste422Sec).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    const paste422ErrWrap = (
      await within(paste422Sec).findByText(TEXT.applicationUpload422IndexingFailed('Graduate Data Analyst — job ad'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(paste422ErrWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationUpload422IndexingFailed('Graduate Data Analyst — job ad'),
      TEXT.applicationStatusLeftUnchanged,
      TEXT.applicationViewDocument,
    ])
    expect(within(paste422Sec).getByRole('button', { name: TEXT.applicationMarkAppliedRetry })).toBeTruthy()

    fireEvent.change(within(paste422Sec).getByLabelText(TEXT.applicationJobAdTextLabel), {
      target: { value: `${SYNTHETIC_AD_TEXT} Amended.` },
    })
    expect(
      within(paste422Sec).queryByText(TEXT.applicationUpload422IndexingFailed('Graduate Data Analyst — job ad')),
    ).toBeNull()
    expect(within(paste422Sec).queryByRole('button', { name: TEXT.applicationMarkAppliedRetry })).toBeNull()

    fireEvent.click(within(paste422Sec).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    const paste422DoneWrap = (
      await within(paste422Sec).findByText(TEXT.applicationStatusUpdated('Applied'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(paste422DoneWrap)).toEqual([TEXT.applicationStatusUpdated('Applied')])
    expect(
      await paste422Answered.filter((c) => c.path === '/api/documents' && c.method === 'POST').at(-1).body.get('file').text(),
    ).toBe(`${SYNTHETIC_AD_TEXT} Amended.`)
    expect(paste422Answered.find((c) => c.path === '/api/applications/app-1/documents').body).toEqual({
      document: 'doc-new-paste',
      kind: 'job_ad',
    })

    // 2. 422 Indexing failed (file) -> pick new file clears summary, uploads replacement file, links new id.
    cleanup()
    uploadStage = 0
    const file422Answered = serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/applications/app-1': { body: detail },
      'POST /api/documents': () => {
        uploadStage += 1
        return uploadStage === 1
          ? { status: 422, body: { doc_id: 'doc-422-file', title: 'ad-1', status: DOCUMENT_STATUS.indexingFailed } }
          : { status: 201, body: makeDocumentItem({ doc_id: 'doc-new-file', title: 'ad-2', file_type: 'pdf' }) }
      },
      'POST /api/applications/app-1/documents': {
        status: 201,
        body: makeLinkedDocument({ document_id: 'doc-new-file', title: 'ad-2', kind: 'job_ad' }),
      },
      'POST /api/applications/app-1/status': { body: { ...detail, status: 'Applied' } },
    })

    renderDetail('/applications/app-1')
    const file422Sec = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
    fireEvent.click(within(file422Sec).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
    fireEvent.click(within(file422Sec).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
    pickStatusFile(file422Sec, new File(['%PDF-1.4 ad1'], 'ad-1.pdf', { type: 'application/pdf' }))
    fireEvent.click(within(file422Sec).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    const file422ErrWrap = (await within(file422Sec).findByText(TEXT.applicationUpload422IndexingFailed('ad-1'))).closest(
      '.applications-form__summary',
    )
    expect(summaryParagraphs(file422ErrWrap)).toEqual([
      TEXT.applicationMarkAppliedFailedTitle,
      TEXT.applicationUpload422IndexingFailed('ad-1'),
      TEXT.applicationStatusLeftUnchanged,
      TEXT.applicationViewDocument,
    ])

    pickStatusFile(file422Sec, new File(['%PDF-1.4 ad2'], 'ad-2.pdf', { type: 'application/pdf' }))
    expect(within(file422Sec).queryByText(TEXT.applicationUpload422IndexingFailed('ad-1'))).toBeNull()
    fireEvent.click(within(file422Sec).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
    const file422DoneWrap = (
      await within(file422Sec).findByText(TEXT.applicationStatusUpdated('Applied'))
    ).closest('.applications-form__summary')
    expect(summaryParagraphs(file422DoneWrap)).toEqual([TEXT.applicationStatusUpdated('Applied')])
    expect(file422Answered.filter((c) => c.path === '/api/documents' && c.method === 'POST').at(-1).body.get('file').name).toBe(
      'ad-2.pdf',
    )
    expect(file422Answered.find((c) => c.path === '/api/applications/app-1/documents').body).toEqual({
      document: 'doc-new-file',
      kind: 'job_ad',
    })

    // 3. Upload 201 + Call 2 429 (paste and separately file) -> edit clears summary, uploads new content & links new id.
    for (const mode of ['paste', 'file']) {
      cleanup()
      let stage = 0
      const partialAnswered = serveApi({
        'GET /api/auth/me': { body: EMPLOYEE },
        'GET /api/applications/app-1': { body: detail },
        'POST /api/documents': () => {
          stage += 1
          return {
            status: 201,
            body: makeDocumentItem({
              doc_id: stage === 1 ? `doc-old-${mode}` : `doc-fresh-${mode}`,
              title: stage === 1 ? `Old ${mode}` : `Fresh ${mode}`,
            }),
          }
        },
        'POST /api/applications/app-1/documents': () =>
          stage === 1
            ? { status: 429, headers: { 'Retry-After': '10' }, body: { detail: 'Throttled.' } }
            : {
                status: 201,
                body: makeLinkedDocument({
                  document_id: `doc-fresh-${mode}`,
                  title: `Fresh ${mode}`,
                  kind: 'job_ad',
                }),
              },
        'POST /api/applications/app-1/status': { body: { ...detail, status: 'Applied' } },
      })

      renderDetail('/applications/app-1')
      const sec = await waitFor(() => sectionNamed(TEXT.applicationStatusHeading))
      fireEvent.click(within(sec).getByRole('button', { name: TEXT.applicationMarkAppliedOpen }))
      if (mode === 'paste') {
        fireEvent.change(within(sec).getByLabelText(TEXT.applicationJobAdTextLabel), {
          target: { value: SYNTHETIC_AD_TEXT },
        })
      } else {
        fireEvent.click(within(sec).getByRole('radio', { name: TEXT.applicationAdSourceUpload }))
        pickStatusFile(sec, new File(['%PDF-1.4 one'], 'one.pdf', { type: 'application/pdf' }))
      }
      fireEvent.click(within(sec).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
      const oldModeWrap = (await within(sec).findByText(TEXT.applicationStepUploaded(`Old ${mode}`))).closest(
        '.applications-form__summary',
      )
      expect(summaryParagraphs(oldModeWrap)).toEqual([
        TEXT.applicationMarkAppliedFailedTitle,
        TEXT.applicationStepUploaded(`Old ${mode}`),
        TEXT.applicationDocumentLinkRateLimited('in 10 seconds'),
        TEXT.applicationNotLinked,
        TEXT.applicationStatusLeftUnchanged,
        TEXT.applicationViewDocument,
      ])

      if (mode === 'paste') {
        fireEvent.change(within(sec).getByLabelText(TEXT.applicationJobAdTextLabel), {
          target: { value: `${SYNTHETIC_AD_TEXT} Edited again.` },
        })
      } else {
        pickStatusFile(sec, new File(['%PDF-1.4 two'], 'two.pdf', { type: 'application/pdf' }))
      }
      expect(within(sec).queryByText(TEXT.applicationStepUploaded(`Old ${mode}`))).toBeNull()

      fireEvent.click(within(sec).getByRole('button', { name: TEXT.applicationMarkAppliedSubmit }))
      const freshDoneWrap = (await within(sec).findByText(TEXT.applicationStatusUpdated('Applied'))).closest(
        '.applications-form__summary',
      )
      expect(summaryParagraphs(freshDoneWrap)).toEqual([TEXT.applicationStatusUpdated('Applied')])
      const uploads = partialAnswered.filter((c) => c.path === '/api/documents' && c.method === 'POST')
      expect(uploads).toHaveLength(2)
      if (mode === 'paste') {
        expect(await uploads[1].body.get('file').text()).toBe(`${SYNTHETIC_AD_TEXT} Edited again.`)
      } else {
        expect(uploads[1].body.get('file').name).toBe('two.pdf')
      }
      expect(
        partialAnswered.filter((c) => c.path === '/api/applications/app-1/documents' && c.method === 'POST').at(-1).body,
      ).toEqual({ document: `doc-fresh-${mode}`, kind: 'job_ad' })
    }
  })
})
