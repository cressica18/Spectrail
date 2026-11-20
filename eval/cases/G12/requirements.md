# Real-Time Messaging & Chat Specification

Acceptance requirements for multi-channel chat, profanity filtering, and presence.

## REQ-001: Channel Creation
The messaging service must allow users to create distinct chat channels.
- **REQ-001.C1**: Creating a channel with a non-empty name must store the channel and return HTTP 201 Created.

## REQ-002: Message Profanity Filtering
The chat filter must censor prohibited vulgarity in message content.
- **REQ-002.C1**: Messages containing prohibited profanity words must have vulgar terms masked with asterisks.

## REQ-003: User Online Presence
The presence manager must update user online status upon heartbeat.
- **REQ-003.C1**: Sending a heartbeat signal must mark user status as online.

## REQ-004: Graceful Network Recovery
The network socket layer must sustain connections under poor conditions.
- **REQ-004.C1**: The message delivery layer shall operate seamlessly and recover gracefully from disconnects.

## REQ-005: User-Friendly Presence Indicators
The UI presence subsystem must present clear indicators.
- **REQ-005.C1**: The user status widget shall display user-friendly status badges.

## REQ-006: High Performance Message Broadcast
The messaging broker must broadcast rapidly to active subscribers.
- **REQ-006.C1**: Real-time message dispatch shall respond quickly during high-volume spikes.

## REQ-007: Channel Message Archival
The storage subsystem must preserve message archives when a channel is removed.
- **REQ-007.C1**: When a channel is closed, audit log records must be persisted with status archived.
