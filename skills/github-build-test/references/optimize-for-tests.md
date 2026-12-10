# Optimize the runner checkout before the first test build

The user wants the agent to proactively edit the app's runner checkout to make builds for automated testing faster. Prefer a small, relevant test-only build/config patch before compiling. Preserve the behavior being tested; do not remove features or replace real integrations merely to get green results. If the existing project is already configured appropriately, explain that instead of manufacturing a change.

## Stage the changes without a preparation race

Start with `--no-prepare`. Inspect the actual `app/` checkout, its package manager, native folders, app config and tests before selecting edits. `exec`, `fs.read/write/patch` and uploaded patches work before installing app dependencies.

Apply source-level build/test configuration first. Then prepare dependencies/native projects explicitly:

```bash
rc exec --state /tmp/app-android-session.json --background --timeout 1200000 -- 'node builder/.github/scripts/runner-control/prepare-app.cjs'
rc wait PREPARATION_PROCESS_ID --state /tmp/app-android-session.json
```

The helper uses `PLATFORM` from the session; the same command works in an iOS session with its own state file. Inspect its exit code/logs before continuing. If a resumed session was started with automatic preparation enabled, wait for that process before editing generated native files. Do not run two prebuild/install operations concurrently.

## Choose edits that reduce build work

For a standard Android Expo app, a runner-only package script can make the test build explicit without changing runtime behavior:

```bash
rc exec --state /tmp/app-android-session.json --cwd app -- 'node <<'"'"'NODE'"'"'
const fs = require("node:fs");
const pkg = JSON.parse(fs.readFileSync("package.json", "utf8"));
pkg.scripts ??= {};
if (pkg.scripts["test:runner:android"]) throw Error("Inspect the existing test:runner:android script before replacing it");
pkg.scripts["test:runner:android"] = "cd android && ./gradlew :app:assembleDebug --build-cache --max-workers=2 -PreactNativeArchitectures=x86_64";
fs.writeFileSync("package.json", JSON.stringify(pkg, null, 2) + "\n");
NODE'
# For a pnpm target app, after preparation:
rc exec --state /tmp/app-android-session.json --cwd app --background --timeout 1800000 -- 'pnpm run test:runner:android'
```

Adapt the command for the app's variants/flavors and lockfile. Uploading a patch is preferable to rewriting scripts if the project already has its own build conventions.

Other relevant optimizations, selected after inspecting the app:

- **Debug + Metro for JS iteration.** If the app already supports a development client, build it once and keep Metro running. JS/TS edits then reload without native compilation. Avoid adding native dependencies simply to fit this recipe; use the app's existing debug setup or a bundled test build when appropriate.
- **Compile the tested architecture only.** The current Android runner uses an x86_64 emulator; `-PreactNativeArchitectures=x86_64` avoids packaging all RN ABIs. For native projects that require a persistent property, make a scoped edit to the generated Android build configuration rather than changing unrelated production profiles. Some Expo/native modules may still compile additional ABIs; inspect the installed module's supported configuration instead of assuming the flag covers every module. On iOS Debug simulator builds, use the active simulator destination and `ONLY_ACTIVE_ARCH=YES` when compatible with the project.
- **Keep caches and daemons.** Preserve Android `.gradle`, build outputs, node_modules native outputs, iOS Pods and DerivedData across iterations. Enable supported build caching in the runner copy when absent. Do not copy a production `org.gradle.daemon=false` setting into a fast iterative build without a reason. Budget workers/JVM memory against actual runner/emulator memory; more parallelism can make builds slower or cause ANRs.
- **Avoid needless native regeneration.** First preparation generates missing native folders. Subsequent compatible config/resource edits can preserve the native tree. Inspect `expo prebuild --help`; SDK 57 uses `--no-clean` for this, while other SDKs may differ. Native dependency/plugin changes can require a clean regeneration, so do not force reuse of incompatible outputs.
- **Keep the tested source deterministic.** Prefer existing test/environment flags to control unrelated startup side effects. Any runner-only app-config/code change must be explicit about its impact on coverage. Do not disable auth, ads, Firebase, subscriptions, permissions, network checks or update behavior when those are being tested. Do not silently bypass type/version/dependency checks or substitute mocks for integration tests.
- **Tune test setup, not the product.** Keep the emulator booted and test only the required flows after a fix. A development overlay can be dismissed/disabled through its UI. Lowering emulator resolution can reduce load for functional smoke tests, but changes the tested layout; preserve the requested dimensions for visual/responsive checks.

## Record and separate the optimization patch

Store a distinct, scoped optimization diff under remote `results/runner-optimization.patch` and record the tested SHA plus that patch. Keep actual app fixes separately so they can be saved to the user's checkout when requested. Save any relevant native-file diffs explicitly if those files are ignored by git. Do not push test-only optimization changes to the app repository unless the user asks.

Measure the initial build and a relevant rebuild using runner-side timing. Report actual measurements; a previous Android experiment observed 13m56s initially and 19.34s for a compatible rename plus `prebuild --no-clean` and rebuild, not a guarantee for other apps or iOS.

Before an authorized Loadly/device release, reverse or adapt test-only ABI restrictions, mocks, stripped plugins and environment overrides while retaining legitimate app fixes. The release helper does not automatically remove them; an x86_64-only APK is rejected. Do not reset the whole checkout and accidentally discard fixes. Record what source/config will actually be published.
