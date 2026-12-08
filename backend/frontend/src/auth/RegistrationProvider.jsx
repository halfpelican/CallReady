import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { getLockoutPolicy } from '../api/auth.js'
import { REGISTRATION, RegistrationContext } from './registrationContext.js'
import useAuth from './useAuth.js'

/** The reply's `registration_open`, read as C-06 reads the setting: only the JSON boolean `true` opens. */
function isOpen(reply) {
  return reply !== null && typeof reply === 'object' && reply.registration_open === true
}

/**
 * Whether this server takes new accounts (CR-07, C-06), learnt in one place for the three
 * links to the register page (the navigation, the home page, the sign-in page) and for the
 * page itself.
 *
 * The answer is `registration_open` on GET /api/auth/lockout-policy (Benjamin's ruling 7 of 7
 * December 2026, C-06's "Addition, S3-3"). Only the JSON boolean `true` opens. A missing field,
 * or any other value, is closed, which is also the server's own default. A read that fails is
 * neither: the register page says it could not find out (src/pages/Register.jsx), and the links
 * stay hidden. Closed is the default, and a link that appears and then vanishes is worse than one
 * that appears late, so no link is shown before the server has said open.
 *
 * It asks once, when the session check has settled with nobody signed in. A signed-in user is
 * shown none of the links and is sent on from the register page, so nothing is asked for them.
 * The same reply carries FR-03's lockout policy (D-130 decision 7), which the sign-in page reads
 * from `policy` here instead of asking again (src/pages/Login.jsx). `check()` asks again: the
 * register page's retry, and the sign-in page when a sign-in fails before it has the policy.
 *
 * None of this is security. The register route refuses on the server whatever the page shows
 * (CLAUDE.md §6, invariant 4).
 */
export default function RegistrationProvider({ children }) {
  const { user, loading } = useAuth()
  const [state, setState] = useState({ status: REGISTRATION.checking, policy: null })
  // Whether the route has been asked at all, so the read on arrival happens once.
  const asked = useRef(false)
  // The read in flight, shared with every caller of `check` until it has answered.
  const inFlight = useRef(null)

  const check = useCallback(() => {
    if (inFlight.current) return inFlight.current
    asked.current = true
    // Only an answer that failed gives way to `checking`. An open or closed answer stays while a
    // later read is in flight, so a link already shown does not vanish and come back.
    setState((current) =>
      current.status === REGISTRATION.failed ? { ...current, status: REGISTRATION.checking } : current,
    )
    const request = getLockoutPolicy()
      .then(
        (reply) => {
          setState({
            status: isOpen(reply) ? REGISTRATION.open : REGISTRATION.closed,
            policy: reply !== null && typeof reply === 'object' ? reply : null,
          })
          return reply
        },
        () => {
          // A read that fails after an answer leaves that answer standing.
          setState((current) =>
            current.status === REGISTRATION.checking ? { ...current, status: REGISTRATION.failed } : current,
          )
          return null
        },
      )
      .finally(() => {
        inFlight.current = null
      })
    inFlight.current = request
    return request
  }, [])

  // The register route answered 403 `registration_closed` (src/pages/Register.jsx): the setting
  // changed after the page was opened. The links go as well as the form.
  const markClosed = useCallback(() => {
    setState((current) => ({ ...current, status: REGISTRATION.closed }))
  }, [])

  useEffect(() => {
    if (loading || user || asked.current) return
    check()
  }, [loading, user, check])

  const value = useMemo(
    () => ({ status: state.status, policy: state.policy, check, markClosed }),
    [state, check, markClosed],
  )

  return <RegistrationContext.Provider value={value}>{children}</RegistrationContext.Provider>
}
