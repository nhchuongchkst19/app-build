# Native repository-script workflows

`native-ios.yml` (macos-26 by default, or xcode-27 through `runner_os`) and `native-android.yml` (ubuntu-latest) are manual-only
coordinators. They preserve existing repository access permissions and do not add a
shared access-key input. Trusted repo code can read decrypted credentials.

## Inputs

Five shared input names, plus the optional iOS-only `runner_os`; repo/app_ref/build_script_path required, Vault URL/token optional together for unsigned builds:

- `runner_os` (iOS only): `macos-26` (default) or `xcode-27`. Choose `xcode-27` for iOS 27 SDKs and verify the built SDK before submitting a Duo release.
- `repo`: full owner/repository.
- `app_ref`: immutable 40-character source commit SHA.
- `vault_url`: temporary HTTPS URL under trycloudflare.com, run.pinggy-free.link or free.pinggy.net. Omit both URL and token for unsigned builds. Vault selects a healthy origin before dispatch. The receiver uses separate session-scoped proofs for Pinggy download and close. Each dispatch needs a new session.
- `vault_token`: temporary download token; omit with URL for unsigned builds.
- `build_script_path`: Bash file relative to the application repo root. Absolute
  paths, traversal and symlinks escaping the checkout are rejected. This is a file
  path, not shell command text. The coordinator runs `bash -- <resolved file>` from
  the app repo root; no executable bit is necessary.

There are no version/build number, artifact mode, Vault version/profile/protocol,
Fastlane or store inputs. The selected script owns build, signing, validation,
upload, store destination, release/review policy, and version reading from source.
It returns a nonzero exit code on failure; no automatic submit retry/fallback occurs.

## Repository identity

Commit `.app-signing.json` in the application repo to bind credentials to the app
without extra workflow inputs:

```json
{
  "ios": { "appIdentifier": "com.example.app" },
  "android": { "appIdentifier": "com.example.app" }
}
```

Only the platform being run is required. This file contains no secrets. Before
handing credentials to the script, the receiver checks this ID and workflow platform
against the authenticated encrypted package. Missing/mismatching identity fails closed.

## Lifecycle

1. Validate inputs, set up Node 24.
2. Download and save the complete encrypted bundle using the temporary token plus
   `VAULT_ACCESS_TOKEN` header secret. POST `/close` with both tokens; server replies
   before stopping the tunnel. No second download is needed for submit.
3. Checkout the pinned source; validate script path.
4. Prepare the base toolchain: installed Xcode on iOS; Temurin Java 17 on Android.
   Ruby 3.3/Bundler, Node 24 and Bash are available. Additional project-specific tools/dependencies
   are the script's responsibility; they are not globally inferred or installed.
5. Decrypt signing and optional submit data using step-scoped
   `VAULT_DECRYPT_PRIVATE_KEY`; check identity and publish `CREDENTIALS_DIR`.
6. Run the selected repo script, which handles build and optional submit itself.
7. Always delete decrypted/encrypted credentials, application checkout and managed
   temporary build directory. Script exit failures and cleanup failures fail the job.

The coordinator has no separate artifact-upload or store-submit step, and does not
force TestFlight/internal draft/no-review on all apps. Those restrictions were only
for the earlier 2 Camera smoke test.

## Credentials contract (schemaVersion 1)

`CREDENTIALS_DIR` is an absolute path in runner temp. Directories are 0700 and files
0600. All manifest file paths are relative to that directory.

```json
{
  "schemaVersion": 1,
  "appIdentifier": "com.example.app",
  "platform": "android",
  "profile": "production",
  "version": "<immutable internal signing version>",
  "signing": {
    "credentials": "signing/credentials.json",
    "files": [
      { "role": "keystore", "path": "signing/files/00.p12", "size": 123, "sha256": "..." }
    ]
  },
  "submit": { "credentials": "submit/credentials.json", "kind": "google" }
}
```

`submit` and its directory are absent when the session does not include submit data.
Signing roles: iOS `certificate` (P12), `profile` (mobileprovision); Android `keystore`.
Signing credentials JSON: iOS `{ "password": "..." }`; Android
`{ "storePassword": "...", "keyPassword": "...", "keyAlias": "..." }`.
Apple submit JSON uses `keyId`, optional `issuerId`, `key` (PEM); Google uses
service-account JSON. Scripts must validate their output app/version/signer before
submitting. They must not print/copy credentials to logs, artifacts or external storage.

`BUILD_WORK_DIR` is a managed temporary directory for generated files, keychains,
build output and dependency caches. `GRADLE_USER_HOME` points inside it. Use this
directory for scratch data. Scripts must remove/revert OS state they create (for
example imported provisioning profiles/keychain search lists) with their own traps;
the coordinator cannot infer arbitrary external side effects. Cleanup removes
managed files even when the script fails, but process termination/host loss cannot
provide an absolute cleanup guarantee. These jobs use disposable GitHub-hosted runners.

## Vault and dispatch

Open the latest signing version for the desired identity; selection freezes at
session start. Historical versions remain in storage for recovery.

```sh
./signvault serve --app com.example.app --platform android --profile production \
  --session-file /tmp/native-session.json --with-submit
```

Omit `--with-submit` for signing only. Default TTL is 15 minutes, up to three
interrupted transfers; use `--ttl`, `--attempts`, `--grace` to override. The server
waits for an authenticated close after a completed download; TTL remains a fallback
if runner dies. Grace defaults to five seconds after the close response. An old
receiver that does not POST `/close` leaves the session waiting until TTL.

Create inputs JSON with repo, app_ref and build_script_path; iOS may also include runner_os. The dispatch helper
reads the private session file and sends the shared inputs plus the optional iOS runner selection to `gh` over stdin:

```sh
node tools/native-build/dispatch.mjs android /tmp/native-session.json /tmp/inputs.json
```

Publishing the changed workflow to the builder default branch is required before
using this new dispatch contract. This implementation has been validated locally; the new script-based flow has not
yet been run on real GitHub runners. Earlier native helpers remain for historical tests; the
new workflows do not call their build/submit logic.

## Maintenance

From app-signing-vault, regenerate the bundled receiver and source provenance:

```sh
node scripts/bundle-runner.mjs /home/Projects/tools/app-build/.github/scripts/native-build
pnpm test
```

Run `python3 -m unittest discover -s .github/scripts/native-build/tests` and actionlint
for both native workflows. Never test changes with production submit by default.

## Native skill automation update

URL/token may both be blank for simulator/debug/other builds needing no Vault. Partial
pairs fail validation; no CREDENTIALS_DIR is exposed in unsigned mode, no identity config
is required for decryption when it is skipped. LOADLYIO_TOKEN is scoped only to the repo
script step. Ruby3.3/Bundler prepares the base environment for Fastlane templates.
No workflow submit/upload step was added.

The local skill `/root/.codex/skills/github-build-app-native` includes a one-command
Python helper (`scripts/build-native.py`), read-only `--check` mode, templates under
`assets/native-ci`, and detailed adoption instructions in `references/automation.md`.
The helper checks remote workflow capability before unsigned dispatch; use a builder
ref containing this automation update. Templates need app-specific config and
project dependency setup. No store/Loadly upload was run to validate this update.
