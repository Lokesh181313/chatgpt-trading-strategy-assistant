# Android app foundation

This is the initial Android client for the read-only Indian Market Intelligence backend.

## Included
- Firebase Email/Password account creation and sign-in.
- Android 13+ notification permission request and a market-alert notification channel.
- FCM registration-token retrieval and secure registration against `POST /devices/register`.
- Stable per-install device ID; Firebase ID tokens are sent as bearer credentials.
- FCM token refresh re-registers the device for the signed-in user.
- Incoming FCM notification display.

## Required one-time Firebase setup
1. Create or select a Firebase project.
2. Add an Android app with package name `com.marketintelligence.app`.
3. Enable **Authentication → Sign-in method → Email/Password**.
4. Enable Cloud Messaging for the Firebase project.
5. Download the generated `google-services.json` and place it at `app/google-services.json`. Do not commit service-account private keys.
6. In the backend hosting environment, configure the Firebase Admin service-account JSON, matching `FCM_PROJECT_ID`, and a persistent `DEVICE_TOKEN_ENCRYPTION_KEY`. Also configure the device-token and private-notification SQLite databases on persistent storage.
7. Build and install the app on an Android device with Google Play services.

The Firebase Android config file contains project/app identifiers, not the Admin service-account private key. The backend service-account JSON and token-encryption key must remain private server-side secrets.

## Current limitations
- The Android client is source code only; no APK is built or signed by this repository.
- A Firebase project and Android app registration have not been verified.
- Backend registration will return an error until the server-side Firebase Admin and encryption settings are configured.
- The backend private notification dispatcher is currently manual; a registered phone will not receive alerts until an authorized dispatcher run sends queued messages.
- The scanner's current alerts are based on historical technical screening and must be reviewed. They are not live trade signals.
