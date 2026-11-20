# API Rate Limiter Specification

Acceptance requirements for sliding window rate limiting and HTTP 429 throttling.

## REQ-001: Permitted Request Flow
The rate limiter must allow inbound requests that do not exceed the rate ceiling.
- **REQ-001.C1**: Inbound requests within rate limit quota must return HTTP 200.

## REQ-002: Rate Limit Throttling
The rate limiter must throttle clients exceeding requests-per-minute quotas.
- **REQ-002.C1**: Inbound requests exceeding quota must be throttled with HTTP 429 Too Many Requests.

## REQ-003: Rate Limit Response Headers
The rate limiter middleware must include quota headers on evaluated requests.
- **REQ-003.C1**: Rate limited responses must include X-RateLimit-Remaining header and return HTTP 200.

## REQ-004: Token Bucket Replenishment
The token bucket algorithm must replenish consumed tokens over time.
- **REQ-004.C1**: After elapsed refill interval, available tokens must increase to capacity.

## REQ-005: Whitelist IP Bypass
The security gateway must allow whitelisted client IP addresses to bypass limits.
- **REQ-005.C1**: Requests originating from whitelisted IP 192.168.1.1 must bypass limits and return HTTP 200.

## REQ-006: Subscription Tier Quotas
The rate limiter must assign higher rate limits to enterprise API keys.
- **REQ-006.C1**: Enterprise subscription tier upgrades must record audit log confirmations of quota increase.

## REQ-007: Throttler High-Volume Efficiency
The rate limiter check must execute with minimal latency.
- **REQ-007.C1**: The rate limiter shall respond quickly and handle spikes gracefully.
