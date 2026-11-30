#!/usr/bin/env python3
"""Native build adapter. Never print credential data or subprocess error payloads."""
import datetime, hashlib, json, os, pathlib, plistlib, re, secrets, shlex, shutil, subprocess, sys, zipfile

HERE = pathlib.Path(__file__).resolve().parent

def check(ok, message):
    if not ok: raise ValueError(message)

def diagnostic_summary(raw, env=None):
    # Only selected tool error lines, never whole command output or request dumps.
    text=re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '',raw.decode(errors='replace'))
    secrets_to_hide=[]
    for name in ['SUBMIT_JSON','VAULT_ACCESS_TOKEN','VAULT_DECRYPT_PRIVATE_KEY']:
        value=(env or os.environ).get(name,'')
        if value:
            secrets_to_hide.append(value)
            if name=='SUBMIT_JSON':
                try: secrets_to_hide.extend(v for v in json.loads(value).values() if isinstance(v,str))
                except Exception: pass
    manifest=pathlib.Path(os.environ.get('RUNNER_TEMP','/tmp'))/'native-vault/credentials/manifest.json'
    if manifest.exists():
        try: secrets_to_hide.extend(json.loads(manifest.read_text()).get('secrets',{}).values())
        except Exception: pass
    for secret in sorted((str(v) for v in secrets_to_hide if v),key=len,reverse=True):
        text=text.replace(secret,'[REDACTED]')
        for line in secret.splitlines():
            if len(line)>16: text=text.replace(line,'[REDACTED]')
    text=re.sub(r'(?i)(authorization|access_token|refresh_token|password)\s*[:=]\s*[^\s,]+',r'\1=[REDACTED]',text)
    text=re.sub(r'[A-Za-z0-9_+/=-]{48,}', '[REDACTED]', text)
    lines=[line for line in text.splitlines() if re.search(r'Google Api Error|ERROR ITMS|Invalid request|Validation failed|Could not find (lane|action|option)|\[!\]|error:',line,re.I)]
    return '\n'.join(line[:600].replace('::',' : ') for line in lines[-8:])

def run(args, *, cwd=None, env=None, capture=False):
    p = subprocess.run([str(x) for x in args], cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        details=diagnostic_summary(p.stdout+b'\n'+p.stderr,env) if pathlib.Path(str(args[0])).name in ('fastlane','xcodebuild','gradlew') else ''
        raise ValueError(f'{pathlib.Path(str(args[0])).name} failed; raw output withheld to protect signing credentials'+('\n'+details if details else ''))
    return p.stdout if capture else None

def confined(root, relative, exists=True):
    check(isinstance(relative, str) and relative and not pathlib.Path(relative).is_absolute(), 'Expected a relative project path')
    p = (root / relative).resolve()
    check(p == root.resolve() or root.resolve() in p.parents, 'Project path escapes checkout')
    if exists: check(p.exists(), 'Project path does not exist')
    return p

def validate(i, platform):
    for key, pattern in {'repo':r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', 'app_ref':r'[a-fA-F0-9]{40}', 'app_id':r'[A-Za-z0-9_]+(?:\.[A-Za-z0-9_-]+)+', 'build_number':r'[1-9][0-9]{0,8}', 'vault_version':r'[A-Za-z0-9-]{8,100}', 'vault_profile':r'[A-Za-z0-9_.-]{1,100}'}.items():
        check(re.fullmatch(pattern, i.get(key,'')), f'Invalid {key}')
    check(i.get('artifact') in ('none','upload','submit'), 'Invalid artifact mode')
    check(not pathlib.Path(i['project_path']).is_absolute() and '..' not in pathlib.Path(i['project_path']).parts, 'Invalid project path')
    if platform == 'ios':
        if i.get('marketing_version'): check(re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,2}',i['marketing_version']), 'Invalid marketing version')
        check(re.fullmatch(r'[A-Za-z0-9_. -]{1,100}',i['scheme']) and not i['scheme'].startswith('-'), 'Invalid scheme')
        check(i['export_method'] in ('app-store-connect','ad-hoc','development'), 'Invalid export method')
        check(i['artifact'] != 'submit' or i['export_method'] == 'app-store-connect', 'TestFlight requires App Store credentials')
    else:
        check(re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*(?::[A-Za-z][A-Za-z0-9_-]*)*',i['module']), 'Invalid module')
        check(i['package_type'] in ('aab','apk'), 'Invalid package type')
        check(i['artifact'] != 'submit' or i['package_type'] == 'aab', 'Play submit requires AAB')
    check(i.get('submit_source','github-secret') in ('vault','github-secret'), 'Invalid submit source')
    if i['artifact']=='submit' and i.get('submit_source')=='vault':
        check(i.get('vault_protocol')=='2', 'Vault submit requires protocol v2 and serve --with-submit')
    if i['artifact'] == 'submit' and i.get('submit_source','github-secret')=='github-secret':
        check(bool(os.environ.get('SUBMIT_JSON')), 'Missing submit secret; configure the selected GitHub secret before submit')
        data = json.loads(os.environ['SUBMIT_JSON'])
        if platform == 'ios': check(bool(data.get('key')) and bool(data.get('keyId') or data.get('key_id')), 'Invalid App Store Connect API secret')
        else: check(data.get('type') == 'service_account' and data.get('private_key') and data.get('client_email'), 'Invalid Google Play service account')

def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open('xb') as f: f.write(data)
    path.chmod(0o600)

def profile_info(data, app_id, method):
    p = plistlib.loads(data)
    check(p.get('ExpirationDate',datetime.datetime.min) > datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None), 'Provisioning profile expired')
    team = p['TeamIdentifier'][0]
    check(p['Entitlements'].get('application-identifier') == f'{team}.{app_id}', 'Provisioning profile app/team mismatch')
    check(not p.get('ProvisionsAllDevices'), 'Enterprise profiles unsupported')
    if method == 'app-store-connect': check(not p.get('ProvisionedDevices') and not p['Entitlements'].get('get-task-allow'), 'Expected App Store profile')
    else:
        check(bool(p.get('ProvisionedDevices')), 'Expected registered devices in profile')
        check(bool(p['Entitlements'].get('get-task-allow')) == (method == 'development'), 'Profile type mismatch')
    check(re.fullmatch(r'[A-Fa-f0-9-]{36}',p['UUID']), 'Invalid profile UUID')
    return p

def ios(i, project, temp, credentials, manifest, output):
    files = {f['role']: credentials / f['path'] for f in manifest['files']}
    profile = profile_info(run(['security','cms','-D','-i',files['profile']],capture=True),i['app_id'],i['export_method'])
    team = profile['TeamIdentifier'][0]
    keychain = temp / 'signing.keychain-db'
    password = secrets.token_hex(32)
    print('::add-mask::'+password, flush=True)
    old = shlex.split(run(['security','list-keychains','-d','user'],capture=True).decode())
    # Persist paths before mutations so always() can clean partially completed setup.
    profile_path = pathlib.Path.home() / 'Library/MobileDevice/Provisioning Profiles' / f"{profile['UUID']}.mobileprovision"
    check(not profile_path.exists(), 'Profile already installed; refusing to replace')
    write(temp/'cleanup.json',json.dumps({'keychains':old,'profile':str(profile_path)}).encode())
    write(profile_path,files['profile'].read_bytes())
    run(['security','create-keychain','-p',password,keychain])
    run(['security','set-keychain-settings','-lut','21600',keychain])
    run(['security','unlock-keychain','-p',password,keychain])
    run(['security','import',files['certificate'],'-P',manifest['secrets']['password'],'-T','/usr/bin/codesign','-T','/usr/bin/security','-t','cert','-f','pkcs12','-k',keychain])
    run(['security','set-key-partition-list','-S','apple-tool:,apple:,codesign:','-s','-k',password,keychain])
    run(['security','list-keychains','-d','user','-s',keychain,*old])
    identities = run(['security','find-identity','-v','-p','codesigning',keychain],capture=True).decode()
    fingerprints = re.findall(r'\b[0-9A-F]{40}\b',identities)
    matching = [x for x in fingerprints if x in {hashlib.sha1(c).hexdigest().upper() for c in profile['DeveloperCertificates']}]
    check(len(matching) == 1, 'Expected exactly one valid identity matching profile')
    container = confined(project, i['container'])
    check(container.suffix in ('.xcworkspace','.xcodeproj'), 'Expected workspace or project')
    selector = '-workspace' if container.suffix == '.xcworkspace' else '-project'
    archive = temp/'archive.xcarchive'
    print('Archiving signed iOS application (build output kept private).',flush=True)
    run(['xcodebuild',selector,container,'-scheme',i['scheme'],'-configuration','Release','-destination','generic/platform=iOS','-archivePath',archive,'-derivedDataPath',temp/'DerivedData','archive','CODE_SIGN_STYLE=Manual',f'DEVELOPMENT_TEAM={team}',f'CODE_SIGN_IDENTITY={matching[0]}',f"PROVISIONING_PROFILE_SPECIFIER={profile['UUID']}",f"CURRENT_PROJECT_VERSION={i['build_number']}",*([f"MARKETING_VERSION={i['marketing_version']}"] if i.get('marketing_version') else []),'-quiet'],cwd=project)
    apps = list((archive/'Products/Applications').glob('*.app'))
    check(len(apps)==1, 'Expected one archived application')
    check(not list(apps[0].rglob('*.appex')) and not list((apps[0]/'Watch').glob('*.app')), 'Extensions/watch targets require multiple profiles; unsupported by vault v1')
    run(['codesign','--verify','--deep','--strict',apps[0]])
    info = plistlib.loads((apps[0]/'Info.plist').read_bytes())
    check(info['CFBundleIdentifier']==i['app_id'] and str(info['CFBundleVersion'])==i['build_number'], 'Archived app ID/build mismatch')
    if i.get('marketing_version'): check(info['CFBundleShortVersionString']==i['marketing_version'], 'Archived marketing version mismatch')
    options={'method':i['export_method'],'destination':'export','signingStyle':'manual','teamID':team,'signingCertificate':matching[0],'provisioningProfiles':{i['app_id']:profile['UUID']},'manageAppVersionAndBuildNumber':False,'stripSwiftSymbols':True}
    write(temp/'ExportOptions.plist',plistlib.dumps(options))
    run(['xcodebuild','-exportArchive','-archivePath',archive,'-exportPath',temp/'export','-exportOptionsPlist',temp/'ExportOptions.plist','-quiet'])
    ipas=list((temp/'export').glob('*.ipa')); check(len(ipas)==1,'Expected one IPA')
    # IPA is the exported, signed deliverable; nothing else is retained as artifact.
    shutil.copy2(ipas[0],output/'app.ipa')

def android(i, project, temp, credentials, manifest, output):
    env=os.environ.copy()
    env.update(NATIVE_MANIFEST=str(credentials/'manifest.json'), NATIVE_MODULE=':'+i['module'], NATIVE_BUILD=i['build_number'], NATIVE_APP_ID=i['app_id'])
    wrapper=confined(project,'gradlew'); wrapper.chmod(0o700)
    task='bundleRelease' if i['package_type']=='aab' else 'assembleRelease'
    print('Building signed Android release (build output kept private).',flush=True)
    run([wrapper,'--no-daemon','--no-configuration-cache','--no-build-cache','--console=plain','-I',HERE/'signing.init.gradle',f":{i['module']}:{task}"],cwd=project,env=env)
    module=confined(project,i['module'].replace(':','/'))
    kind='bundle' if i['package_type']=='aab' else 'apk'
    candidates=list((module/f'build/outputs/{kind}/release').glob('*.'+i['package_type']))
    check(len(candidates)==1,'Expected one release artifact; flavors/splits are unsupported')
    artifact=candidates[0]
    secret=manifest['secrets']; env['NATIVE_STORE_PASSWORD']=secret['storePassword']
    keystore=credentials/manifest['files'][0]['path']
    cert=run(['keytool','-exportcert','-keystore',keystore,'-alias',secret['keyAlias'],'-storepass:env','NATIVE_STORE_PASSWORD'],env=env,capture=True)
    expected=hashlib.sha256(cert).hexdigest()
    if kind=='bundle':
        jar=pathlib.Path(os.environ['RUNNER_TEMP'])/'bundletool.jar'
        run(['java','-jar',jar,'validate',f'--bundle={artifact}'])
        app=run(['java','-jar',jar,'dump','manifest',f'--bundle={artifact}','--xpath=/manifest/@package'],capture=True).decode().strip()
        version=run(['java','-jar',jar,'dump','manifest',f'--bundle={artifact}','--xpath=/manifest/@android:versionCode'],capture=True).decode().strip()
        check(app==i['app_id'] and version==i['build_number'],'Built package/version mismatch')
        # Java helper cryptographically verifies every ZIP entry and checks its signer.
        run(['java',HERE/'VerifyBundle.java',artifact,expected])
    else:
        sdk=pathlib.Path(os.environ['ANDROID_HOME'])
        apksigner=sorted(sdk.glob('build-tools/*/apksigner'))[-1]
        verified=run([apksigner,'verify','--verbose','--print-certs',artifact],capture=True).decode()
        digests=re.findall(r'Signer #\d+ certificate SHA-256 digest: ([a-fA-F0-9]+)',verified)
        check(digests==[expected], 'APK signer mismatch')
        analyzer=sdk/'cmdline-tools/latest/bin/apkanalyzer'
        check(run([analyzer,'manifest','application-id',artifact],capture=True).decode().strip()==i['app_id'],'APK package mismatch')
        check(run([analyzer,'manifest','version-code',artifact],capture=True).decode().strip()==i['build_number'],'APK version mismatch')
    shutil.copy2(artifact,output/('app.'+i['package_type']))

def cleanup(temp, signing_only=False):
    errors=[]
    state=temp/'cleanup.json'
    if sys.platform=='darwin':
        if state.exists():
            s=json.loads(state.read_text())
            try: run(['security','list-keychains','-d','user','-s',*s['keychains']])
            except Exception: errors.append('restore keychain search list')
            pathlib.Path(s['profile']).unlink(missing_ok=True)
        if (temp/'signing.keychain-db').exists():
            try: run(['security','delete-keychain',temp/'signing.keychain-db'])
            except Exception: errors.append('delete signing keychain')
    if signing_only:
        for name in ['credentials','archive.xcarchive','DerivedData','export']:
            p=temp/name
            if p.exists(): shutil.rmtree(p)
        for name in ['cleanup.json','ExportOptions.plist','package.jwe']:
            (temp/name).unlink(missing_ok=True)
    else:
        shutil.rmtree(temp,ignore_errors=False) if temp.exists() else None
    check(not errors, 'Cleanup failed: '+', '.join(errors))

def main():
    os.umask(0o077)
    temp=pathlib.Path(os.environ['RUNNER_TEMP'])/'native-vault'
    operation=sys.argv[1]
    if operation in ('cleanup','cleanup-signing'): cleanup(temp,operation=='cleanup-signing'); return
    i=json.loads(pathlib.Path(os.environ['GITHUB_EVENT_PATH']).read_text())['inputs']
    platform=os.environ['NATIVE_PLATFORM']
    if operation=='preflight': validate(i,platform); print('Inputs and submit prerequisites validated.'); return
    if operation=='submit':
        validate(i,platform)
        env=os.environ.copy()
        if i.get('submit_source')=='vault':
            env['SUBMIT_JSON']=(temp/'submit.json').read_text()
        run(['fastlane','native_submit'],cwd=HERE,env=env)
        print('Store upload completed; see receipt for destination.')
        return
    project=confined(pathlib.Path(os.environ['GITHUB_WORKSPACE'])/'app',i['project_path'])
    if operation=='prepare-ios':
        if (project/'project.yml').exists(): run(['xcodegen','generate'],cwd=project)
        if (project/'Podfile').exists():
            check((project/'Podfile.lock').exists(), 'Commit Podfile.lock before CI')
            run(['pod','install','--deployment'],cwd=project)
        return
    check(operation=='build','Unknown operation')
    credentials=temp/'credentials'; manifest=json.loads((credentials/'manifest.json').read_text())
    check(manifest['platform']==platform and manifest['appIdentifier']==i['app_id'], 'Credential identity mismatch')
    output=pathlib.Path(os.environ['RUNNER_TEMP'])/'native-delivery'; output.mkdir(mode=0o700)
    (ios if platform=='ios' else android)(i,project,temp,credentials,manifest,output)
    binary=next(output.iterdir())
    receipt={'repo':i['repo'],'ref':i['app_ref'],'appId':i['app_id'],'build':i['build_number'],'platform':platform,'vaultVersion':i['vault_version'],'artifact':binary.name,'sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'submitted':False}
    write(output/'receipt.json',json.dumps(receipt,indent=2).encode())
    print('Signed artifact verified and prepared.',flush=True)

if __name__=='__main__':
    try: main()
    except Exception as e:
        # Only our own validation errors are safe. Tool/library errors may embed secrets.
        print(str(e) if type(e) is ValueError else 'Native operation failed; details withheld to protect credentials',file=sys.stderr)
        sys.exit(1)
