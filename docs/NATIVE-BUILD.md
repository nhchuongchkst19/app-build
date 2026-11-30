# Cập nhật Vault v2

Workflow mặc định `vault_protocol=2`, `submit_source=vault`. Chạy local
`signvault serve --version SIGNING_VERSION --session-file /tmp/session.json --with-submit`
khi artifact=submit. Build-only bỏ --with-submit. Dispatch helper tự điền protocol từ
session và từ chối submit nếu phiên không có submit payload.

Vault map shared submit credential/version theo app/platform/profile. Hai payload
signing.jwe và submit.jwe tải trong **một ZIP** ở đầu job; tunnel đóng ngay theo grace.
Chỉ mở signing trước build, cleanup-signing giữ submit ciphertext; bước unpack-submit
mở submit ngay trước Fastlane. SUBMIT_JSON cho Vault được helper tạo trong env tiến trình
submit, không qua GITHUB_ENV. Always cleanup cuối xoá cả hai. Không gọi lại máy local.

`submit_source=github-secret` giữ luồng cũ; input submit_secret chỉ dùng trong chế độ này.
Protocol1 chỉ được dùng với luồng ký legacy; Vault submit yêu cầu protocol2 và mapping.
2 Camera production iOS đã map tới apple-sp2435lm6q. Android chưa có service account/mapping;
serve --with-submit sẽ fail rõ trước khi mở tunnel. Không fallback sang secret khác.

Backup ngoài CI: Drive nguyên cấu trúc, Telegram full ZIP, không mã hoá. Điều này không
thay mã hoá JWE của luồng cấp credentials cho workflow. Các bước native build/store upload
vẫn chưa được chạy thật; chỉ tests/lint/helper và migration/backup được kiểm chứng riêng.

Các mô tả GitHub Secret submit bên dưới chỉ áp dụng khi chọn github-secret.

---

# Native iOS / Android with Signing Vault

Two independent manual workflows: `native-ios.yml` (Swift/Objective-C, macOS 26)
and `native-android.yml` (Kotlin/Java, Ubuntu). Existing `build.yml` is unchanged.
Use authenticated `gh`; only trusted maintainers should dispatch trusted immutable source SHAs.
This is a signed build/publish flow, not an automated UI test session.

## Delivery and secrets

1. Start `signvault serve` locally for **one credential version/platform**.
2. Dispatch with its temporary URL/token/version. Workflow fetches JWE before installing app dependencies.
3. The server invalidates the token after finishing the response and closes tunnel/process after 5 seconds.
4. Runner decrypts just before signing; verifies ZIP hashes and app/platform/profile/version.
5. Build validates the signed deliverable. Cleanup removes keychain/profile and credential directory before publishing.
6. Submit or retain only the intended IPA/APK/AAB and redacted receipt; final cleanup removes app checkout and temporary outputs.

Required repository secrets:

| Secret | Use |
| --- | --- |
| `GH_TOKEN` | Read the selected source repository; checkout does not persist credentials |
| `VAULT_ACCESS_TOKEN` | Fixed Bearer header, available only to encrypted download step |
| `VAULT_DECRYPT_PRIVATE_KEY` | PEM RSA private key, available only to decrypt step |
| Selected `submit_secret` | App Store Connect or Google Play API authentication, only needed for submit |

`vault_token` and `vault_url` **are workflow inputs, not secrets**. Treat them as public even though token output is masked. Access still requires the fixed header secret; decryption requires the independent RSA key. No tokens in query strings, no redirects. The receiver retries failed downloads up to three times. There is no ACK: if the server sent all bytes but the runner lost them, start a new session.

Default local session TTL is 15 minutes, configurable with `--ttl`; runner queue time consumes that TTL. A queued job can outlive its session. Re-dispatch with a fresh session if it expires; each platform/run requires its own session. `concurrency` queues builds without cancelling an active signed build.

Only GitHub-hosted ephemeral runners are configured. `always()` cleanup cannot run after a VM crash/forced kill; VM disposal is the fallback. Deleting files is not secure erasure on arbitrary persistent hosts. No credentials, encrypted packages, raw build logs, Gradle caches or archives are uploaded. Raw signing/build/submit subprocess output is withheld because tools/plugins can log passwords. Errors identify the failing command; reproduce diagnostics with private tooling when needed.

App build scripts execute on the same machine as signing material. A malicious dependency or source commit can steal it; use only trusted repositories/SHAs/dependencies. Encryption and GitHub masking do not isolate untrusted build code.

`artifact=upload` publishes the binary and receipt as artifacts in this **public** repository (7-day retention). Use `none` when a public binary is unwanted. `submit` uploads only a receipt to Actions; the binary goes to the selected store.

## iOS

Inputs beyond the common fields: `scheme`, `container` relative to `project_path`,
`export_method` (`app-store-connect`, `ad-hoc`, `development`). XcodeGen runs when
`project.yml` exists; CocoaPods runs with `--deployment` and requires a committed
`Podfile.lock`. Swift packages resolve through Xcode. Release configuration and
one application target are supported. Extensions/Watch/multiple provisioning profiles
need a future Vault schema and are rejected. The bundle ID is verified rather than
silently overridden. `build_number` sets `CURRENT_PROJECT_VERSION`.

The P12 identity must match the unexpired profile, team, exact bundle ID and export
method. A temporary keychain is used; its previous search list is restored. Signed
archive app identity/build and code signature are checked before IPA export.

For `artifact=submit`, choose `app-store-connect`. The selected secret accepts:

```json
{"keyId":"ASC_KEY_ID","issuerId":"ASC_ISSUER_ID","key":"-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----"}
```

Fastlane-style `key_id` / `issuer_id` are also accepted. Individual keys may omit issuer.
Fastlane 2.242.0 uploads to TestFlight and waits up to 20 minutes for processing.
It does **not** submit App Store review, submit beta review or distribute to external
testers. Configure tester access/groups separately. No existing review is cancelled.

## Android

Inputs: `module` (default `app`, nested modules use `parent:app`), `package_type`
(`aab`/`apk`), `java_version` (`17`/`21`). Use the project's committed Gradle wrapper.
Gradle must be compatible with the selected JDK and AGP must expose `finalizeDsl`.
Only the `release` build type without product flavors/split APK outputs is supported.
Projects requiring unusual SDK/NDK provisioning need an explicit preparation addition.

A builder-owned Gradle init script supplies the keystore and overrides `versionCode`
without committing secrets or changing project source. Configuration/build caches and
the persistent daemon are disabled. AAB validation uses checksum-pinned bundletool
1.18.2 plus cryptographic JAR-entry signer verification. APK validation uses apksigner.
Both paths check actual package name/version and expected keystore certificate.

`artifact=submit` requires AAB and a `submit_secret` containing the full Google service
account JSON authorized for this package in Play Console. Default name:
`GOOGLE_PLAY_SERVICE_ACCOUNT_JSON`. Missing credentials fail preflight before download.
The uploader creates an **internal track draft**, preserving store metadata, images,
screenshots and changelogs. It does not roll out production. Play Console initial app
setup and required declarations must already be complete. No Google Play secret has
been configured for 2 Camera yet.

## 2 Camera example

Source: `hoangdaicntt/mobile-2-camera`, production identity `com.luongtrinh.twocamera`.
Vault local versions imported and inspected on 2026-11-30 (now included in the full v2 vault backup):

- iOS: `20261130T051914177Z-c81dc37927fd`, team `SP2435LM6Q`, profile expires 2027-06-05.
- Android: `20261130T051914394Z-81afa83c1b4e`, existing dedicated upload key.

Create a JSON input file without tokens, for example:

```json
{
  "repo":"hoangdaicntt/mobile-2-camera",
  "app_ref":"8addd2dd095df5c39dec83b87999f8739c23cbf3",
  "app_id":"com.luongtrinh.twocamera",
  "project_path":"ios",
  "build_number":"3",
  "artifact":"upload",
  "vault_profile":"production",
  "submit_secret":"TWO_CAMERA_STORE_ASC",
  "scheme":"TwoCamera",
  "container":"TwoCamera.xcodeproj",
  "export_method":"app-store-connect"
}
```

Choose a new unused build number for a real upload. For Android change project path to
`android`, remove scheme/container/export_method, set `module=app`, `package_type=aab`,
`java_version=17`, and `submit_secret=GOOGLE_PLAY_SERVICE_ACCOUNT_JSON`.

In one terminal start the session (do not print/copy its token):

```sh
cd /home/Projects/services/app-signing-vault
./signvault serve --version 20261130T051914177Z-c81dc37927fd \
  --session-file /root/.app-signing-vault/sessions/native-ios.json
```

Once ready, from app-build use a second terminal:

```sh
node tools/native-build/dispatch.mjs ios \
  /root/.app-signing-vault/sessions/native-ios.json /path/to/inputs.json
 gh run list --repo nhchuongchkst19/app-build --workflow native-ios.yml
 gh run watch RUN_ID --repo nhchuongchkst19/app-build
```

The helper reads the mode-0600 session file and sends inputs through `gh` stdin; it
never puts tokens on the command line or prints them. Workflows must be published on
the builder default branch before dispatch. These new files have not been pushed or
run on GitHub yet; neither actual native build nor store upload is claimed verified.

## Maintenance / verification

`vault-receiver.mjs` is generated from app-signing-vault, not a separately maintained
crypto implementation. Regenerate from that repository with:

```sh
pnpm install --frozen-lockfile
node scripts/bundle-runner.mjs /home/Projects/tools/app-build/.github/scripts/native-build
pnpm test
```

`vault-receiver.provenance.json` records source, lockfile and bundle SHA-256 values.
Third-party license notices are included in the generated bundle. The runner installs
no Node dependencies; the build toolchain remains separate from the credential parser.
Native validation tests: `python3 -m unittest discover -s .github/scripts/native-build/tests`.
Lint both YAML files using actionlint. Actual Xcode/Gradle integration requires a real
runner run, followed by explicit store-upload verification when credentials are ready.

References: [GitHub signing on macOS](https://docs.github.com/en/actions/how-tos/deploy/deploy-to-third-party-platforms/sign-xcode-applications),
[AGP lifecycle](https://developer.android.com/build/extend-agp),
[Fastlane TestFlight](https://docs.fastlane.tools/actions/upload_to_testflight/),
[Fastlane Google Play](https://docs.fastlane.tools/actions/upload_to_play_store/).
