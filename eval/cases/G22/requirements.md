# OAuth 2.0 Token Lifecycle Specification

Acceptance requirements for token issuing, refresh rotation, and revocation.

## REQ-001: Token Pair Issuance
The authorization server must issue access and refresh token pairs.
- **REQ-001.C1**: Inbound token grant request must return access and refresh tokens and return HTTP 200.

## REQ-002: Refresh Token Rotation
The token service must rotate refresh tokens upon exchange.
- **REQ-002.C1**: Exchanging a refresh token must invalidate previous token and return HTTP 200.

## REQ-003: Revoked Token Rejection
The token validator must reject revoked authorization tokens.
- **REQ-003.C1**: Inbound check for revoked token in TokenStore must return True.

## REQ-004: Expired Refresh Token
The token issuer must reject expired refresh tokens.
- **REQ-004.C1**: Exchanging an expired refresh token must return HTTP 401 Unauthorized.

## REQ-005: Token Family Replay Invalidation
The security controller must revoke the entire token family when token replay is detected.
- **REQ-005.C1**: When refresh token is reused, token store must mark sibling access token revoked.

## REQ-006: Device Fingerprint Binding
The token session store must bind tokens to hardware device signatures.
- **REQ-006.C1**: New device token issues must record audit log confirmations of fingerprint binding.

## REQ-007: User-Friendly Consent Dialog
The OAuth authorization screen must present scopes clearly.
- **REQ-007.C1**: The OAuth consent screen shall present user-friendly permissions and respond quickly.
