import { spawn } from 'node:child_process';
import { WebSocket } from 'ws';

const domains = {
  cloudflare: ['trycloudflare.com'],
  pinggy: ['run.pinggy-free.link', 'free.pinggy.net'],
};

export function providerOf(url) {
  if (typeof url !== 'string') return;
  if (url.trim() !== url) return;
  const match = /^https:\/\/([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)\.([a-z.-]+)$/.exec(url);
  if (match) return Object.keys(domains).find(name => domains[name].includes(match[2]));
}

export function tunnelCommand(provider, port) {
  if (provider === 'cloudflare') return [process.env.CLOUDFLARED_BIN || 'cloudflared',
    'tunnel', '--no-autoupdate', '--url', 'http://127.0.0.1:' + port];
  // Anonymous HTTP tunnel. Never offer the runner's checkout key or ssh-agent.
  return ['ssh', '-F', 'none', '-T', '-p', '443', '-o', 'BatchMode=yes',
    '-o', 'IdentityAgent=none', '-o', 'IdentityFile=none', '-o', 'IdentitiesOnly=yes',
    '-o', 'StrictHostKeyChecking=accept-new', '-o', 'ExitOnForwardFailure=yes',
    '-o', 'ConnectTimeout=10', '-o', 'ServerAliveInterval=20', '-o', 'ServerAliveCountMax=2',
    '-R', '0:127.0.0.1:' + port, 'anonymous@ap.free.pinggy.io'];
}

export function probe(url, probeToken) {
  return new Promise(resolve => {
    const ws = new WebSocket(new URL('/control', url.replace('https:', 'wss:')), {
      headers: { Authorization: 'Bearer ' + probeToken, 'X-Pinggy-No-Screen': 'true' },
      handshakeTimeout: 5000, maxPayload: 1024,
    });
    ws.on('error', () => resolve(false));
    ws.once('close', () => resolve(false));
    ws.once('open', () => { resolve(true); ws.terminate(); });
  });
}

// Only the tunnel process rotates. The worker and RPC deduplication cache stay alive.
export function supervise({ port, probeToken, publish, fatal, launch = spawn, check = probe,
  startupMs = 30000, retryMs = 2000, intervalMs = 10000, first = 'cloudflare' }) {
  let active, retry, stopped = false;
  let publication = Promise.resolve();
  function start(provider) {
    if (stopped) return;
    const [bin, ...args] = tunnelCommand(provider, port);
    const child = launch(bin, args, { stdio: ['ignore', 'pipe', 'pipe'] });
    const urls = new Set();
    let current, failures = 0, timer, closed = false;
    const deadline = setTimeout(replace, startupMs);
    function shutdown() {
      closed = true;
      clearTimeout(deadline); clearTimeout(timer);
      if (child.exitCode == null && child.signalCode == null) child.kill();
    }
    active = shutdown;
    function replace() {
      if (closed || stopped) return;
      shutdown();
      const next = provider === 'cloudflare' ? 'pinggy' : 'cloudflare';
      console.log('Tunnel unavailable (' + provider + '), switching to ' + next);
      retry = setTimeout(() => start(next), retryMs);
    }
    async function monitor() {
      const good = await Promise.all([...urls].map(async url => await check(url, probeToken) ? url : null));
      if (closed || stopped) return;
      const best = good.includes(current) ? current : good.find(Boolean);
      if (best) {
        failures = 0;
        clearTimeout(deadline);
        if (current !== best) {
          current = best;
          // Serialize artifact creation if a process exits during publication.
          publication = publication.then(() => closed || stopped ? undefined : publish(best));
          try { await publication; }
          catch (error) { if (!stopped) await fatal(error); return; }
        }
      } else if (current && ++failures >= 2) return replace();
      if (!closed && !stopped) timer = setTimeout(monitor, current ? intervalMs : retryMs);
    }
    for (const stream of [child.stdout, child.stderr]) {
      let buffer = '';
      stream.on('data', chunk => {
        buffer = (buffer + chunk).slice(-8192);
        for (const match of buffer.matchAll(/https:\/\/[^\s\x1b]+(?=[\s\x1b])/g)) {
          if (providerOf(match[0]) === provider) urls.add(match[0]);
        }
      });
    }
    child.once('error', replace);
    child.once('close', replace);
    timer = setTimeout(monitor, retryMs);
  }
  start(first);
  return () => { stopped = true; clearTimeout(retry); active?.(); };
}

// GitHub assigns artifact IDs across shards. Their numeric order is not chronological.
export function latestEndpoint(artifacts, sessionId, minimum = 1) {
  const prefix = 'runner-' + sessionId + '-endpoint-';
  let latest;
  for (const item of artifacts) {
    if (item.expired || !item.name.startsWith(prefix)) continue;
    const suffix = item.name.slice(prefix.length);
    if (!/^\d{4,}$/.test(suffix)) continue;
    const generation = Number(suffix);
    if (Number.isSafeInteger(generation) && generation >= minimum) {
      minimum = generation;
      latest = { name: item.name, generation };
    }
  }
  return latest;
}
