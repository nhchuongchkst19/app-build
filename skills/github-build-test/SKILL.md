---
name: github-build-test
description: Build and automatically test Expo/React Native or native Android/iOS apps, plus Electron, Tauri, WinUI 3 and native macOS apps, on persistent GitHub Actions runners with iterative fixes and retests. Use only when automated testing is in scope; route build-only and publishing-only work to dedicated workflows.
---

# GitHub Build & Test

## Choose the workflow first

**This skill is for building an app to run automated tests.**

| User's task | Workflow |
| --- | --- |
| Build + automated mobile UI/E2E test; inspect failures, fix and retest | `expo-agent-session.yml`, this skill |
| Build + automated native Android/iOS test | `native-mobile-agent-session.yml`, this skill |
| Build + automated Electron/Tauri test on Windows/macOS | `desktop-agent-session.yml`, this skill |
| Build + automated native Windows/macOS test | `native-desktop-agent-session.yml`, this skill |
| Mobile build only, manual install, Loadly or store submission | `build.yml`, existing `github-build-app` workflow |
| Electron/Tauri package build only | `electron.yml` or `tauri.yml` |
| Publish to Loadly after an authorized mobile test session | Optional `loadly` command in that mobile session |

A development profile alone does not imply automated testing. Do not create an interactive runner for a build-only request. Mobile production/Loadly-only work is documented in the existing `github-build-app` skill; desktop package-only work uses `electron.yml` or `tauri.yml`. Preserve the user's repo, ref, profile/platform/framework and artifact choices when routing.

## Installed implementation

- Builder repository: `nhchuongchkst19/app-build`.
- Local checkout: `/home/Projects/tools/app-build`; override with `APP_BUILD_DIR` if necessary.
- Workflows: `expo-agent-session.yml` for Expo/React Native, `native-mobile-agent-session.yml` for native Android/iOS, `desktop-agent-session.yml` for Electron/Tauri, and `native-desktop-agent-session.yml` for native Windows/macOS on builder `main` unless another ref is requested.
- CLI: `tools/runner-control/src/cli.mjs`.
- Convenience wrapper bundled here: `scripts/runnerctl.sh`.
- Maintained details: `/home/Projects/tools/app-build/docs/RUNNER-CONTROL.md` and `docs/RUNNER-CONTROL-EXPERIMENT.md`. Inspect the current CLI/workflow before assuming a capability or flag that may have changed.

One runner holds source, build outputs, test processes and evidence for the entire session. Android uses Ubuntu with an emulator; iOS uses macOS with a simulator; desktop uses a native Windows or macOS runner without a mobile device. Use separate state files for simultaneous platforms and preserve each run/process ID. GitHub concurrency limits may queue jobs. Android has a completed real-app experiment; verify iOS and each requested desktop framework/project on its actual runner.

## Preflight

1. Inspect the target app's `AGENTS.md`, git remote, working-tree changes, committed ref, package manager, framework/version, identifiers/project path and existing test flows. Follow its version-specific documentation. Resolve the owner's repo slug from git rather than assuming the builder owner.
2. Reuse a clean/current builder checkout. If missing, clone `https://github.com/nhchuongchkst19/app-build.git` into the expected directory; preserve existing branches and edits. Do not update or push the builder merely to run app tests.
3. Use Node 24 and authenticated `gh`. If control CLI dependencies are missing, run from `tools/runner-control`: `pnpm install --frozen-lockfile --ignore-scripts`. The local CLI needs no native PTY compilation; PTY executes on the GitHub runner. Do not install system packages on this host for the session.
4. Obtain the existing builder KEY via `RUNNER_KEY`, `--key-file`, `RUNNER_KEY_FILE`, or the private local file `~/.config/app-build/runner-key`. The wrapper checks local credential availability before dispatch. Do not put a key/token in workflow inputs, URLs, source, skill text or logs. GitHub Secrets cannot return the plaintext KEY. On this machine, the existing authorized build-key configuration is also documented in `/root/.codex/skills/github-build-app/SKILL.md`; if needed, read that configuration and transfer only the key value into an environment variable or a private temporary key file without printing it. Do not pass the Markdown document itself as a key file. If no authorized credential is available, resolve that before launching a runner.
5. Prefer an immutable app SHA. Workflow checkout does not include local uncommitted/untracked changes. If those changes are part of the requested test, transfer a scoped patch/files after checkout and record that the tested source is SHA plus patch. Do not commit local files merely to get them onto a runner.

For commands below define a local convenience function; `rc` always targets this skill's wrapper:

```bash
rc() { /root/.codex/skills/github-build-test/scripts/runnerctl.sh "$@"; }
```

## Open only the required sessions

Choose a unique state path for each session; substitute the actual app owner/repo, SHA and application identifier. Do not use the default shared `current.json` for multiple sessions.

```bash
rc start --repo OWNER/APP --ref FULL_SHA --platform android --app-id ANDROID_PACKAGE --no-prepare --state /tmp/app-android-session.json
# Only when iOS automated tests are also requested:
rc start --repo OWNER/APP --ref FULL_SHA --platform ios --app-id IOS_BUNDLE_ID --no-prepare --state /tmp/app-ios-session.json
# Native mobile:
rc start --repo OWNER/APP --ref FULL_SHA --platform android --framework native --app-id ANDROID_PACKAGE --no-prepare --state /tmp/native-android.json
# Desktop uses its native OS runner and framework adapter:
rc start --repo OWNER/APP --ref FULL_SHA --platform windows --framework electron --no-prepare --state /tmp/app-windows-session.json
rc start --repo OWNER/APP --ref FULL_SHA --platform macos --framework tauri --project-path desktop --no-prepare --state /tmp/app-macos-session.json
# Native desktop:
rc start --repo OWNER/APP --ref FULL_SHA --platform windows --framework native --toolchain winui3 --no-prepare --state /tmp/native-windows.json
rc status --state /tmp/app-android-session.json
```

`start` calls `gh workflow run`, prints the run URL, discovers its per-session Quick Tunnel endpoint from an artifact, and saves non-secret metadata. It does not mean the app is built. This skill starts with `--no-prepare` so automatic preparation cannot race the planned test-optimization edits. Do not dispatch a second job just because preparation/build/test fails.

Useful shared overrides: `--runner-os LABEL`, `--max-minutes 120` (5..330), `--idle-minutes 15` (1..60), `--no-prepare`, `--project-path PATH`, `--builder OWNER/BUILDER`, `--workflow-ref REF`. Mobile uses `--framework expo|native`; desktop uses `--framework electron|tauri|native`; native desktop also accepts `--toolchain`. Expo sessions accept `--api-level` and `--profile`. Recover a queued run with `refresh` rather than dispatching a duplicate.

## Optimize and prepare before the first build/test

For Expo/React Native read [references/optimize-for-tests.md](references/optimize-for-tests.md) and [references/platforms.md](references/platforms.md). For Electron/Tauri read [references/desktop.md](references/desktop.md). For native mobile read [references/native-mobile.md](references/native-mobile.md); for native desktop read [references/native-desktop.md](references/native-desktop.md). Inspect and edit the **app checkout on the runner** before compiling. Preserve features under test and keep test-only optimization separate from actual fixes.

After source-level edits, explicitly run the relevant helper through `exec --background --timeout 1200000`, then wait: `prepare-app.cjs`, `prepare-desktop.cjs`, `prepare-native-mobile.cjs`, or `prepare-native-desktop.cjs`. If an existing session is already preparing, wait before modifying the same files.

Record the tested SHA and runner-only optimization patch. For mobile, restore/adapt test-only configuration before an authorized device/Loadly release, keeping legitimate fixes. An emulator ABI restriction must not leak into a device build.

## Choose a runner image when needed

`start --runner-os LABEL` selects the GitHub-hosted OS/toolchain image for Expo, native mobile and desktop tests. Omit it to retain each workflow's default. Android accepts `ubuntu-*`, Windows accepts `windows-*`, and iOS/macOS accept `macos-*` or `xcode-*` single labels. The CLI validates platform compatibility; verify the actual SDK and simulator on the runner before claiming device support. This option does not select an emulator API level or simulator OS.

For iPhone Duo, select an image with Xcode/iOS SDK 27.1 or later (for example `--runner-os xcode-27`), then inspect the available Duo device and display controls. See [references/native-mobile.md](references/native-mobile.md). The selected builder workflow ref must include the `runner_os` input; an OS override does not authorize changing workflows or publishing the app.

## Work in the same runner

Read the platform reference selected above. Use the app's actual scripts, schemes, variants, toolchain and test harness.

**For mobile, Metro can run directly inside the GitHub runner for automated testing and debugging.** Keep a compatible development build installed and run Metro beside the emulator/simulator. The agent can edit the runner checkout, observe Metro/runtime logs, reload or relaunch the app, interact with its UI, capture screenshots and rerun assertions in the same session. Compatible JS/TS changes usually need no native rebuild; native/runtime changes still do. Run Metro in the background with `CI=false` and `--timeout 0`, retain its process ID, and read its output through `logs`. Android connects through `adb reverse tcp:8081 tcp:8081`; the iOS simulator uses the runner's local network. Metro does not need a public tunnel.

- Run commands with `rc exec --state FILE --cwd app -- 'COMMAND'`. Relative remote paths start at the workspace containing `app/` and `builder/`, not the local checkout. Each exec has its own shell; use explicit `--cwd`/`--env` or a persistent PTY for shell state.
- Use `--background` for long builds and services. Record the returned process ID; `wait`, `logs` or `rpc exec.get` follow that process without rebuilding. Default remote timeout is 600000 ms; use a suitable build timeout and `--timeout 0` for Metro. A client wait timeout is not proof the remote process stopped.
- Use `patch LOCAL_PATCH --cwd app`, `upload LOCAL REMOTE`, or RPC file operations for source/test changes. For validation-only tasks, keep exploratory app changes in the runner unless asked to save them. For a requested source fix, apply the verified fix to the user's checkout as well within the authorized scope; runner-only edits do not fix the repository.
- Keep mutations, builds and tests in order. Independent app services and log collection can run concurrently. A failed command is evidence for the next iteration, not a reason to end the session.
- On mobile, JS/TS-only fixes can reload a compatible development build through Metro. Native/config/dependency changes need the appropriate regeneration/build. Check installed Expo help before choosing prebuild flags. On desktop, follow the relaunch/rebuild boundaries in `references/desktop.md`.
- Run meaningful automated assertions for the requested features; inspect failures, platform/app logs and screenshots, repair, and rerun the affected flow. Save reports and images under remote `results/`, then download images to local `/tmp` and inspect them before claiming success. Do not equate a successful build or process launch with a passed UI test.

Control primitives remain available via `rpc`: `exec.start/list/get/write/signal/resize`, `fs.read/write/patch`, `events.since`. Example: `rc rpc exec.signal '{"processId":"PROCESS_ID","signal":"SIGINT"}' --state FILE`. Shell control is intentionally broad; use it to diagnose the actual failure rather than invent unsupported CLI commands.

## Recover transport without duplicating work

CLI retries preserve request IDs and can refresh tunnel metadata; `rc refresh --state FILE` obtains a replacement endpoint. Processes, files and build outputs survive socket/tunnel reconnects. Continue an existing process by ID, using the same request ID (`--id`) when retrying an uncertain mutating RPC. Reusing an ID with different parameters is rejected. Retrieve older/full output with `logs` if bounded event replay is incomplete. A replaced runner/run attempt needs a fresh session, not command replay into a different machine.

## Optional publishing, closure and privacy cleanup

Only for Expo mobile and when publishing is requested/authorized, read [references/loadly.md](references/loadly.md). Native and desktop sessions cannot publish through the session Loadly command. Build/test authorization alone does not authorize upload, notification, signing, notarization or store submission.

Before handing back, finish each session created for this task unless the user explicitly wants it kept open. Use `finish passed` for completed successful checks, or `finish failed --reason TEXT` when the session is being abandoned with unresolved failures. For mobile, if Loadly is queued, `finish passed` starts its separate post-session build/upload on the same runner; continue monitoring with `gh` until release steps complete.

**An accepted finish request or a closed tunnel does not prove the GitHub runner/job ended.** Follow [references/closure.md](references/closure.md) to verify jobs and run outcome, handle inconsistent status, and cancel an unwanted session when necessary. Do not launch additional smoke sessions just to validate the framework after the requested test is finished.

**After the task finishes, clean up its GitHub run data by default.** The user authorizes collecting the minimum required evidence privately, then deleting the completed test-session workflow runs created for this task, including failed/replaced attempts, their logs and all artifacts (endpoint metadata, screenshots, source patches, binaries and release reports). Follow the scoped deletion and verification procedure in the closure reference. Honor an explicit request to retain particular data, and do not ask again for this already-authorized task-owned cleanup. Wait for authorized publishing and required downloads before deletion. Never delete workflow definitions, unrelated runs, repository code or the user's source files. Post-run deletion reduces retained exposure; it does not prevent access while artifacts are public.

Report the app source/ref plus any patches, platform/run URL, automated tests actually run, final results, inspected screenshot paths, measured build times if relevant, publishing outcome if requested, exact closure evidence, and cleanup outcome (deleted run/artifact IDs or any remaining data). Save IDs/conclusions before deleting runs; after deletion link the retained private/local evidence rather than presenting a deleted run URL as a live report. Distinguish worker/test success from the overall GitHub job/workflow conclusion; do not claim an untested platform, successful upload, or stopped runner from indirect evidence.
