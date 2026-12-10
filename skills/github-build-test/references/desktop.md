# Desktop build and automated test sessions

Use this reference only for `windows` or `macos` sessions. The workflow supports Electron and Tauri source repositories; it does not use Expo, EAS, mobile simulators or Maestro.

## Start the correct runner

Prefer an immutable SHA and a unique state file. `--project-path` is relative to the checked-out repository and defaults to `.`.

```bash
rc start --repo OWNER/APP --ref FULL_SHA --platform windows --framework electron --no-prepare --state /tmp/app-windows-session.json
rc start --repo OWNER/APP --ref FULL_SHA --platform macos --framework tauri --project-path desktop --no-prepare --state /tmp/app-macos-session.json
```

Windows exec commands run in PowerShell; macOS commands run in Bash. Do not send Bash syntax to a Windows session. The workspace still contains `app/`, `builder/` and `results/` on both systems.

Inspect the target's `AGENTS.md`, package manager, framework/version, project path, build scripts and existing tests before preparing. Apply any test-only optimization patch first, then run the desktop preparation helper and wait for it:

```bash
rc exec --state SESSION_FILE --background --timeout 1200000 -- 'node builder/.github/scripts/runner-control/prepare-desktop.cjs'
rc wait PREPARATION_PROCESS_ID --state SESSION_FILE
```

The helper validates Electron or Tauri, installs exactly one committed pnpm/npm/Yarn/Bun lockfile, and runs `cargo fetch` for Tauri. It does not build, package or sign the product. A preparation failure leaves the session open for inspection and repair.

## Build and test Electron

Prefer the repository's existing build and Playwright scripts. Playwright's Electron API can launch the app, inspect renderer windows, make assertions, and save screenshots without packaging first. Run the actual scripts rather than assuming names such as `test:e2e`.

Keep the first successful app/build process and its caches when iterating. JS/TS-only changes normally need only a relaunch; main-process, preload, native-module or packaging changes may require a rebuild. Save Playwright HTML/JUnit output, traces, screenshots and relevant main/renderer logs under `results/`.

If the repository has no Electron UI harness, add a runner-only minimal Playwright test only when it can exercise the requested behavior without weakening product security. Keep test-only launch flags and mocks separate from legitimate fixes. A process starting successfully is not an automated UI test; assert visible state or application behavior.

## Build and test Tauri

Use the project's Tauri CLI/version and existing scripts. Run Rust unit/integration tests and frontend tests first, then the native UI harness already used by the repository. Tauri WebDriver support and setup differ by platform/version; verify the installed project's tooling rather than inventing a generic command.

On Windows, use the project's configured WebView2/WebDriver or Playwright-compatible harness when available. On macOS, do not claim native UI automation from frontend Playwright alone: it tests the web UI but not the Tauri shell. If no supported native macOS harness exists, build and launch the app, collect logs/screenshots, run frontend and Rust tests, and report the native UI coverage gap explicitly.

Do not fetch signing certificates for automated tests. Debug/test builds should remain unsigned where the platform permits. Packaging, signing, notarization and public distribution belong to the dedicated `electron.yml` or `tauri.yml` workflow unless the user explicitly requests and authorizes those actions.

## Evidence and iteration

Use `--background` for build/dev servers and retain process IDs. Inspect failing logs and downloaded screenshots before changing the app. Keep runner-only test configuration separate from source fixes; apply verified requested fixes to the user's checkout as well.

Put reports and screenshots in remote `results/`, download the minimum useful evidence to `/tmp`, and inspect it before declaring success. Finish and clean up the session using [closure.md](closure.md). Desktop sessions cannot queue Loadly releases.
