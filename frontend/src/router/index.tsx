import React, { createContext, useContext, useEffect, useState, useCallback, useMemo } from 'react'

export interface RouteMatch {
  pathname: string
  params: Record<string, string>
}

interface RouterContextType {
  pathname: string
  navigate: (to: string, options?: { replace?: boolean }) => void
}

const RouterContext = createContext<RouterContextType>({
  pathname: '/',
  navigate: () => {},
})

const NAVIGATE_EVENT = 'spectrail_navigate'

/**
 * Custom router provider that synchronizes with window.location and window.history.
 */
export function RouterProvider({ children }: { children: React.ReactNode }) {
  const [pathname, setPathname] = useState<string>(() => {
    if (typeof window === 'undefined') return '/'
    return window.location.pathname || '/'
  })

  useEffect(() => {
    const handlePopState = () => {
      setPathname(window.location.pathname || '/')
    }

    const handleCustomNavigate = (e: Event) => {
      const detail = (e as CustomEvent<{ to: string }>).detail
      if (detail && detail.to) {
        setPathname(detail.to)
      }
    }

    window.addEventListener('popstate', handlePopState)
    window.addEventListener(NAVIGATE_EVENT, handleCustomNavigate)
    return () => {
      window.removeEventListener('popstate', handlePopState)
      window.removeEventListener(NAVIGATE_EVENT, handleCustomNavigate)
    }
  }, [])

  const navigate = useCallback((to: string, options?: { replace?: boolean }) => {
    if (typeof window === 'undefined') return
    const current = window.location.pathname
    if (current === to && !options?.replace) return

    if (options?.replace) {
      window.history.replaceState({}, '', to)
    } else {
      window.history.pushState({}, '', to)
    }
    setPathname(to)
    window.dispatchEvent(new CustomEvent(NAVIGATE_EVENT, { detail: { to } }))
    try {
      if (typeof window !== 'undefined' && typeof window.scrollTo === 'function' && !window.navigator?.userAgent?.includes('jsdom')) {
        window.scrollTo({ top: 0, behavior: 'smooth' })
      }
    } catch {
      // ignore jsdom / unsupported browser errors
    }
  }, [])

  const value = useMemo(() => ({ pathname, navigate }), [pathname, navigate])

  return <RouterContext.Provider value={value}>{children}</RouterContext.Provider>
}

export function useLocation() {
  const { pathname } = useContext(RouterContext)
  return { pathname }
}

export function useNavigate() {
  const { navigate } = useContext(RouterContext)
  return navigate
}

export interface LinkProps extends React.AnchorHTMLAttributes<HTMLAnchorElement> {
  to: string
  replace?: boolean
  activeClassName?: string
}

export function Link({ to, replace, className = '', activeClassName = '', children, onClick, ...rest }: LinkProps) {
  const { pathname, navigate } = useContext(RouterContext)
  const isActive = pathname === to || (to !== '/' && pathname.startsWith(to))

  const handleClick = (e: React.MouseEvent<HTMLAnchorElement>) => {
    if (onClick) onClick(e)
    if (!e.defaultPrevented && e.button === 0 && !e.metaKey && !e.ctrlKey && !e.altKey && !e.shiftKey) {
      e.preventDefault()
      navigate(to, { replace })
    }
  }

  const combinedClass = `${className} ${isActive ? activeClassName : ''}`.trim()

  return (
    <a href={to} onClick={handleClick} className={combinedClass} {...rest}>
      {children}
    </a>
  )
}

/**
 * Match a path pattern like "/results/:jobId" against an actual pathname like "/results/123".
 */
export function matchPath(pattern: string, pathname: string): { matched: boolean; params: Record<string, string> } {
  const patternSegments = pattern.split('/').filter(Boolean)
  const pathSegments = pathname.split('/').filter(Boolean)

  if (patternSegments.length !== pathSegments.length) {
    return { matched: false, params: {} }
  }

  const params: Record<string, string> = {}

  for (let i = 0; i < patternSegments.length; i++) {
    const pSeg = patternSegments[i]
    const aSeg = pathSegments[i]

    if (pSeg.startsWith(':')) {
      const paramName = pSeg.slice(1)
      params[paramName] = aSeg
    } else if (pSeg !== aSeg) {
      return { matched: false, params: {} }
    }
  }

  return { matched: true, params }
}

export function useParams<T extends Record<string, string>>(): T {
  const { pathname } = useLocation()

  // Match common routes with dynamic parameters
  const resultsMatch = matchPath('/results/:jobId', pathname)
  if (resultsMatch.matched) return resultsMatch.params as T

  const progressMatch = matchPath('/progress/:jobId', pathname)
  if (progressMatch.matched) return progressMatch.params as T

  const docsMatch = matchPath('/docs/:section', pathname)
  if (docsMatch.matched) return docsMatch.params as T

  return {} as T
}
