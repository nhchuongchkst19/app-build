import fs from 'node:fs/promises';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { supervise } from './tunnels.mjs';
import { DefaultArtifactClient } from '@actions/artifact';
import { deriveToken } from './auth.mjs';
import { createWorker } from './worker.mjs';

const identity = { repository: process.env.GITHUB_REPOSITORY, sessionId: process.env.SESSION_ID,
  runId: process.env.GITHUB_RUN_ID, runAttempt: process.env.GITHUB_RUN_ATTEMPT || '1' };
const stateDir = path.resolve(process.env.SESSION_STATE_DIR);
const token = deriveToken(process.env.RUNNER_KEY, identity);
console.log(`::add-mask::${token}`);
delete process.env.RUNNER_KEY;
let stopTunnel, generation = 0;
const probeToken = randomUUID();
const worker = await createWorker({ token, probeToken, identity, workspace: process.env.GITHUB_WORKSPACE,
  stateDir, port: 8787,
  idleMs: Number(process.env.IDLE_MINUTES || 15) * 60000,
  maxMs: Number(process.env.MAX_MINUTES || 120) * 60000,
  onFinish: async summary => {
    stopTunnel?.();
    await fs.writeFile(path.join(stateDir, 'exit-code'), summary.result === 'passed' ? '0' : '1');
    process.exitCode = summary.result === 'passed' ? 0 : 1;
    console.log(`Session finished: ${summary.result}`);
    // A GUI app or Windows pipe can keep a hosted runner's Node event loop alive after cleanup.
    // The result is already persisted, so enforce a bounded supervisor shutdown.
    setTimeout(() => process.exit(process.exitCode), 1000);
  },
});
if (process.env.PREPARE_APP === 'true') {
  const prepareScripts = {
    desktop: 'builder/.github/scripts/runner-control/prepare-desktop.cjs',
    'native-mobile': 'builder/.github/scripts/runner-control/prepare-native-mobile.cjs',
    'native-desktop': 'builder/.github/scripts/runner-control/prepare-native-desktop.cjs',
  };
  const prepareScript = prepareScripts[process.env.SESSION_KIND] || 'builder/.github/scripts/runner-control/prepare-app.cjs';
  const preparation = await worker.rpc('exec.start', {
    command: `node ${prepareScript}`, timeoutMs: 1200000,
  });
  console.log(`Initial app preparation process: ${preparation.processId}`);
}
async function publish(url) {
  const endpoint = { ...identity, url, generation: ++generation, publishedAt: new Date().toISOString(),
    appRepository: process.env.APP_OWNER + '/' + process.env.APP_REPO,
    sourceSha: process.env.APP_SOURCE_SHA, workspace: process.env.GITHUB_WORKSPACE };
  const dir = path.join(stateDir, `endpoint-${generation}`);
  await fs.mkdir(dir, { recursive: true });
  const file = path.join(dir, 'endpoint.json');
  await fs.writeFile(file, JSON.stringify(endpoint, null, 2));
  await fs.writeFile(path.join(stateDir, 'endpoint.json'), JSON.stringify(endpoint, null, 2));
  await new DefaultArtifactClient().uploadArtifact(`runner-${identity.sessionId}-endpoint-${String(generation).padStart(4, '0')}`,
    [file], dir, { retentionDays: 1 });
  console.log(`Session endpoint published (generation ${generation}): ${url}`);
  if (process.env.GITHUB_STEP_SUMMARY) await fs.appendFile(process.env.GITHUB_STEP_SUMMARY,
    `\nSession \`${identity.sessionId}\`, endpoint generation ${generation}: ${url}\n`);
}
for (const signal of ['SIGTERM', 'SIGINT']) process.on(signal, () => worker.finish('failed', `Supervisor received ${signal}`));
stopTunnel = supervise({
  port: worker.port, probeToken, publish,
  first: process.env.RUNNER_SKIP_CLOUDFLARE === '1' ? 'pinggy' : 'cloudflare',
  async fatal(error) {
    console.error('Endpoint publication failed:', error.message);
    await worker.finish('failed', 'Unable to publish endpoint artifact');
  },
});
