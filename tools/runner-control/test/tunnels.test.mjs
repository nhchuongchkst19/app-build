import test from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { setTimeout as sleep } from 'node:timers/promises';
import { latestEndpoint, providerOf, supervise } from '../src/tunnels.mjs';

const cf = 'https://a-b.trycloudflare.com';
const pg = 'https://foo-12.run.pinggy-free.link';
test('only accepted tunnel origins are eligible', () => {
  assert.equal(providerOf(cf), 'cloudflare');
  assert.equal(providerOf(pg), 'pinggy');
  assert.equal(providerOf('https://foo.free.pinggy.net'), 'pinggy');
  for (const invalid of [pg + '.evil.com', pg + ':123', pg + '/x', pg + '\n', pg + '?x',
    'https://dashboard.pinggy.io', 'https://a.b.free.pinggy.net', 'http://a.trycloudflare.com',
    'https://user@a.trycloudflare.com', 'https://a.free.pinggy.net#x', null]) {
    assert.equal(providerOf(invalid), undefined);
  }
});

function fixture(t, check) {
  const children = [], published = [];
  const stop = supervise({ port: 8787, startupMs: 90, retryMs: 5, intervalMs: 10, check,
    publish: async url => published.push(url), fatal: assert.fail,
    launch(binary, args) {
      const child = Object.assign(new EventEmitter(), {
        binary, args, stdout: new EventEmitter(), stderr: new EventEmitter(),
        kill() { this.killed = true; this.emit('close'); },
      });
      children.push(child);
      return child;
    },
  });
  t.after(stop);
  return { children, published, stop };
}
async function until(condition) {
  for (let i = 0; i < 150 && !condition(); i++) await sleep(5);
  assert.ok(condition());
}
test('an announced but unreachable Cloudflare hostname falls back without publication', async t => {
  const { children, published, stop } = fixture(t, url => url === pg);
  children[0].stderr.emit('data', cf + '\n');
  await until(() => children.length === 2);
  assert.ok(children[0].killed);
  assert.equal(children[1].binary, 'ssh');
  assert.ok(children[1].args.includes('0:127.0.0.1:8787'));
  children[1].stdout.emit('data', 'https://dashboard.pinggy.io\n' + pg.slice(0, 10));
  children[1].stdout.emit('data', pg.slice(10) + '\r\n');
  await until(() => published.length === 1);
  assert.deepEqual(published, [pg]);
  stop();
  await sleep(20);
  assert.equal(children.length, 2);
  assert.ok(children[1].killed);
});
test('two failed checks rotate a running tunnel and expired Pinggy returns to Cloudflare', async t => {
  let healthy = true;
  const { children, published } = fixture(t, url => url === pg || healthy);
  children[0].stderr.emit('data', cf + '\n');
  await until(() => published.length === 1);
  healthy = false;
  await until(() => children.length === 2);
  children[1].stdout.emit('data', pg + '\n');
  await until(() => published.length === 2);
  children[1].emit('close');
  healthy = true;
  await until(() => children.length === 3);
  children[2].stderr.emit('data', cf + '\n');
  await until(() => published.length === 3);
  assert.deepEqual(published, [cf, pg, cf]);
});
test('spawn error followed by close schedules only one replacement', async t => {
  const { children } = fixture(t, () => false);
  children[0].emit('error', Error('ENOENT'));
  children[0].emit('close');
  await sleep(25);
  assert.equal(children.length, 2);
});

test('endpoint generations survive non-monotonic GitHub artifact IDs and stale lists', () => {
  const items = [
    { name: 'runner-test-endpoint-0001', id: 18200545682 },
    { name: 'runner-test-endpoint-0002', id: 18198918623 },
    { name: 'runner-test-endpoint-0003', expired: true },
    { name: 'runner-other-endpoint-0004' },
    { name: 'runner-test-endpoint-0005-bogus' },
  ];
  assert.equal(latestEndpoint(items, 'test').generation, 2);
  assert.equal(latestEndpoint(items.reverse(), 'test').generation, 2);
  assert.equal(latestEndpoint(items, 'test', 3), undefined);
});
