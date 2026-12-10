# Native Android and iOS sessions

Use this reference for Kotlin/Java Android projects and Swift/Objective-C iOS projects that do not use Expo or React Native.

## Start and prepare

```bash
rc start --repo OWNER/APP --ref FULL_SHA --platform android --framework native --app-id PACKAGE --project-path PATH --no-prepare --state /tmp/native-android.json
rc start --repo OWNER/APP --ref FULL_SHA --platform ios --framework native --app-id BUNDLE_ID --project-path PATH --no-prepare --state /tmp/native-ios.json
```

Inspect the Gradle modules/build variants or Xcode workspaces/schemes before preparing. Then run `node builder/.github/scripts/runner-control/prepare-native-mobile.cjs` in the session and wait for it. Android preparation validates and warms the committed Gradle wrapper. iOS preparation resolves SwiftPM/CocoaPods dependencies when their project files are present.

## Runner selection

Use `--runner-os LABEL` on `start` when a project needs a different installed toolchain. Defaults remain `macos-26` for iOS and `ubuntu-latest` for Android. For Duo tests:

```bash
rc start --repo OWNER/APP --ref FULL_SHA --platform ios --framework native --app-id BUNDLE_ID --project-path native-ios --runner-os xcode-27 --no-prepare --state /tmp/native-duo.json
```

Before preparing or compiling, inspect `xcodebuild -version`, `xcodebuild -showsdks`, and the available simulator runtimes/device types. The boot helper selects the newest available iPhone runtime whose major/minor version does not exceed the selected Xcode Simulator SDK, including model-specific runtimes. It fails explicitly if none is compatible. Check its selection log; do not assume the image’s newest runtime matches its default Xcode. Duo needs Xcode/iOS SDK 27.1 or later and an actual Duo simulator. Capture the outer and inner displays using the installed simulator tools; inspect their help for supported pose/display controls. A resized iPhone screenshot does not prove Duo support. If the selected image lacks the required tools, retain preflight evidence and report the unmet requirement. Switching images requires a new worker; reuse the existing worker for ordinary source/build/test repairs.

## Android

Use the repository's Gradle wrapper and actual variant. Build a debug/emulator APK, run JVM tests and any requested instrumentation tests on the already-booted API 35 x86_64 emulator. Install with `adb install -r`, launch the real package/activity, then use Espresso/UIAutomator, the project's harness or Maestro for meaningful assertions. Capture logcat and screenshots under `results/`.

Do not replace the committed wrapper or change production signing. Limit native architectures only in an explicit runner-only optimization patch when compatible with the project.

## iOS

Resolve the workspace and shared scheme before invoking `xcodebuild`. Build and test against the simulator ID in `$SESSION_STATE_DIR/simulator-id`, normally with `CODE_SIGNING_ALLOWED=NO`. Use XCTest/XCUITest or the existing harness; install and launch the simulator `.app` only when the requested flow needs it. Save result bundles, logs and screenshots under `results/`.

Simulator testing does not validate device signing, entitlements, push delivery or App Store packaging. Do not fetch signing certificates for a test session.

Native mobile sessions do not support EAS or the session Loadly release command. Package/sign/publish through a dedicated authorized build workflow.
