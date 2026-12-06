import { useEffect, useRef, useState } from 'react'
import { ApiError, messageForStatus } from '../api/client.js'
import { listDevices, revokeDevice } from '../api/devices.js'
import useAuth from '../auth/useAuth.js'
import Button from '../components/Button.jsx'
import Dialog from '../components/Dialog.jsx'
import NotPermitted from '../components/NotPermitted.jsx'
import Notice from '../components/Notice.jsx'
import { TEXT } from '../constants.js'
import useApiResource from '../hooks/useApiResource.js'
import useDocumentTitle from '../hooks/useDocumentTitle.js'
import { formatDateTime } from '../utils/dates.js'
import { whenToRetry } from '../utils/retryAfter.js'
import './Devices.css'

/**
 * Three-way device status (CR-06 / S7-1f):
 * - `valid === true`  -> 'active'  (Active, Revoke)
 * - `valid === false` -> 'ended'   (Ended, Remove)
 * - anything else     -> 'unknown' (Unknown, Revoke — never hides a possibly live token as Ended)
 */
function deviceStatus(device) {
  if (device?.valid === true) return 'active'
  if (device?.valid === false) return 'ended'
  return 'unknown'
}

function isEndedDevice(device) {
  return deviceStatus(device) === 'ended'
}

const STATUS_LABEL = {
  active: TEXT.deviceStatusActive,
  ended: TEXT.deviceStatusEnded,
  unknown: TEXT.deviceStatusUnknown,
}

/**
 * Render a templated `TEXT.*` string with the untrusted device name isolated
 * inside `<bdi>` without duplicating the surrounding copy.
 */
function renderWithBdiName(formatText, name) {
  let token = '\u0000DEVICE_NAME\u0000'
  while (formatText('').includes(token)) token += '_'
  const parts = formatText(token).split(token)
  if (parts.length !== 2) {
    if (import.meta.env.DEV) {
      throw new Error(`renderWithBdiName expected the template to include the name once, found ${parts.length - 1}`)
    }
    return formatText(name)
  }
  const [before, after] = parts
  return (
    <>
      {before}
      <bdi>{name}</bdi>
      {after}
    </>
  )
}

function formatTimestamp(iso) {
  return formatDateTime(iso) || '—'
}

/** Failure message for DELETE /api/devices/{id}, never surfacing raw server detail. */
function mapRevokeFailure(error, ended) {
  const title = ended ? TEXT.deviceRemoveFailed : TEXT.deviceRevokeFailed
  if (!(error instanceof ApiError)) {
    return { variant: 'error', title, content: messageForStatus() }
  }
  // DELETE /api/devices/{id} checks no permission code; a missing session is a
  // 401 (IsAuthenticated), and every signed-in user manages their own tokens
  // (C-02), so the only 403 the contract defines here is a failed CSRF check.
  // Decide by status alone, never by reading detail.
  if (error.status === 403) {
    return { variant: 'error', title, content: TEXT.devicePageOutOfDate }
  }
  if (error.status === 404) {
    return { variant: 'error', title, content: TEXT.deviceNotFound }
  }
  if (error.status === 429) {
    return { variant: 'error', title, content: TEXT.deviceRevokeRateLimited(whenToRetry(error.retryAfter)) }
  }
  return { variant: 'error', title, content: error.message }
}

/**
 * Signed-in devices page (CR-06 / S7-1f, C-02): lists the caller's own device
 * tokens in exact server order and lets them revoke or remove one after
 * confirmation. Uses session + CSRF only; checks no role name.
 */
export default function Devices() {
  useDocumentTitle(TEXT.devicesHeading)
  const { user, refresh } = useAuth()
  const { data, loading, error, reload, setData } = useApiResource(listDevices)

  const [pendingDevice, setPendingDevice] = useState(null)
  const [working, setWorking] = useState(false)
  const [feedback, setFeedback] = useState(null)
  const [focusFeedbackCount, setFocusFeedbackCount] = useState(0)
  const inFlight = useRef(false)
  const feedbackRef = useRef(null)
  const mounted = useRef(true)

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])

  useEffect(() => {
    if (focusFeedbackCount > 0) feedbackRef.current?.focus()
  }, [focusFeedbackCount])

  async function confirmDeviceAction() {
    if (!pendingDevice || inFlight.current) return
    const target = pendingDevice
    const ended = isEndedDevice(target)
    const signedIn = formatDateTime(target.created_at)
    const loadedUserId = user?.id ?? null
    inFlight.current = true
    setWorking(true)
    setFeedback(null)

    try {
      await revokeDevice(target.id)
      if (!mounted.current) return
      setData((current) => (Array.isArray(current) ? current.filter((item) => item.id !== target.id) : []))
      setFeedback({
        variant: 'info',
        title: ended ? TEXT.deviceRemovedTitle : TEXT.deviceRevokedTitle,
        content: renderWithBdiName(
          (name) => (ended ? TEXT.deviceRemoved(name, signedIn) : TEXT.deviceRevoked(name, signedIn)),
          target.name,
        ),
      })
      setFocusFeedbackCount((count) => count + 1)
      setPendingDevice(null)
    } catch (caught) {
      if (!mounted.current) return
      if (caught instanceof ApiError && (caught.status === 403 || caught.status === 404)) {
        const currentUser = await refresh()
        if (!mounted.current) return
        const accountChanged = Boolean(loadedUserId && currentUser?.id && currentUser.id !== loadedUserId)
        if (accountChanged) {
          setFeedback({
            variant: 'error',
            title: ended ? TEXT.deviceRemoveFailed : TEXT.deviceRevokeFailed,
            content: TEXT.deviceAccountChanged,
          })
          setPendingDevice(null)
          setFocusFeedbackCount((count) => count + 1)
          reload()
        } else {
          setFeedback(mapRevokeFailure(caught, ended))
          setPendingDevice(null)
          if (caught.status === 404) {
            setFocusFeedbackCount((count) => count + 1)
            reload()
          }
        }
      } else {
        setFeedback(mapRevokeFailure(caught, ended))
        setPendingDevice(null)
      }
    } finally {
      inFlight.current = false
      if (mounted.current) setWorking(false)
    }
  }

  const devices = Array.isArray(data) ? data : []

  let body = null
  if (loading) {
    body = (
      <div role="region" aria-label={TEXT.devicesTableCaption} aria-busy="true">
        <p role="status">{TEXT.loadingDevices}</p>
      </div>
    )
  } else if (error?.status === 403) {
    body = <NotPermitted />
  } else if (error) {
    body = (
      <>
        <Notice variant="error" title={TEXT.devicesLoadFailed}>
          {error.message}
        </Notice>
        <div className="devices-error__actions">
          <Button variant="secondary" onClick={reload}>
            {TEXT.uploadRetry}
          </Button>
        </div>
      </>
    )
  } else if (devices.length === 0) {
    body = (
      <div role="region" aria-label={TEXT.devicesTableCaption}>
        <Notice variant="info" title={TEXT.noDevicesTitle}>
          {TEXT.noDevices}
        </Notice>
      </div>
    )
  } else {
    body = (
      <div
        className="table-scroll devices-table-wrap"
        role="region"
        aria-label={TEXT.devicesTableCaption}
        tabIndex={0}
      >
        <table className="devices-table">
          <caption className="visually-hidden">{TEXT.devicesTableCaption}</caption>
          <thead>
            <tr>
              <th scope="col">{TEXT.devicesColumnDevice}</th>
              <th scope="col">{TEXT.devicesColumnStatus}</th>
              <th scope="col">{TEXT.devicesColumnSignedIn}</th>
              <th scope="col">{TEXT.devicesColumnLastUsed}</th>
              <th scope="col">{TEXT.devicesColumnAction}</th>
            </tr>
          </thead>
          <tbody>
            {devices.map((device) => {
              const status = deviceStatus(device)
              const ended = status === 'ended'
              const signedInText = formatDateTime(device.created_at)
              return (
                <tr key={device.id}>
                  <th scope="row">
                    <bdi>{device.name}</bdi>
                  </th>
                  <td>
                    <span className={`device-status device-status--${status}`}>{STATUS_LABEL[status]}</span>
                  </td>
                  <td className="devices-table__time">{formatTimestamp(device.created_at)}</td>
                  <td className="devices-table__time">{formatTimestamp(device.last_used_at)}</td>
                  <td className="devices-table__action">
                    <Button
                      variant="secondary"
                      aria-label={
                        ended
                          ? TEXT.deviceRemoveLabel(device.name, signedInText)
                          : TEXT.deviceRevokeLabel(device.name, signedInText)
                      }
                      onClick={() => setPendingDevice(device)}
                    >
                      {ended ? TEXT.deviceRemove : TEXT.deviceRevoke}
                    </Button>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    )
  }

  const pendingEnded = isEndedDevice(pendingDevice)
  const pendingSignedIn = pendingDevice ? formatDateTime(pendingDevice.created_at) : ''

  return (
    <div className="devices-page">
      <h1>{TEXT.devicesHeading}</h1>
      <p className="devices-page__intro">{TEXT.devicesIntro}</p>

      <div
        ref={feedbackRef}
        className="devices-feedback"
        role={feedback ? 'region' : undefined}
        aria-label={feedback ? TEXT.devicesFeedbackRegion : undefined}
        tabIndex={-1}
      >
        {feedback ? (
          <Notice variant={feedback.variant} title={feedback.title}>
            {feedback.content}
          </Notice>
        ) : null}
      </div>

      {body}

      {pendingDevice ? (
        <Dialog
          title={renderWithBdiName(
            pendingEnded ? TEXT.deviceRemoveConfirmTitle : TEXT.deviceRevokeConfirmTitle,
            pendingDevice.name,
          )}
          confirmLabel={pendingEnded ? TEXT.deviceRemove : TEXT.deviceRevoke}
          busyLabel={pendingEnded ? TEXT.deviceRemoving : TEXT.deviceRevoking}
          cancelLabel={TEXT.deviceActionCancel}
          busy={working}
          returnFocusRef={feedbackRef}
          onConfirm={confirmDeviceAction}
          onCancel={() => {
            if (!working) setPendingDevice(null)
          }}
        >
          <p>
            {pendingSignedIn ? `${TEXT.deviceSignedInSentence(pendingSignedIn)} ` : ''}
            {pendingEnded ? TEXT.deviceRemoveConfirmBody : TEXT.deviceRevokeConfirmBody}
          </p>
        </Dialog>
      ) : null}
    </div>
  )
}
