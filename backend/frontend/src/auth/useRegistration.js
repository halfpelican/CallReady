import { useContext } from 'react'
import { RegistrationContext } from './registrationContext.js'

export default function useRegistration() {
  const value = useContext(RegistrationContext)
  if (value === null) {
    throw new Error('useRegistration must be used inside <RegistrationProvider>')
  }
  return value
}
