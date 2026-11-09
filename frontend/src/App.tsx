/**
 * App.tsx — SpecTrail Multi-Page Application Shell & Router Dispatcher.
 *
 * Dedicated Pages:
 *   /              → HomePage (Hero, features, flow map, proof semantics)
 *   /demo          → ExploreDemoPage (orders_api golden fixture benchmark)
 *   /verify        → VerifyPage (Repository intake, dual dropzones, live execution)
 *   /docs          → DocsPage (Complete architecture, proof rules, security)
 *   /results/:id   → ResultsPageWrapper (Traceability graph, evidence drawer, mutation results)
 *   /privacy       → PrivacyPolicyPage (Compliant public disclosures)
 */

import { RouterProvider, useLocation, useNavigate, matchPath, Link } from './router'
import { AppLayout } from './components/layout/AppLayout'
import { HomePage } from './pages/HomePage'
import { ExploreDemoPage } from './pages/ExploreDemoPage'
import { VerifyPage } from './pages/VerifyPage'
import { HistoryPage } from './pages/HistoryPage'
import { DocsPage } from './pages/DocsPage'
import { ResultsPageWrapper } from './pages/ResultsPageWrapper'
import { PrivacyPolicyPage } from './pages/PrivacyPolicyPage'
import { ProgressPage } from './pages/ProgressPage'
import { ToastProvider } from './components/ui/Toast'

function RouteContent() {
  const { pathname } = useLocation()
  const navigate = useNavigate()

  // 1. Home
  if (pathname === '/') {
    return <HomePage />
  }

  // 2. Explore Demo
  if (pathname === '/demo') {
    return <ExploreDemoPage />
  }

  // 3. Verify Repository
  if (pathname === '/verify') {
    return <VerifyPage />
  }

  // 4. Verification History
  if (pathname === '/history') {
    return <HistoryPage />
  }

  // 5. Documentation
  if (pathname === '/docs' || pathname.startsWith('/docs/')) {
    return <DocsPage />
  }

  // 6. Results
  if (pathname.startsWith('/results')) {
    return <ResultsPageWrapper />
  }

  // 7. Privacy Policy
  if (pathname === '/privacy') {
    return <PrivacyPolicyPage onClose={() => navigate('/')} />
  }

  // 8. Explicit Progress Route: /progress/:jobId
  const progressMatch = matchPath('/progress/:jobId', pathname)
  if (progressMatch.matched && progressMatch.params.jobId) {
    const pJobId = progressMatch.params.jobId
    return (
      <ProgressPage
        jobId={pJobId}
        onComplete={() => navigate(`/results/${pJobId}`)}
        onFailed={() => navigate('/verify')}
        onReset={() => navigate('/verify')}
      />
    )
  }

  // 8. 404 Page Not Found
  return (
    <div className="max-w-md mx-auto my-24 p-8 card bg-surface-panel/90 border-line text-center space-y-4">
      <div className="w-12 h-12 rounded-full bg-failed/10 border border-failed/30 flex items-center justify-center mx-auto text-failed font-mono text-xl">
        404
      </div>
      <h1 className="text-xl font-display font-bold text-text">Page Not Found</h1>
      <p className="text-xs font-mono text-text-muted leading-relaxed">
        The route <code className="text-accent">{pathname}</code> does not exist on this SpecTrail instance.
      </p>
      <div className="flex gap-3 justify-center pt-2">
        <Link to="/" className="btn-primary text-xs font-mono">
          Return to Home
        </Link>
        <Link
          to="/demo"
          className="px-4 py-2 rounded-lg border border-line bg-surface hover:bg-surface-lift text-xs font-mono text-text hover:text-white transition-colors"
        >
          Explore Demo
        </Link>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <RouterProvider>
      <ToastProvider>
        <AppLayout>
          <RouteContent />
        </AppLayout>
      </ToastProvider>
    </RouterProvider>
  )
}
