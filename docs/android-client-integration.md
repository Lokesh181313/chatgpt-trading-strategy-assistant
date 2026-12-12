# Android client integration: Firebase Auth + private market alerts

This backend repository does not currently contain an Android application. This document defines the client contract and a safe integration sequence for a separate Android app. Do not add Firebase service-account credentials or `google-services.json` to this repository.

## 1. Required Android/Firebase setup

In the Android application:
- Register the Android application in the same Firebase project used by the backend.
- Add the Firebase Android BoM, Firebase Authentication, and Firebase Cloud Messaging SDKs using the current versions from the official Firebase Android setup guide.
- Add the app-specific `google-services.json` locally. Keep it out of Git if it contains project configuration you do not want public; never confuse it with the backend service-account JSON.
- Enable the Android app's Firebase Authentication provider(s).
- Request notification permission at runtime on Android 13+ and create a notification channel on Android 8+.
- The mobile app must never contain `FCM_SERVICE_ACCOUNT_JSON`, a service-account private key, `NOTIFICATION_SETTINGS_KEY`, or `DEVICE_TOKEN_ENCRYPTION_KEY`.

The backend's Firebase Admin service account remains server-side. Firebase Authentication ID tokens are short-lived user credentials; obtain them from the signed-in Firebase user when making API requests and do not store them yourself.

## 2. Backend environment

Before connecting a device, deploy the development branch to a non-production preview environment and configure privately:
- `FCM_SERVICE_ACCOUNT_JSON`: Firebase Admin service account JSON.
- `FCM_PROJECT_ID`: the same Firebase project ID as the service account.
- `DEVICE_TOKEN_ENCRYPTION_KEY`: a valid Fernet key.
- `DEVICE_TOKENS_DB`: SQLite path on persistent storage.
- `PRIVATE_NOTIFICATION_DB`: SQLite path on persistent storage.
- `SCAN_ALERTS_DB`: persistent scan-alert database path.
- `NOTIFICATION_SETTINGS_KEY`: long random admin-only key for manual dispatch.

Do not point the app at the existing production URL until these endpoints have been deployed and verified in a separate release.

## 3. Authenticated device registration contract

Base URL: the development preview URL, HTTPS only.

### Register or rotate a device token

`POST /devices/register`

Headers:
- `Authorization: Bearer <Firebase ID token>`
- `Content-Type: application/json`

Body:
```json
{
  "device_id": "a-stable-random-install-id",
  "platform": "android",
  "fcm_token": "<current FCM registration token>"
}
```

Success response contains device metadata only:
```json
{
  "device_id": "a-stable-random-install-id",
  "platform": "android",
  "registered": true
}
```

The backend derives the owner from the verified Firebase UID. Never send a `user_id` in the request. The server encrypts the FCM token at rest and does not return it from registration or device-list endpoints.

### List and remove this user's devices

- `GET /devices` with the same bearer header.
- `DELETE /devices/{device_id}` before signing out, while the Firebase user is still authenticated.

### User-specific alert preferences

`PUT /notifications/private/preferences`

```json
{
  "enabled": true,
  "min_severity": "HIGH",
  "symbols": ["RELIANCE", "TCS"]
}
```

Read with `GET /notifications/private/preferences`; check delivery state with `GET /notifications/private/status`.

## 4. Kotlin integration outline

Use your existing networking layer (Retrofit/OkHttp/Ktor). The key rule is to fetch a fresh Firebase ID token for each authenticated API operation.

```kotlin
suspend fun firebaseBearerToken(): String {
    val user = FirebaseAuth.getInstance().currentUser
        ?: error("User must sign in before registering a device")
    val result = user.getIdToken(false).await()
    return "Bearer ${result.token ?: error("Firebase ID token unavailable")}"
}
```

Use a stable random installation identifier, generated once and saved in app-private preferences. It is an identifier, not a secret. Do not use the FCM token as the device ID.

```kotlin
fun installationId(context: Context): String {
    val prefs = context.getSharedPreferences("app_installation", Context.MODE_PRIVATE)
    return prefs.getString("device_id", null) ?: UUID.randomUUID().toString()
        .also { prefs.edit().putString("device_id", it).apply() }
}
```

Register after sign-in and whenever FCM rotates the token. A simplified Firebase Messaging service:

```kotlin
class MarketMessagingService : FirebaseMessagingService() {
    override fun onNewToken(token: String) {
        // Enqueue a WorkManager task. The worker should wait until a Firebase
        // user is signed in, obtain a fresh ID token, then POST /devices/register.
        // Do not log the FCM token or bearer token.
        DeviceRegistrationWork.enqueue(applicationContext, token)
    }

    override fun onMessageReceived(message: RemoteMessage) {
        // Create/update the app's local notification using the app's channel.
        // Treat payload values as untrusted display data; fetch details from
        // the authenticated API if a detail screen is needed.
        MarketAlertNotifications.show(applicationContext, message.data)
    }
}
```

The names `DeviceRegistrationWork` and `MarketAlertNotifications` above are app-layer placeholders, not backend APIs. Implement network retry with WorkManager constraints (network connected), bounded exponential backoff, and no token logging. Also register the current `FirebaseMessaging.getInstance().token` after a successful sign-in; `onNewToken` alone does not cover an already-issued token when the user first logs in.

On sign-out, attempt `DELETE /devices/{device_id}` before Firebase sign-out. If offline, enqueue a user-scoped cleanup only if your app can safely retain the prior authenticated session; otherwise require cleanup on the next authenticated session. Never send one user's device registration under another user's Firebase account.

## 5. Notification handling and user experience

- Declare `POST_NOTIFICATIONS` and request permission at runtime on Android 13+.
- Create a stable notification channel (for example, `market_alerts`) with a user-visible name and importance.
- FCM notification payloads may be displayed by Android automatically while the app is backgrounded; foreground handling should build a local notification. Avoid showing duplicate notifications for the same message.
- Use `alert_fingerprint` as an idempotency key in the client notification layer.
- Display that scanner alerts are based on historical candles and require review. They are not real-time guarantees or trade instructions.
- Respect the user's in-app notification toggle and watchlist.

## 6. Acceptance test before release

1. Sign in as Firebase user A; register device A; confirm `GET /devices` shows metadata only.
2. Sign in as user B; confirm B cannot list or delete A's device.
3. Rotate A's FCM token; confirm the same device record updates and no token is returned.
4. Enable private notifications for a test symbol and HIGH severity; confirm only matching alerts enter A's outbox.
5. Confirm B's device never receives A's alert.
6. Revoke A's Firebase session/token and confirm protected API calls fail.
7. Test token rotation, app reinstall, logout, notification permission denied, offline retries, and duplicate FCM messages.
8. Confirm the Android app displays the historical-data/review-required wording.
9. Verify no credentials, tokens, or bearer headers appear in logs, crash reports, screenshots, or source control.

## Current limitation

This backend repository has no Android Gradle project, Firebase Android app registration, or real device token. The guide is an integration contract only; it does not claim Android notifications are deployed or tested. A separate Android app repository or project is needed to implement and run the client acceptance tests.
