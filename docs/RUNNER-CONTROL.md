# Agent-controlled runner sessions

The builder owns the worker, CLI and workflows. Target app repositories only supply source code; they do not need a workflow or control-plane dependency. A single Actions job keeps its emulator, Metro, files and build outputs while an agent iterates. Nothing submits to an app store.

## Start

Requires Node 24, pnpm 9, authenticated `gh` with Actions access to the builder repository and the existing builder `KEY` locally. The builder already needs `KEY`, `GH_TOKEN` (target checkout access) and `USER` (default target owner) as repository secrets. Do not add the root key or session token to workflow inputs, CLI arguments, Git or endpoint artifacts.

```bash
cd /home/Projects/app-build/tools/runner-control
pnpm install --frozen-lockfile
# Provide RUNNER_KEY through your agent's secret environment, or --key-file /private/path.
node src/cli.mjs start --repo hoangdaicntt/temp-mail-otp --ref FULL_COMMIT_SHA --app-id com.otpinbox.app --state /tmp/otp-session.json
node src/cli.mjs status --state /tmp/otp-session.json
```

Native PTY requires a compiler/make/Python on supported Unix systems; GitHub Ubuntu/macOS images have them. On a thin CLI-only host, `pnpm install --frozen-lockfile --ignore-scripts` suffices for the CLI (PTY executes remotely). Use Docker for local PTY build/tests if host software changes are not authorized.

`start` dispatches the matching Expo, native-mobile, Electron/Tauri or native-desktop agent-session workflow using `gh`, identifies the run by its UUID, then downloads its non-secret endpoint artifact while the job is still running. A state file stores only endpoint metadata; use different `--state` files for simultaneous sessions. `--builder OWNER/REPO` and `--workflow-ref REF` select a different builder. Session dispatch requires normal GitHub authorization. The public tunnel requires a derived session credential.

Start options: `--runner-os LABEL`, `--platform android|ios`, `--profile development|release`, `--no-prepare`, `--max-minutes 120` (5..330), `--idle-minutes 15` (1..60), `--api-level 35`. Both platforms boot a device. App dependency installation/prebuild is a normal recoverable worker command, visible in `status`; wait for it before building. Preparation failure leaves the session open for repair. iOS is implemented but must be tested separately on a macOS runner.

`--runner-os` optionally overrides the GitHub-hosted runner for all four test workflows. Omit it to keep the existing defaults: Android `ubuntu-latest`, iOS `xcode-27`, Windows `windows-latest`, macOS desktop `macos-latest`. Use a compatible single label: `ubuntu-*` for Android, `windows-*` for Windows, and `macos-*` or `xcode-*` for iOS/macOS. The CLI rejects mismatched families before dispatch. Examples include `ubuntu-24.04`, `windows-2025`, `macos-26`, and `xcode-27`; label availability and installed SDKs must be verified on the selected runner. This selects the host image, not the Android API level or iOS simulator runtime. Existing callers omit the new workflow input, preserving compatibility with older workflow refs.

```bash
node src/cli.mjs start --repo OWNER/APP --ref FULL_COMMIT_SHA --platform ios --framework native --project-path native-ios --runner-os xcode-27 --no-prepare --state /tmp/native-ios-duo.json
```

Desktop options: `--platform windows|macos`, `--framework electron|tauri`, and optional `--project-path PATH`. Desktop sessions install locked JavaScript dependencies and fetch locked Tauri Rust dependencies, but leave build and test commands to the agent so the target repository's scripts remain authoritative. Windows commands run in PowerShell; macOS commands run in Bash. No Expo/EAS, mobile device, signing credential, Loadly action or store submission is added to a desktop session.

Native options use `--framework native`. Android/iOS dispatch `native-mobile-agent-session.yml`; Windows/macOS dispatch `native-desktop-agent-session.yml`. Native desktop accepts `--toolchain auto|winui3|dotnet|msbuild|xcode|swiftpm|cmake`. Native test sessions never fetch signing credentials and cannot queue Loadly.

```bash
node src/cli.mjs start --repo OWNER/APP --ref FULL_COMMIT_SHA --platform windows --framework electron --state /tmp/app-windows-session.json
node src/cli.mjs start --repo OWNER/APP --ref FULL_COMMIT_SHA --platform macos --framework tauri --project-path desktop --state /tmp/app-macos-session.json
node src/cli.mjs start --repo OWNER/APP --ref FULL_COMMIT_SHA --platform android --framework native --app-id com.example.app --state /tmp/native-android.json
node src/cli.mjs start --repo OWNER/APP --ref FULL_COMMIT_SHA --platform windows --framework native --toolchain winui3 --state /tmp/native-windows.json
```

## Control

```bash
node src/cli.mjs exec --cwd app -- 'git rev-parse HEAD'
node src/cli.mjs exec --background --cwd app --timeout 0 --env '{"CI":"false"}' -- 'pnpm exec expo start --dev-client --host lan'
node src/cli.mjs rpc exec.list
node src/cli.mjs wait PROCESS_UUID
node src/cli.mjs logs PROCESS_UUID
node src/cli.mjs exec --pty --background -- 'bash --noprofile --norc'
node src/cli.mjs rpc exec.write '{"processId":"PROCESS_UUID","data":"pwd\n"}'
node src/cli.mjs rpc exec.resize '{"processId":"PROCESS_UUID","cols":120,"rows":40}'
node src/cli.mjs rpc exec.signal '{"processId":"PROCESS_UUID","signal":"SIGINT"}'
node src/cli.mjs patch /tmp/fix.patch --cwd app
node src/cli.mjs upload /tmp/flow.yaml results/smoke.yaml
node src/cli.mjs download results/screen.png /tmp/screen.png
node src/cli.mjs finish passed --reason 'Smoke test passed after repair'
```

Append `--state /tmp/otp-session.json` to commands when not using the default state file. `exec` waits by default and returns the command's exit code; `--background` returns a process ID immediately. Its default remote timeout is 600000 ms; `--timeout 0` leaves a background process alive until explicitly stopped or the session ends. `--env '{"NAME":"value"}'` supplies per-command environment. `cwd` resolves relative to the Actions workspace, which contains `app/` and `builder/`. Each ordinary exec has its own shell; use explicit cwd/env or a persistent PTY for shell state.

Desktop tests should use the project's existing scripts and harness. Electron UI/E2E tests normally use Playwright's Electron support on the native runner. Tauri should use its existing WebDriver/native harness where supported; otherwise run frontend Playwright plus Rust/unit/integration checks and report that native UI interaction was not covered. Save test reports, logs and screenshots under `results/` for retrieval before session cleanup.

A failed command never ends the job. Agent mutations/builds/tests must be ordered explicitly; independent background processes may run concurrently. Reload/relaunch and reset app state before a deterministic UI flow.

Android development build example (after preparation finishes):

```bash
node src/cli.mjs exec --cwd app/android --timeout 1800000 -- './gradlew :app:assembleDebug --max-workers=2 --build-cache -PreactNativeArchitectures=x86_64'
node src/cli.mjs exec -- 'adb install -r app/android/app/build/outputs/apk/debug/app-debug.apk'
node src/cli.mjs exec -- 'adb reverse tcp:8081 tcp:8081'
node src/cli.mjs exec --background --cwd app --timeout 0 --env '{"CI":"false"}' -- 'pnpm exec expo start --dev-client --host lan'
# Open your app's development-client deep link, then run uploaded Maestro flows.
node src/cli.mjs exec -- 'adb exec-out screencap -p > results/screen.png'
```

For Expo SDK 57, `expo prebuild` recreates native folders by default. For a compatible display-name/resource change, preserve the generated tree and build outputs with `pnpm exec expo prebuild --platform android --no-install --no-clean` before Gradle. Check the installed CLI help for other SDKs; native dependency/plugin changes may require a clean regeneration. Metro must use `CI=false` for watch/reload behavior. Using `--host lan` avoids localhost resolving to an IPv6-only listener while `adb reverse` connects over IPv4; Metro still stays inside the runner network and is not exposed by the control tunnel.

Bundled verification can use the existing Expo E2E build helper from workspace root (`mkdir -p binary; node builder/.github/scripts/expo-e2e/build.cjs`); pass a valid `APP_ID`. This produces an emulator release binary, not a store submission. The agent remains free to use other build commands.

## Optional Loadly release

This section applies only to Android/iOS sessions. Desktop sessions reject `loadly`; use the dedicated Electron or Tauri build workflow for packaged desktop artifacts.

The agent can queue one Loadly release while the session is open. The release starts on the **same runner after `finish passed`**, when the worker, Metro and emulator have stopped. It uses the same pinned `hoangdaicntt/telegram-installonair-actions` action, Loadly account ID and Telegram notification as `build.yml`. Queuing does not upload immediately; monitor the release steps using `gh` after finishing the socket session. No release runs unless explicitly queued, and failed/expired/cancelled sessions do not release.

```bash
# Build a device APK/IPA with this EAS profile, then upload and notify Telegram.
node src/cli.mjs loadly --profile development --title 'QA build'
node src/cli.mjs finish passed --reason 'Ready for Loadly'

# Alternatively, queue an existing signed device artifact without rebuilding.
node src/cli.mjs loadly --path app/release/device.apk --profile preview
node src/cli.mjs finish passed --reason 'Upload existing APK'
```

Use the session's `--state FILE` and credential options as usual. `rpc release.loadly '{"profile":"development"}'` exposes the same capability; `path` and `title` are optional. Repeating the same request ID is deduplicated; a different second release request is rejected. `status` includes the queued request. Finish source changes/builds before `finish passed`; EAS builds the final app checkout, including runner-only patches.

With no `--path`, the release runs pinned `npx --yes eas-cli@21.0.0 build --local --non-interactive` using the chosen EAS profile, existing `EXPO_TOKEN`/`GH_MODULE_TOKEN`, and the native-version/iOS-development-HTTP helpers used by `build.yml`. Configure the Android profile to produce an APK (e.g. development, or `android.buildType: apk`); production AABs and simulator archives are rejected. For iOS, use a device profile with signing credentials available to non-interactive EAS builds. This is a separate device build; simulator/emulator binaries are not automatically converted.

With `--path`, the file must already exist inside the runner workspace. Android requires a signed APK containing ARM native libraries; iOS requires an IPA whose app targets `iPhoneOS`. The existing artifact is uploaded as supplied and is not version-bumped. The x86_64-only APK from the emulator test example is rejected. Post-session validation checks the final file again before staging it for upload.

Release secrets (`LOADLYIO_TOKEN`, `TELEGRAM_TOKEN`, `TELEGRAM_TO`, plus EAS credentials when building) are scoped to the release steps and are not added to the socket worker environment. Upload failures fail the job while final evidence upload still runs. `results/loadly/artifact.json` records the binary hash; `results/loadly/release.json` records the upload action outcome and response in the final results artifact. A queued request does not imply publishing succeeded. App Store/Google Play submission is not part of this command.

This addition was implemented without running builds, tests or uploads at the user's request.

## Protocol

WebSocket `/control`, `Authorization: Bearer SESSION_TOKEN`. JSON requests `{id, method, params}`; responses `{id, result}` or `{id, error: {message}}`. Stable request IDs deduplicate side effects within a running worker; reuse with different parameters is rejected. Limits: 20000 requests and 1000 processes per session, 1 MiB RPC frames, 64 MiB output per process. These protect bounded session memory/disk, not provide a sandbox.

Methods: `session.status`, `session.finish` (`result: passed|failed`), `release.loadly` (queue one post-session release), `exec.start`, `exec.get`, `exec.list`, `exec.write` (stdin; optional eof), `exec.signal`, `exec.resize`, `fs.read` (offset/length, optional base64), `fs.write` (atomic replace), `fs.patch` (checked git patch), `events.since` (after/limit).

Events have a monotonically increasing `seq`. The worker retains the last 2000 events in memory and appends all events to disk. Replay returns `oldestSeq`, `latestSeq`, and `truncated` if older events were evicted. Full per-process log paths come from `exec.get`; use HTTP download for older output. WebSocket backpressure disconnects slow clients instead of accumulating unlimited memory. Worker and processes survive socket disconnects; they do not survive runner/worker loss.

Authenticated HTTP `GET /health`; `GET /files?path=...&offset=...&length=...` streams files; `PUT /files?path=...` atomically uploads up to 256 MiB. Larger binary downloads should use GitHub artifacts or explicit ranged requests. Paths may be absolute because shell control already permits arbitrary runner-user access.

Session token is HMAC-SHA256 of the existing KEY and a JSON tuple: `["runner-control:v1", builderRepository, sessionId, runId, runAttempt]`. The root key is removed before spawning worker commands; derived token is masked. This inherits the security/entropy of the existing KEY; session derivation does not fix a previously exposed/guessable root key. Authorized shell access is full runner-user access, including sudo on hosted images; do not treat it as isolation from secrets on the same machine.

## Lifecycle and recovery

The worker listens only on loopback. The supervisor tries a checksum-verified Cloudflare Quick Tunnel first. If download fails, it starts Pinggy directly. Checksum failures still stop setup. Before publishing a URL, it verifies a WebSocket upgrade on /control with a separate, probe-only credential. The probe has no RPC access and does not extend idle time. A 30-second startup timeout, process exit or two failed periodic checks (10-second interval) triggers a provider change.

Pinggy uses the runner’s OpenSSH client and an anonymous reverse HTTP tunnel to ap.free.pinggy.io on port 443. It forwards only the loopback worker. It offers no checkout key or SSH agent. Both services terminate TLS and must be trusted with session traffic. Never transfer signing secrets in a test session. The CLI accepts only HTTPS subdomains of trycloudflare.com, run.pinggy-free.link and free.pinggy.net. Free tunnels can expire mid-session. The worker keeps running while the supervisor changes providers.

On tunnel process exit, supervisor starts a replacement and publishes a new endpoint artifact with increasing generation. `refresh` discovers it; CLI RPC calls and long-running waits refresh it automatically on transport errors while retaining request IDs. A wait can also be restarted for the same process; file transfer can be retried. CLI refuses to replay commands into a different run attempt because that means the worker was replaced. Old process output is available through logs. No rebuild is required after a socket/tunnel reconnect.

The worker closes on `finish`, idle timeout or maximum lifetime. Protocol pings do not extend idle time; status/polling do. `finish` stops process groups, writes `result.json`, closes sockets/tunnel and determines the job exit code. Workflow finally uploads session evidence plus workspace `results/` and shuts down the emulator. GitHub force cancellation/runner loss can prevent final artifact upload; endpoint artifacts already published remain available until retention/cleanup.

References: [Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/), [Expo SDK 57](https://docs.expo.dev/versions/v57.0.0/), [ws](https://github.com/websockets/ws), [node-pty](https://github.com/microsoft/node-pty).

See [the Android experiment](RUNNER-CONTROL-EXPERIMENT.md) for verified commands, screenshots and measured rename rebuild times.
