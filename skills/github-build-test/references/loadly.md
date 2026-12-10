# Publish to Loadly after automated testing

Use this only when Loadly publishing is explicitly requested/already authorized in the active test task. If the user wants a build/upload without automated testing, route to `build.yml` with `artifact=loadlyio`; do not open an interactive test runner for it. Store submission without automated tests also uses `build.yml` with `artifact=submit`.

The session's `loadly` command queues a post-session release on the same runner. It does not upload while the socket remains open. The publishing helper reuses EAS CLI 21.0.0, existing version/iOS HTTP helpers, and the pinned Loadly + Telegram action used by `build.yml`. Existing repository secrets provide Loadly/Telegram credentials and EXPO_TOKEN/GH_MODULE_TOKEN for an EAS device build; do not expose those credentials to socket shell commands.

Before queuing, preserve app fixes and remove/adapt runner-only test optimizations that are unsuitable for devices (especially x86_64-only native configuration, test doubles and stripped integrations). The helper builds the final checkout; it does not automatically revert test patches.

```bash
# Build a physical-device APK/IPA using this EAS profile, then upload.
rc loadly --profile development --title 'QA build' --state SESSION_FILE
# Or reuse an existing signed device binary, with a path inside the runner workspace.
rc loadly --path app/release/device.apk --profile preview --state SESSION_FILE
# For iOS use an actual device IPA, not a simulator .app/tar.gz.
```

These are alternatives: one release request is allowed per session. A retry with the same `--id` is deduplicated; a different second request is rejected. EAS release profiles are distinct from session `--profile development|release`. Pick a real profile in the app's eas.json. Android must produce APK, not production AAB; iOS must produce a signed iPhoneOS IPA. Existing APKs must contain ARM libraries and pass signing verification. An emulator-only x86_64 APK is rejected.

Queue after source/config is finalized, then start publishing:

```bash
rc finish passed --reason 'Automated checks passed; Loadly release requested' --state SESSION_FILE
```

A failed/expired/cancelled session does not publish. Monitor the post-session build/upload through `gh`, including Telegram outcome, before reporting release success or cancelling a job that may still be releasing. Results artifact includes `results/loadly/artifact.json` (binary hash) and `results/loadly/release.json` (action outcome/response). Inspect response data for the real installation URL; do not invent output field names or equate queued with uploaded.

The optional Loadly addition was implemented without a real build/upload test at the user's request. Verify behavior when publishing is actually authorized; do not claim it has already been tested. The session CLI has no App Store/Google Play submit command. If requested, use the existing build.yml submission workflow within scope rather than inventing a socket submit RPC.

After publishing and job completion are verified, save the installation URL and required release evidence privately, then follow closure.md to remove this task's GitHub workflow run/logs/artifacts. This cleanup does not delete the authorized Loadly release or its Telegram notification.
