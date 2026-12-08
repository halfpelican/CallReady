/**
 * CR-08 / S7-1a: product branding, primary navigation and page wording for CallReady.
 *
 * Verifies the approved S7-1a wording table, that `Component sheet` is removed from
 * the primary navigation while `/components` remains directly reachable, and that
 * unchanged platform labels (such as `Knowledge gaps`, deferred to P-11, and
 * `Knowledge map`) stay as approved.
 */
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import App from '../src/App.jsx'
import { APP_TITLE, ROLES, TEXT } from '../src/constants.js'
import {
  heldResponse,
  NO_ANSWER_MESSAGE,
  REGISTRATION_CLOSED_POLICY,
  REGISTRATION_OPEN_POLICY,
  serveApi,
  summaryRoute,
  summaryState,
} from './fakeApi.js'

const INDEX_HTML = join(import.meta.dirname, '..', 'index.html')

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

const DOCUMENT = {
  doc_id: 'doc-1',
  title: 'Example Data Analyst Ad',
  file_type: 'pdf',
  status: 'Indexed',
  uploaded_at: '2026-09-21T10:00:00+10:00',
  department: 'Engineering',
  visible_to_roles: [ROLES.employee, ROLES.administrator],
  file_size_bytes: 14203,
  uploaded_by: 'erin@example.com',
}

const MEETING = {
  meeting_id: 'meeting-1',
  title: 'Example Logistics recruiter screen',
  meeting_date: '2026-07-28',
  status: 'Indexed',
  created_at: '2026-09-21T10:00:00+10:00',
  visible_to_roles: [ROLES.employee, ROLES.administrator],
  attendees: [],
}

function renderApp(path) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

function primaryNav() {
  return screen.getByRole('navigation', { name: 'Primary' })
}

describe('S7-1a: CallReady branding, navigation and wording', () => {
  it('sets APP_TITLE and index.html <title> to CallReady', () => {
    expect(APP_TITLE).toBe('CallReady')
    const html = readFileSync(INDEX_HTML, 'utf8')
    const parsed = new DOMParser().parseFromString(html, 'text/html')
    expect(parsed.title).toBe('CallReady')
  })

  it('shows CallReady wording on the signed-out home page and omits Component sheet from primary navigation', async () => {
    // Registration open (CR-07), so the navigation offers Register once the policy has answered.
    serveApi({ 'GET /api/auth/me': NOT_SIGNED_IN, ...REGISTRATION_OPEN_POLICY })
    renderApp('/')

    expect(await screen.findByRole('heading', { level: 1, name: 'Welcome' })).toBeTruthy()
    await waitFor(() => expect(document.title).toBe('Welcome - CallReady'))

    const banner = screen.getByRole('banner')
    expect(within(banner).getByText('CallReady')).toBeTruthy()

    const nav = primaryNav()
    expect((await within(nav).findByRole('link', { name: 'Register' })).getAttribute('href')).toBe('/register')
    expect(within(nav).queryByRole('link', { name: 'Component sheet' })).toBeNull()
    expect(within(nav).getByRole('link', { name: 'Home' }).getAttribute('href')).toBe('/')
    expect(within(nav).getByRole('link', { name: 'Sign in' }).getAttribute('href')).toBe('/login')

    const main = screen.getByRole('main')
    expect(within(main).getByText('CallReady')).toBeTruthy()
    expect(
      within(main).getByText(
        'Keep job applications, documents and call notes in one place. Search them and ask questions. Every answer cites the material it came from.',
      ),
    ).toBeTruthy()
    expect(within(main).getByText('Search and ask')).toBeTruthy()
    expect(
      within(main).getByText('Find details across job ads, resumes, cover letters and call notes.'),
    ).toBeTruthy()
    expect(within(main).getByText('Hello')).toBeTruthy()
    expect(within(main).getByText('Search job ads and call notes.')).toBeTruthy()
  })

  it.each([EMPLOYEE, ADMINISTRATOR])(
    'shows CallReady primary navigation for $role without Component sheet and leaves Knowledge gaps unchanged',
    async (user) => {
      serveApi({
        'GET /api/auth/me': { body: user },
        'GET /api/dashboard': {
          body: {
            filters: { date_from: null, date_to: null, department: null },
            departments: [],
            indexed_totals: { documents: 0, meetings: 0, total: 0 },
            recent_documents: [],
            recent_meetings: [],
            recent_questions: [],
          },
        },
      })
      renderApp(user.role === ROLES.administrator ? '/admin' : '/dashboard')

      await screen.findByRole('heading', { level: 1, name: 'Dashboard' })
      const nav = primaryNav()
      await within(nav).findByText(`Signed in as ${user.name}`)

      expect(within(screen.getByRole('banner')).getByText('CallReady')).toBeTruthy()
      const navNames = within(nav)
        .getAllByRole('link')
        .map((link) => link.textContent)
      expect(navNames[0]).toBe('Dashboard')
      expect(navNames[1]).toBe('Applications')
      expect(navNames[2]).toBe('Documents')
      expect(within(nav).getByRole('link', { name: 'Applications' }).getAttribute('href')).toBe('/applications')
      expect(within(nav).getByRole('link', { name: 'Calls and interviews' }).getAttribute('href')).toBe('/meetings')
      expect(within(nav).queryByRole('link', { name: 'Meetings' })).toBeNull()
      expect(within(nav).getByRole('link', { name: 'Documents' }).getAttribute('href')).toBe('/documents')
      expect(within(nav).getByRole('link', { name: 'Upload' }).getAttribute('href')).toBe('/upload')
      expect(within(nav).getByRole('link', { name: 'Ask' }).getAttribute('href')).toBe('/ask')
      expect(within(nav).getByRole('link', { name: 'Knowledge map' }).getAttribute('href')).toBe('/knowledge-map')
      expect(within(nav).getByRole('link', { name: 'Devices' }).getAttribute('href')).toBe('/devices')
      expect(within(nav).queryByRole('link', { name: 'Component sheet' })).toBeNull()

      if (user.role === ROLES.administrator) {
        expect(within(nav).getByRole('link', { name: 'Role management' }).getAttribute('href')).toBe('/admin/roles')
        expect(within(nav).getByRole('link', { name: 'Knowledge gaps' }).getAttribute('href')).toBe(
          '/admin/knowledge-gaps',
        )
        expect(within(nav).getByRole('link', { name: 'Tags' }).getAttribute('href')).toBe('/admin/tags')
      }
    },
  )

  it('keeps /components directly reachable by address without a navigation link', async () => {
    serveApi({ 'GET /api/auth/me': NOT_SIGNED_IN, ...REGISTRATION_CLOSED_POLICY })
    renderApp('/components')

    expect(await screen.findByRole('heading', { level: 1, name: 'Component sheet' })).toBeTruthy()
    await waitFor(() => expect(document.title).toBe('Component sheet - CallReady'))
    expect(within(primaryNav()).queryByRole('link', { name: 'Component sheet' })).toBeNull()
  })

  it('labels /meetings and /meetings/:id as Calls and interviews / Call or interview', async () => {
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/meetings': { body: [MEETING] },
      'GET /api/users/directory': { body: [] },
    })
    renderApp('/meetings')

    expect(await screen.findByRole('heading', { level: 1, name: 'Calls and interviews' })).toBeTruthy()
    await waitFor(() => expect(document.title).toBe('Calls and interviews - CallReady'))
    expect(screen.getByRole('heading', { level: 2, name: 'Calls and interviews' })).toBeTruthy()
    expect(screen.getByRole('table', { name: 'Calls and interviews' })).toBeTruthy()
    expect(document.body.textContent).not.toContain('Meeting transcripts')
  })

  it('shows Call or interview fallback heading and Back to calls and interviews link on /meetings/:id 404 and detail', async () => {
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/meetings/missing-id': { status: 404, body: { detail: 'No Meeting matches the given query.' } },
    })
    renderApp('/meetings/missing-id')

    expect(await screen.findByRole('heading', { level: 1, name: 'Call or interview' })).toBeTruthy()
    await waitFor(() => expect(document.title).toBe('Call or interview - CallReady'))
    expect(screen.getByRole('link', { name: 'Back to calls and interviews' }).getAttribute('href')).toBe('/meetings')
  })

  it('shows Back to calls and interviews link on a loaded /meetings/:id page', async () => {
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      [`GET /api/meetings/${MEETING.meeting_id}`]: {
        body: { ...MEETING, transcript_text: 'Alex: thanks for taking the call.', can_delete: false },
      },
      [`GET /api/meetings/${MEETING.meeting_id}/summary`]: summaryRoute(summaryState()),
    })
    renderApp(`/meetings/${MEETING.meeting_id}`)

    expect(await screen.findByRole('heading', { level: 1, name: MEETING.title })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Back to calls and interviews' }).getAttribute('href')).toBe('/meetings')
  })

  it('updates Ask page heading to "Ask about these documents and calls" while keeping tab title "Ask - CallReady"', async () => {
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/conversations': { body: [] },
    })
    renderApp('/ask')

    expect(await screen.findByRole('heading', { level: 1, name: 'Ask about these documents and calls' })).toBeTruthy()
    await waitFor(() => expect(document.title).toBe('Ask - CallReady'))
  })

  it('updates Search landmark label, Calls and interviews group heading, and empty/no-match wording', async () => {
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/search': {
        body: {
          query: 'leave',
          documents: { count: 0, results: [] },
          meetings: { count: 0, results: [] },
          total_count: 0,
        },
      },
    })
    renderApp('/search?q=leave')

    await screen.findByRole('heading', { level: 2, name: TEXT.searchResultsFor('leave') })
    const banner = screen.getByRole('banner')
    expect(within(banner).getByRole('search', { name: 'Search documents and calls' })).toBeTruthy()
    expect(screen.getByRole('region', { name: /^Calls and interviews\b/ })).toBeTruthy()
    expect(screen.getByText('Nothing matched “leave”.')).toBeTruthy()
    expect(screen.getByText('No calls or interviews matched.')).toBeTruthy()
  })

  it('updates Dashboard meetings panel wording to Calls and interviews and leaves other panels unchanged', async () => {
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/dashboard': {
        body: {
          filters: { date_from: null, date_to: null, department: null },
          departments: [],
          indexed_totals: { documents: 0, meetings: 0, total: 0 },
          recent_documents: [],
          recent_meetings: [],
          recent_questions: [],
        },
      },
    })
    renderApp('/dashboard')

    await screen.findByRole('heading', { level: 1, name: 'Dashboard' })
    const callsPanel = await screen.findByRole('region', { name: 'Recent calls and interviews' })
    // Waited for: the panel is there before the dashboard's reply has filled it.
    expect(await within(callsPanel).findByText('No calls or interviews to show.')).toBeTruthy()
    expect(screen.getByRole('region', { name: 'Recent documents' })).toBeTruthy()
    expect(screen.getByRole('region', { name: 'Indexed items' })).toBeTruthy()
    expect(screen.getByRole('region', { name: 'Your recent questions' })).toBeTruthy()
  })

  it('removes "knowledge base" wording from Upload and Documents', async () => {
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/documents/browse': {
        body: {
          filters: { q: null, status: null, department: null, project: null, process: null, topic: null, sort: '-uploaded_at' },
          facets: { department: [], project: [], process: [], topic: [] },
          documents: [DOCUMENT],
        },
      },
    })

    renderApp('/upload')
    expect(await screen.findByRole('heading', { level: 1, name: 'Upload documents' })).toBeTruthy()
    expect(screen.getByText(/Add documents such as job ads, resumes and cover letters/)).toBeTruthy()
    expect(document.body.textContent).not.toMatch(/knowledge base/i)
  })

  it('uses repository caption without "knowledge base" on Documents', async () => {
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/documents/browse': {
        body: {
          filters: { q: null, status: null, department: null, project: null, process: null, topic: null, sort: '-uploaded_at' },
          facets: { department: [], project: [], process: [], topic: [] },
          documents: [DOCUMENT],
        },
      },
    })

    renderApp('/documents')
    expect(await screen.findByRole('heading', { level: 1, name: 'Documents' })).toBeTruthy()
    await screen.findByRole('link', { name: DOCUMENT.title })
    expect(
      screen.getByRole('table', {
        name: 'Documents in the repository. Every column heading but Department is a button that sorts by that column.',
      }),
    ).toBeTruthy()
    expect(document.body.textContent).not.toMatch(/knowledge base/i)
  })

  it('uses CallReady form, recording and visibility wording on the /meetings calls page', async () => {
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/meetings': { body: [MEETING] },
      'GET /api/users/directory': { body: [] },
      'GET /api/transcriptions/status': {
        body: { enabled: true, available: true, segment_seconds: 30, maximum_segment_seconds: 60 },
      },
    })
    renderApp('/meetings')

    expect(await screen.findByRole('heading', { level: 2, name: 'Add a call or interview' })).toBeTruthy()
    expect(screen.getByLabelText('Call or interview title')).toBeTruthy()
    expect(screen.getByLabelText('Call or interview date')).toBeTruthy()
    expect(screen.getByText('How are you adding the notes or transcript?')).toBeTruthy()
    expect(screen.getByLabelText('Paste notes or a transcript')).toBeTruthy()
    expect(screen.getByLabelText('Upload a file of notes or a transcript')).toBeTruthy()
    expect(screen.getByLabelText('Transcribe a recording')).toBeTruthy()
    expect(screen.getByLabelText('Notes or transcript')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Add call or interview' })).toBeTruthy()
    expect(await screen.findByRole('columnheader', { name: 'Call or interview' })).toBeTruthy()
    expect(screen.getByText('Content you add is visible to everyone with an account here.')).toBeTruthy()

    fireEvent.click(screen.getByLabelText('Upload a file of notes or a transcript'))
    expect(await screen.findByLabelText('Notes or transcript file')).toBeTruthy()

    fireEvent.click(screen.getByLabelText('Transcribe a recording'))
    expect(await screen.findByLabelText('Recording')).toBeTruthy()
    expect(screen.queryByLabelText('Call or interview recording')).toBeNull()
  })

  it('uses CallReady detail headings, empty summary/action wording and delete dialogue on /meetings/:id', async () => {
    serveApi({
      'GET /api/auth/me': { body: ADMINISTRATOR },
      [`GET /api/meetings/${MEETING.meeting_id}`]: {
        body: { ...MEETING, transcript_text: 'Alex: thanks for taking the call.', can_delete: true },
      },
      [`GET /api/meetings/${MEETING.meeting_id}/summary`]: summaryRoute(summaryState()),
    })
    renderApp(`/meetings/${MEETING.meeting_id}`)

    expect(await screen.findByRole('heading', { level: 2, name: 'Notes or transcript' })).toBeTruthy()
    expect(await screen.findByText('No summary has been generated yet.')).toBeTruthy()
    expect(screen.getByText('There are no action items yet.')).toBeTruthy()

    const deleteButton = screen.getByRole('button', { name: 'Delete call or interview' })
    fireEvent.click(deleteButton)

    const dialog = await screen.findByRole('dialog', { name: `Delete “${MEETING.title}”?` })
    expect(
      within(dialog).getByText(
        'The call or interview, its notes or transcript and its indexed passages are removed, so it will no longer be found by search or used to answer questions. Earlier answers that cited it will no longer show it as a source. This cannot be undone.',
      ),
    ).toBeTruthy()
    expect(within(dialog).getByRole('button', { name: 'Delete call or interview' })).toBeTruthy()
  })

  it('uses CallReady loading, totals and filter-hint wording on /dashboard', async () => {
    const dashboard = heldResponse()
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/dashboard': dashboard.route,
    })
    renderApp('/dashboard')

    expect(await screen.findByText('Loading recent calls and interviews…')).toBeTruthy()
    expect(
      screen.getByText(
        'Documents by the date they were uploaded, calls and interviews by their date, and your questions by the date you asked them. Both dates are included.',
      ),
    ).toBeTruthy()
    expect(
      screen.getByText(
        'Applies to documents only. Calls, interviews and questions have no department, so it does not narrow them.',
      ),
    ).toBeTruthy()

    dashboard.release({
      body: {
        filters: { date_from: null, date_to: null, department: null },
        departments: [],
        indexed_totals: { documents: 2, meetings: 1, total: 3 },
        recent_documents: [],
        recent_meetings: [],
        recent_questions: [],
      },
    })

    const totalsPanel = await screen.findByRole('region', { name: 'Indexed items' })
    const callsLink = await within(totalsPanel).findByRole('link', { name: 'Calls and interviews' })
    expect(callsLink.getAttribute('href')).toBe('/meetings')
    expect(
      within(totalsPanel).getByText('Documents, calls and interviews whose status is Indexed, within the active filters.'),
    ).toBeTruthy()
  })

  it('uses updated no-answer title, ready text and Call or interview type label on /ask while keeping server fallback intact', async () => {
    const conversation = {
      conversation_id: 'conv-1',
      title: 'Did they mention salary?',
      last_updated_at: '2026-09-28T09:00:00Z',
    }
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/conversations': { body: [] },
      'POST /api/conversations': { status: 201, body: conversation },
      'POST /api/ask': {
        body: {
          answered: false,
          message: NO_ANSWER_MESSAGE,
          statements: [],
          sources: [],
          result_count: 0,
          partial_matches: [
            {
              source_type: 'meeting',
              source_id: MEETING.meeting_id,
              title: MEETING.title,
              date: MEETING.meeting_date,
            },
          ],
          conversation,
        },
      },
    })
    renderApp('/ask')

    await screen.findByText(TEXT.noConversations)
    fireEvent.change(screen.getByLabelText(TEXT.askFieldLabel), { target: { value: 'Did they mention salary?' } })
    fireEvent.click(screen.getByRole('button', { name: TEXT.askSubmit }))

    expect(await screen.findByText('This cannot be answered from the available material')).toBeTruthy()
    expect(screen.getByText('No answer could be found in the available material.')).toBeTruthy()
    expect(screen.getByText(NO_ANSWER_MESSAGE)).toBeTruthy()
    expect(document.body.textContent).not.toMatch(/knowledge base/i)
    const matchLink = screen.getByRole('link', { name: MEETING.title })
    expect(matchLink.closest('li').textContent).toContain('Type: Call or interview')
  })

  it('uses Call or interview wording on /knowledge-map and its evidence view while keeping Knowledge map heading', async () => {
    const mapDocumentId = '0b7c2a54-0000-4000-8000-000000000001'
    const mapMeetingId = '0b7c2a54-0000-4000-8000-000000000002'
    const meetingNode = {
      id: `meeting:${mapMeetingId}`,
      type: 'meeting',
      item_id: mapMeetingId,
      label: MEETING.title,
      dimension: null,
      connection_count: 0,
    }
    const baseMap = {
      focus: null,
      nodes: [
        {
          id: `document:${mapDocumentId}`,
          type: 'document',
          item_id: mapDocumentId,
          label: DOCUMENT.title,
          dimension: null,
          connection_count: 0,
        },
        meetingNode,
      ],
      edges: [],
      truncated: false,
      truncated_by: null,
      maximum_node_count: 50,
      maximum_traversal_depth: 2,
    }
    serveApi({
      'GET /api/auth/me': { body: EMPLOYEE },
      'GET /api/knowledge-map': (url) => ({
        body: url.search.includes(mapMeetingId) ? { ...baseMap, focus: { type: 'meeting', id: mapMeetingId }, nodes: [meetingNode] } : baseMap,
      }),
      'GET /api/knowledge-map/evidence': {
        body: {
          focus: null,
          nodes: [],
          edges: [],
          truncated: false,
          truncated_by: null,
          maximum_node_count: 50,
          maximum_traversal_depth: 2,
        },
      },
    })
    renderApp('/knowledge-map')

    expect(await screen.findByRole('heading', { level: 1, name: 'Knowledge map' })).toBeTruthy()
    const legend = await screen.findByRole('region', { name: 'Legend' })
    expect(within(legend).getByText('Call or interview')).toBeTruthy()
    expect(screen.getByText('Documents, calls and interviews')).toBeTruthy()
    expect(screen.getByText('1 document · 1 call or interview · 0 tags · 0 contributors shown')).toBeTruthy()

    const link = screen.getByRole('link', { name: new RegExp(`^Call or interview: ${MEETING.title}`) })
    fireEvent.click(link)
    expect(await screen.findByRole('link', { name: 'Open the call or interview' })).toBeTruthy()

    fireEvent.click(screen.getByRole('link', { name: 'Show claims and passages' }))
    expect(
      await screen.findByRole('link', { name: 'Show documents, calls and interviews, tags and contributors' }),
    ).toBeTruthy()
  })

  it('updates Tags and Knowledge gaps intro copy while keeping Knowledge gaps heading unchanged for P-11', async () => {
    serveApi({
      'GET /api/auth/me': { body: ADMINISTRATOR },
      'GET /api/tags': { body: [{ tag_id: 'tag-1', dimension: 'Process', tag_name: 'hiring', active: true, item_count: 1 }] },
      'GET /api/departments': { body: [] },
      'GET /api/knowledge-gaps': { body: [] },
    })
    renderApp('/admin/tags')

    expect(await screen.findByRole('columnheader', { name: 'Documents, calls and interviews carrying it' })).toBeTruthy()

    fireEvent.click(within(primaryNav()).getByRole('link', { name: 'Knowledge gaps' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Knowledge gaps' })).toBeTruthy()
    expect(screen.getByText(/Questions the available material could not answer/)).toBeTruthy()
    expect(document.body.textContent).not.toMatch(/knowledge base/i)
  })
})
