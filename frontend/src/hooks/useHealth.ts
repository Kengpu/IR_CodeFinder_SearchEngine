import { useEffect, useState } from 'react'
import { getHealth } from '../services/api'
import type { HealthResponse } from '../types/api'

/** undefined while loading, null when the backend cannot be reached. */
export function useHealth() {
  const [health, setHealth] = useState<HealthResponse | null | undefined>(undefined)
  useEffect(() => {
    const controller = new AbortController()
    getHealth(controller.signal).then(setHealth).catch(() => { if (!controller.signal.aborted) setHealth(null) })
    return () => controller.abort()
  }, [])
  return health
}
