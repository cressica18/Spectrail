/**
 * App.tsx — SpecTrail root application component.
 *
 * Simple state-machine router (no React Router dependency needed):
 *   landing → progress → results
 *                     ↓
 *                   (failed) → back to landing with error displayed
 *                     ↓
 *                   (privacy) → back to landing
 *
 * Any screen can navigate back to landing.
 */

import { useCallback, useState } from 'react'
import { LandingPage } from './pages/LandingPage'
import { ProgressPage } from './pages/ProgressPage'
import { ResultsPage } from './pages/ResultsPage'
import { PrivacyPolicyPage } from './pages/PrivacyPolicyPage'

type Screen = 'landing' | 'progress' | 'results' | 'privacy'

interface AppState {
  screen: Screen
  jobId: string | null
  pipelineError: string | null
}

const INITIAL_STATE: AppState = {
  screen: 'landing',
  jobId: null,
  pipelineError: null,
}

export default function App() {
  const [state, setState] = useState<AppState>(INITIAL_STATE)

  const handleJobCreated = useCallback((jobId: string) => {
    setState({ screen: 'progress', jobId, pipelineError: null })
  }, [])

  const handleComplete = useCallback(() => {
    setState((s) => ({ ...s, screen: 'results' }))
  }, [])

  const handleFailed = useCallback((error: string) => {
    setState((s) => ({ ...s, pipelineError: error }))
  }, [])

  const handleReset = useCallback(() => {
    setState(INITIAL_STATE)
  }, [])

  const handlePrivacyPolicy = useCallback(() => {
    setState((s) => ({ ...s, screen: 'privacy' }))
  }, [])

  const handleClosePrivacyPolicy = useCallback(() => {
    setState((s) => ({ ...s, screen: 'landing' }))
  }, [])

  const { screen, jobId, pipelineError } = state

  return (
    <>
      <a href="#main-content" className="skip-link">Skip to main content</a>
      {screen === 'landing' && (
        <LandingPage
          onJobCreated={handleJobCreated}
          onPrivacyPolicy={handlePrivacyPolicy}
          initialError={pipelineError}
        />
      )}

      {screen === 'progress' && jobId && (
        <ProgressPage
          jobId={jobId}
          onComplete={handleComplete}
          onFailed={handleFailed}
          onReset={handleReset}
        />
      )}

      {screen === 'results' && jobId && (
        <ResultsPage
          jobId={jobId}
          onReset={handleReset}
        />
      )}

      {screen === 'privacy' && (
        <PrivacyPolicyPage onClose={handleClosePrivacyPolicy} />
      )}
    </>
  )
}
