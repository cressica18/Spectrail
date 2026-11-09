import { useParams, useNavigate, Link } from '../router'
import { ResultsPage } from './ResultsPage'

export function ResultsPageWrapper() {
  const { jobId } = useParams<{ jobId: string }>()
  const navigate = useNavigate()

  const handleReset = () => {
    navigate('/verify')
  }

  if (!jobId || jobId.trim() === '') {
    return (
      <div className="max-w-md mx-auto my-20 p-8 card bg-surface-panel/90 border-line text-center space-y-4">
        <div className="w-12 h-12 rounded-full bg-accent/10 border border-accent/30 flex items-center justify-center mx-auto text-accent">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="8" x2="12" y2="12" />
            <line x1="12" y1="16" x2="12.01" y2="16" />
          </svg>
        </div>
        <h1 className="text-lg font-display font-bold text-text">No Verification Job Specified</h1>
        <p className="text-xs font-mono text-text-muted leading-relaxed">
          Please provide a valid Job ID in the URL (<code className="text-accent">/results/:jobId</code>) or launch a verification job.
        </p>
        <div className="flex gap-3 justify-center pt-2">
          <Link to="/demo" className="btn-primary text-xs font-mono">
            Explore Demo
          </Link>
          <Link
            to="/verify"
            className="px-4 py-2 rounded-lg border border-line bg-surface hover:bg-surface-lift text-xs font-mono text-text hover:text-white transition-colors"
          >
            Verify Repository
          </Link>
        </div>
      </div>
    )
  }

  return <ResultsPage jobId={jobId} onReset={handleReset} />
}

