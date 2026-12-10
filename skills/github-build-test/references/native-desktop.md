# Native Windows and macOS sessions

Use this reference for WinUI 3/.NET/MSBuild/CMake Windows apps and Xcode/SwiftPM/CMake macOS apps. The workflow provides a persistent native OS runner; use the project's actual build and test harness.

## Start and prepare

```bash
rc start --repo OWNER/APP --ref FULL_SHA --platform windows --framework native --toolchain winui3 --project-path PATH --no-prepare --state /tmp/native-windows.json
rc start --repo OWNER/APP --ref FULL_SHA --platform macos --framework native --toolchain swiftpm --project-path PATH --no-prepare --state /tmp/native-macos.json
```

Supported toolchain selectors are `auto`, `winui3`, `dotnet`, `msbuild`, `xcode`, `swiftpm` and `cmake`. Inspect multi-solution repositories before trusting `auto`. Run `node builder/.github/scripts/runner-control/prepare-native-desktop.cjs` after any runner-only optimization edits and wait for it.

## WinUI 3 and Windows

The Windows runner exposes .NET 8 and MSBuild. For WinUI 3, restore and build the selected `.sln`/project with the repository's configuration and platform. Prefer an unpackaged Debug x64 build for agent UI testing so production certificates are not required. Run unit/integration tests with the project's `dotnet test`, VSTest or CTest commands.

Use the project's Appium Windows Driver, FlaUI, WinApp UI tooling or other existing UI harness for real window assertions. A successful MSBuild, process start or screenshot alone is not a UI test. Record automation IDs/accessible state and save reports/screenshots under `results/`. Packaged MSIX signing belongs to an authorized release workflow; never introduce a production certificate merely to make an agent test run.

## macOS

Use the actual Xcode workspace/scheme or Swift package. Run XCTest/XCUITest with `xcodebuild test`, `swift test`, or CTest as appropriate. For an app bundle, build unsigned for the local runner where possible and launch only when needed for UI assertions. Record result bundles, console logs and screenshots under `results/`.

Do not claim native UI coverage from library/unit tests. If the project has no compatible UI harness on the hosted runner, report that gap explicitly instead of substituting a launch-only check.

Native desktop sessions cannot queue Loadly releases. Signing, notarization, MSIX packaging and distribution require separate explicit authorization and workflows.
