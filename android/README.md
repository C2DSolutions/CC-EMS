# EMSwiz for Android

Opens `https://app.emswiz.com` full screen (a Trusted Web Activity). Website updates reach the app without a new APK.

Build: `gradle -p android assembleRelease` with JDK 17 or 21 and the Android SDK (platform 36).
The APK is in `android/app/build/outputs/apk/release/`.

The signing key is kept outside the repository, in `~/emswiz-android-key` (or `EMSWIZ_KEY_DIR`). Back it up: updates to the app must be signed with the same key.
Its fingerprint is in `frontend/public/.well-known/assetlinks.json`.
