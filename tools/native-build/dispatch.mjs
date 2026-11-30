#!/usr/bin/env node
// Read session material from a private file; pass workflow inputs over gh stdin.
import { readFile, lstat } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
const [platform, sessionFile, inputsFile, builderRef='main'] = process.argv.slice(2);
try {
  if (!['ios','android'].includes(platform) || !sessionFile || !inputsFile) throw Error();
  const st=await lstat(sessionFile);
  if (!st.isFile() || st.isSymbolicLink() || (st.mode & 0o077)) throw Error();
  const session=JSON.parse(await readFile(sessionFile,'utf8'));
  const inputs=JSON.parse(await readFile(inputsFile,'utf8'));
  if (Date.parse(session.expiresAt) < Date.now()+30000 || !Number.isFinite(Date.parse(session.expiresAt))) throw Error();
  if (!session.token || !session.url || !session.version) throw Error();
  if (inputs.vault_version && inputs.vault_version !== session.version) throw Error();
  if(inputs.artifact==='submit'&&(inputs.submit_source??'vault')==='vault'&&!session.withSubmit) throw Error();
  inputs.vault_protocol=String(session.protocol??1);
  Object.assign(inputs,{vault_url:session.url,vault_token:session.token,vault_version:session.version});
  const result=spawnSync('gh',['workflow','run',`native-${platform}.yml`,'--repo','nhchuongchkst19/app-build','--ref',builderRef,'--json'],{input:JSON.stringify(inputs),stdio:['pipe','pipe','pipe']});
  if (result.status!==0) throw Error();
  console.log('Workflow dispatch accepted. Monitor with gh run list/watch in nhchuongchkst19/app-build.');
} catch {
  console.error('Dispatch failed. Usage: node tools/native-build/dispatch.mjs ios|android SESSION_0600.json INPUTS.json [BUILDER_REF]. Check session expiry, gh access and published workflow.');
  process.exitCode=1;
}
