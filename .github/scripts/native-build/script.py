#!/usr/bin/env python3
"""Run one trusted repository script; workflow secrets never enter its environment."""
import json, os, pathlib, re, shutil, subprocess, sys

def inputs():
    return json.loads(pathlib.Path(os.environ['GITHUB_EVENT_PATH']).read_text())['inputs']

def validate(i):
    if not {'repo','app_ref','build_script_path'} <= set(i) or set(i) - {'repo','app_ref','vault_url','vault_token','build_script_path','runner_os'}:
        raise ValueError('Require repo, app_ref and build_script_path; allow only paired Vault URL/token')
    if 'runner_os' in i and i['runner_os'] not in ['', 'macos-26', 'xcode-27']:
        raise ValueError('Unsupported iOS runner image')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',i['repo']):
        raise ValueError('Invalid repository')
    if not re.fullmatch(r'[a-fA-F0-9]{40}',i['app_ref']):
        raise ValueError('Use an immutable commit SHA')
    p=pathlib.PurePosixPath(i['build_script_path'])
    if not i['build_script_path'] or p.is_absolute() or '..' in p.parts or any(c in i['build_script_path'] for c in '\n\r\x00'):
        raise ValueError('Invalid script path')
    if not i.get('vault_url') and not i.get('vault_token'):
        return
    if not i.get('vault_url') or not i.get('vault_token'):
        raise ValueError('Vault URL and token must be supplied together')
    if not re.fullmatch(r'https://[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.(?:trycloudflare\.com|run\.pinggy-free\.link|free\.pinggy\.net)/?',i['vault_url']):
        raise ValueError('Invalid Vault URL')
    if not re.fullmatch(r'[A-Za-z0-9_-]{32,128}',i['vault_token']):
        raise ValueError('Invalid session token')

def script_path(i, root):
    root=root.resolve()
    p=(root/i['build_script_path']).resolve()
    if root not in p.parents or not p.is_file():
        raise ValueError('Build script must be a file within the application checkout')
    return p

def cleanup():
    temp=pathlib.Path(os.environ['RUNNER_TEMP'])
    for p in [temp/'native-vault',temp/'native-script-work',temp/'native-gradle',pathlib.Path(os.environ['GITHUB_WORKSPACE'])/'app']:
        if p.is_symlink(): p.unlink()
        elif p.exists(): shutil.rmtree(p)

def main():
    os.umask(0o077)
    operation=sys.argv[1]
    if operation=='cleanup': cleanup(); return 0
    i=inputs(); validate(i)
    if operation=='preflight': return 0
    root=pathlib.Path(os.environ['GITHUB_WORKSPACE'])/'app'
    script=script_path(i,root)
    if operation=='check-script': return 0
    if operation!='run': raise ValueError('Unknown operation')
    signed=bool(i.get('vault_url'))
    credentials=pathlib.Path(os.environ.get('CREDENTIALS_DIR','/nonexistent'))
    if signed and not (credentials/'manifest.json').is_file(): raise ValueError('Missing credentials')
    work=pathlib.Path(os.environ['RUNNER_TEMP'])/'native-script-work'
    work.mkdir(mode=0o700)
    env={k:v for k,v in os.environ.items() if k not in ['VAULT_ACCESS_TOKEN','VAULT_DECRYPT_PRIVATE_KEY','GH_TOKEN','SUBMIT_JSON']}
    if not signed: env.pop('CREDENTIALS_DIR',None)
    env['BUILD_WORK_DIR']=str(work)
    env['GRADLE_USER_HOME']=str(work/'gradle')
    # Argument array, no shell interpolation; no execute bit required.
    return subprocess.run(['bash','--',str(script)],cwd=root,env=env).returncode

if __name__=='__main__':
    try: sys.exit(main())
    except Exception:
        print('Repository script operation failed; check inputs, paths and credentials.',file=sys.stderr)
        sys.exit(1)
