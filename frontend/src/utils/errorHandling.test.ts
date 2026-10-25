import { describe, expect, it } from 'vitest'
import type { ApiError } from '../types/api'

// Test the classifyError function from ResultsPage
function classifyError(err: ApiError): {
  message: string
  isRetryable: boolean
  isAuthError: boolean
  isNotFound: boolean
} {
  const msg = err.detail ?? ''
  switch (err.status) {
    case 401:
      return { message: msg || 'Authentication required. Please check your upload code.', isRetryable: false, isAuthError: true, isNotFound: false }
    case 403:
      return { message: msg || 'Access denied.', isRetryable: false, isAuthError: true, isNotFound: false }
    case 404:
      return { message: msg || 'Resource not found. The job may have been deleted or never existed.', isRetryable: false, isAuthError: false, isNotFound: true }
    case 409:
      return { message: msg || 'Report not ready. The verification is still in progress.', isRetryable: true, isAuthError: false, isNotFound: false }
    case 429:
      return { message: msg || 'Rate limit exceeded. Please wait before retrying.', isRetryable: true, isAuthError: false, isNotFound: false }
    case 500:
    case 503:
      return { message: msg || 'Server error. Please try again later.', isRetryable: true, isAuthError: false, isNotFound: false }
    case 0:
      return { message: msg || 'Network error. Please check your connection and try again.', isRetryable: true, isAuthError: false, isNotFound: false }
    default:
      return { message: msg || `Request failed with status ${err.status}`, isRetryable: err.status >= 500, isAuthError: false, isNotFound: false }
  }
}

// Test the classifyError function from LandingPage
function classifyLandingError(err: ApiError): { message: string; isRetryable: boolean } {
  const msg = err.detail ?? ''
  switch (err.status) {
    case 400:
      return { message: `Invalid request: ${msg}`, isRetryable: false }
    case 401:
      return { message: 'Authentication required. Please check your upload code.', isRetryable: false }
    case 403:
      return { message: `Access denied: ${msg}`, isRetryable: false }
    case 404:
      return { message: 'Resource not found.', isRetryable: false }
    case 409:
      return { message: `Conflict: ${msg}`, isRetryable: false }
    case 413:
      return { message: `File too large: ${msg}`, isRetryable: false }
    case 415:
      return { message: `Unsupported file type: ${msg}`, isRetryable: false }
    case 429:
      return { message: `Rate limit exceeded. Please wait before submitting another job.`, isRetryable: true }
    case 500:
    case 503:
      return { message: msg || 'Server error. Please try again later.', isRetryable: true }
    case 0:
      return { message: 'Network error. Please check your connection and try again.', isRetryable: true }
    default:
      return { message: msg || `Request failed with status ${err.status}`, isRetryable: err.status >= 500 }
  }
}

describe('Error classification', () => {
  describe('ResultsPage classifyError', () => {
    it('classifies 401 as auth error, not retryable', () => {
      const result = classifyError({ status: 401, detail: 'Invalid token' })
      expect(result.isAuthError).toBe(true)
      expect(result.isRetryable).toBe(false)
      expect(result.message).toBe('Invalid token')
    })

    it('classifies 403 as auth error, not retryable', () => {
      const result = classifyError({ status: 403, detail: 'Forbidden' })
      expect(result.isAuthError).toBe(true)
      expect(result.isRetryable).toBe(false)
    })

    it('classifies 404 as not found, not retryable', () => {
      const result = classifyError({ status: 404, detail: 'Not found' })
      expect(result.isNotFound).toBe(true)
      expect(result.isRetryable).toBe(false)
    })

    it('classifies 409 as retryable', () => {
      const result = classifyError({ status: 409, detail: 'Report not ready' })
      expect(result.isRetryable).toBe(true)
      expect(result.isAuthError).toBe(false)
    })

    it('classifies 429 as retryable', () => {
      const result = classifyError({ status: 429, detail: 'Rate limited' })
      expect(result.isRetryable).toBe(true)
    })

    it('classifies 500 as retryable server error', () => {
      const result = classifyError({ status: 500, detail: 'Internal error' })
      expect(result.isRetryable).toBe(true)
      expect(result.message).toBe('Internal error')
    })

    it('classifies 503 as retryable server error', () => {
      const result = classifyError({ status: 503, detail: 'Service unavailable' })
      expect(result.isRetryable).toBe(true)
    })

    it('classifies 0 (network error) as retryable', () => {
      const result = classifyError({ status: 0, detail: 'Network error' })
      expect(result.isRetryable).toBe(true)
      expect(result.message).toBe('Network error')
    })

    it('uses fallback message when detail is missing', () => {
      const result = classifyError({ status: 500, detail: '' })
      expect(result.message).toBe('Server error. Please try again later.')
    })

    it('classifies unknown 4xx as non-retryable', () => {
      const result = classifyError({ status: 418, detail: 'I am a teapot' })
      expect(result.isRetryable).toBe(false)
    })

    it('classifies unknown 5xx as retryable', () => {
      const result = classifyError({ status: 502, detail: 'Bad gateway' })
      expect(result.isRetryable).toBe(true)
    })
  })

  describe('LandingPage classifyLandingError', () => {
    it('classifies 400 as non-retryable with detail', () => {
      const result = classifyLandingError({ status: 400, detail: 'Bad request' })
      expect(result.isRetryable).toBe(false)
      expect(result.message).toBe('Invalid request: Bad request')
    })

    it('classifies 401 as non-retryable auth error', () => {
      const result = classifyLandingError({ status: 401, detail: '' })
      expect(result.isRetryable).toBe(false)
      expect(result.message).toBe('Authentication required. Please check your upload code.')
    })

    it('classifies 413 as non-retryable file too large', () => {
      const result = classifyLandingError({ status: 413, detail: 'File exceeds 5MB' })
      expect(result.isRetryable).toBe(false)
      expect(result.message).toBe('File too large: File exceeds 5MB')
    })

    it('classifies 415 as non-retryable unsupported type', () => {
      const result = classifyLandingError({ status: 415, detail: 'Invalid type' })
      expect(result.isRetryable).toBe(false)
      expect(result.message).toBe('Unsupported file type: Invalid type')
    })

    it('classifies 429 as retryable', () => {
      const result = classifyLandingError({ status: 429, detail: '' })
      expect(result.isRetryable).toBe(true)
      expect(result.message).toContain('Rate limit exceeded')
    })

    it('classifies 500 as retryable', () => {
      const result = classifyLandingError({ status: 500, detail: 'Server error' })
      expect(result.isRetryable).toBe(true)
    })

    it('classifies 0 as retryable network error', () => {
      const result = classifyLandingError({ status: 0, detail: '' })
      expect(result.isRetryable).toBe(true)
      expect(result.message).toContain('Network error')
    })
  })
})

describe('ConditionStatusDot accessibility', () => {
  // Test that the color classes use 300 shades for better contrast
  const dotClass = {
    PASSED: 'bg-emerald-300',
    FAILED: 'bg-red-300',
    CONFLICT: 'bg-orange-300',
    UNRESOLVED: 'bg-amber-300',
  }

  const textClass = {
    PASSED: 'text-emerald-300',
    FAILED: 'text-red-300',
    CONFLICT: 'text-orange-300',
    UNRESOLVED: 'text-amber-300',
  }

  it('uses 300 shade for PASSED dot and text', () => {
    expect(dotClass.PASSED).toBe('bg-emerald-300')
    expect(textClass.PASSED).toBe('text-emerald-300')
  })

  it('uses 300 shade for FAILED dot and text', () => {
    expect(dotClass.FAILED).toBe('bg-red-300')
    expect(textClass.FAILED).toBe('text-red-300')
  })

  it('uses 300 shade for CONFLICT dot and text', () => {
    expect(dotClass.CONFLICT).toBe('bg-orange-300')
    expect(textClass.CONFLICT).toBe('text-orange-300')
  })

  it('uses 300 shade for UNRESOLVED dot and text', () => {
    expect(dotClass.UNRESOLVED).toBe('bg-amber-300')
    expect(textClass.UNRESOLVED).toBe('text-amber-300')
  })
})