# Build, launch and test on each runner

Commands use the local `rc` wrapper defined in SKILL.md. Remote workspace root contains `app/`, `builder/` and `results/`. Read optimize-for-tests.md and prepare the runner copy before compiling. Substitute actual schemes, identifiers, flow paths and state paths. Match the target package manager; pnpm examples apply only to a pnpm target.

## Android: development client and Metro

If the runner-only test build script was added, use it; otherwise the standard native Debug command is:

```bash
rc exec --state /tmp/app-android-session.json --cwd app/android --background --timeout 1800000 -- './gradlew :app:assembleDebug --build-cache --max-workers=2 -PreactNativeArchitectures=x86_64'
rc wait BUILD_PROCESS_ID --state /tmp/app-android-session.json
rc exec --state /tmp/app-android-session.json -- 'adb install -r app/android/app/build/outputs/apk/debug/app-debug.apk && adb reverse tcp:8081 tcp:8081'
rc exec --state /tmp/app-android-session.json --cwd app --background --timeout 0 --env '{"CI":"false"}' -- 'pnpm exec expo start --dev-client --host lan'
```

Keep the Metro process ID. Override `CI` specifically for Metro: workflow CI mode otherwise disables watch/reload behavior. `--host lan` avoids an IPv6-only localhost binding while adb reverse uses IPv4; the control tunnel exposes only the worker, not Metro.

Check readiness before launching, then use the app's actual registered development-client scheme:

```bash
rc exec --state /tmp/app-android-session.json --timeout 120000 -- 'for i in {1..60}; do if curl --max-time 2 -fsS http://127.0.0.1:8081/status; then exit 0; fi; sleep 1; done; exit 1'
rc exec --state /tmp/app-android-session.json --env '{"APP_SCHEME":"ACTUAL_SCHEME"}' -- 'adb shell am start -W -a android.intent.action.VIEW -d "$APP_SCHEME://expo-development-client/?url=http%3A%2F%2F127.0.0.1%3A8081" "$APP_ID"'
```

Get the scheme from app/native configuration rather than copying another app's slug. A successful Android intent is not proof that the JS app loaded; verify the expected screen and Metro/logcat output.

## iOS: Debug simulator build

The workflow boots an available simulator and records its UDID at `$SESSION_STATE_DIR/simulator-id`. Native preparation does not install iOS Pods automatically in the existing prepare helper. Use `bundle install` / `bundle exec pod install --project-directory=ios` when the app has a Gemfile, otherwise `pod install --project-directory=ios`, from `app/`.

Inspect workspaces and shared app schemes (`xcodebuild -list -json` with the resolved workspace). Build the app scheme, not a test-runner scheme:

```bash
rc exec --state /tmp/app-ios-session.json --cwd app --background --timeout 1800000 --env '{"IOS_WORKSPACE":"ios/ACTUAL.xcworkspace","IOS_SCHEME":"ACTUAL_APP_SCHEME"}' -- 'sim=$(cat "$SESSION_STATE_DIR/simulator-id"); xcodebuild -workspace "$IOS_WORKSPACE" -scheme "$IOS_SCHEME" -configuration Debug -sdk iphonesimulator -destination "id=$sim" -derivedDataPath .runner-derived CODE_SIGNING_ALLOWED=NO ONLY_ACTIVE_ARCH=YES build'
rc wait BUILD_PROCESS_ID --state /tmp/app-ios-session.json
```

Resolve the main `.app` inside `.runner-derived/Build/Products/Debug-iphonesimulator`; reject an ambiguous/test-runner selection. Install it with `xcrun simctl install "$sim" "MAIN_APP_PATH"`. A simulator `.app` is not a signed device IPA.

For an app that already has expo-dev-client, start Metro as in Android (`CI=false`, `--host lan`, background, timeout 0), then open the actual dev-client scheme using `xcrun simctl openurl "$sim" "SCHEME://expo-development-client/?url=http%3A%2F%2F127.0.0.1%3A8081"`. No adb reverse is needed: the simulator shares the runner's network. Inspect logs and run real assertions; this platform was not exercised in the initial Android experiment.

## Metro dev debugging loop on the runner

Metro is a runner-side development service for both testing and debugging, not a process the agent must host on its local machine. Keep its process alive while iterating on the runner's source. Use the background command above (`CI=false`, `--host lan`, timeout 0) and retain the returned process ID:

```bash
rc logs METRO_PROCESS_ID --state SESSION_FILE
rc rpc exec.get '{"processId":"METRO_PROCESS_ID"}' --state SESSION_FILE
```

After a compatible JS/TS edit, use the app/dev-client's supported reload or relaunch mechanism and verify the changed behavior. Fast Refresh can help during debugging; automated flows should start from a deliberate, reproducible app state. Combine Metro output with Android logcat or iOS runtime logs, UI interaction and inspected screenshots to diagnose failures. Rebuild when native code, native dependencies or runtime compatibility changes; restart Metro when its own configuration requires it. Keep the Metro port inside the runner and use the authenticated control channel to inspect/control it. Finish the session to stop Metro together with the other worker processes.

## Bundled builds when appropriate

If the app does not support a development-client loop or a bundled behavior check is requested, the existing helper embeds JS:

```bash
rc exec --state SESSION_FILE --background --timeout 1800000 -- 'mkdir -p binary results; node builder/.github/scripts/expo-e2e/build.cjs'
```

It uses session `PLATFORM`/`APP_ID`, optionally `IOS_SCHEME` supplied via `--env`, and outputs `binary/app.apk` or `binary/app.tar.gz` plus a manifest. Android uses an x86_64 release APK; iOS builds a Release simulator app. These are test binaries, not Loadly/store artifacts. Install/extract on the already booted device and avoid the legacy test helper's lifecycle teardown if the session should continue.

## Automated tests, evidence and iterations

Reuse the app's existing flows where possible. Upload runner-only flows/patches as needed; keep test output under `results/`:

```bash
rc upload /tmp/smoke.yaml results/smoke.yaml --state /tmp/app-android-session.json
rc exec --state /tmp/app-android-session.json --timeout 300000 -- 'maestro test --format junit --output results/junit.xml --test-output-dir results/maestro --debug-output results/maestro results/smoke.yaml'
# iOS: select the simulator explicitly if needed.
rc exec --state /tmp/app-ios-session.json --timeout 300000 -- 'sim=$(cat "$SESSION_STATE_DIR/simulator-id"); maestro --device "$sim" test --format junit --output results/junit.xml --test-output-dir results/maestro --debug-output results/maestro results/smoke.yaml'
```

Maestro can discover text before navigation/React Native animations finish. Wait for transitions and state-update feedback before tapping the next screen or taking screenshots; inspect the images instead of trusting file names. Dismiss development onboarding/menu overlays, and disable a floating Tools button if it covers app controls. For OS clipboard verification, paste through the native Paste menu into an input; Maestro `pasteText` uses its internal clipboard, not Android/iOS's real clipboard. Avoid asserting only on short-lived toasts if the tap's settle wait outlasts them. Do not send an extra Back/hideKeyboard after closing an input that already dismissed the keyboard.

Collect a screenshot/logs independently when a test fails:

```bash
rc exec --state /tmp/app-android-session.json -- 'mkdir -p results; adb exec-out screencap -p > results/screen.png; adb logcat -d -t 2000 > results/logcat.txt'
rc exec --state /tmp/app-ios-session.json -- 'sim=$(cat "$SESSION_STATE_DIR/simulator-id"); mkdir -p results; xcrun simctl io "$sim" screenshot results/screen.png'
rc download results/screen.png /tmp/app-screen.png --state SESSION_FILE
```

Inspect downloaded screenshots. Fix the actual cause, apply the patch to the runner, reload/relaunch or incrementally rebuild as appropriate, and rerun affected assertions on the same runner. Preserve the state needed for test reproducibility; do not weaken an assertion simply to obtain a pass.
