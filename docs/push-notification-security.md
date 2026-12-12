# Push notification security boundary

## Current state

The backend has an optional Firebase Cloud Messaging (FCM) HTTP v1 **topic** dispatcher. Topic delivery is broadcast to every device subscribed to that topic; a topic name is not an access-control boundary. For that reason, delivery is disabled unless the server has valid FCM settings and the operator explicitly sets `FCM_TOPIC_BROADCAST_ACK=true`.

Topic messages contain only a historical technical-screening summary and a manual-review warning. They are not personalized and must not contain account, portfolio, identity, credential, or other sensitive data.

## Why private device registration is not enabled yet

The current API has a deployment-wide notification settings key, but it does not have end-user identity, sessions, or per-user authorization. Reusing the deployment key as a mobile-app credential would expose administrative authority and is not acceptable. Accepting arbitrary FCM registration tokens without authenticating ownership would also allow unauthorized token enrollment and notification abuse.

## Required design before private Android push

1. Establish a real user authentication mechanism (for example, Firebase Authentication with server-side ID-token verification, or another verified identity provider).
2. Require authenticated requests and bind each device registration to the verified user ID.
3. Validate FCM registration tokens and app/device attestation where supported.
4. Encrypt tokens at rest with a managed key (KMS or a rotated server-side encryption key); never log tokens.
5. Provide authenticated token rotation, device removal, and account-wide revocation.
6. Send direct-to-token messages, not public topics, for private/user-specific alerts.
7. Keep service-account credentials only in the server secret store and restrict their IAM permissions.
8. Verify end-to-end delivery on a real Android device before enabling scheduled delivery.

## Acceptance criteria

- Unauthenticated registration, listing, or deletion is rejected.
- One user cannot read, replace, or remove another user's device token.
- Tokens and service-account secrets never appear in API responses, logs, or error messages.
- Duplicate registration and token rotation are idempotent.
- Revoked devices stop receiving messages.
- The notification outbox marks an item sent only after FCM accepts the request.
- Delivery is opt-in, rate-limited, observable, and disabled by default.

Until these prerequisites are implemented, use only the explicitly acknowledged broadcast topic mode for non-sensitive market-screening notices, or leave push disabled.
