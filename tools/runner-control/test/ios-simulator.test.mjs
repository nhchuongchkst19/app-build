import assert from 'node:assert/strict';
import test from 'node:test';
import { selectIOSSimulator } from '../../../.github/scripts/runner-control/select-ios-simulator.mjs';

const phone = (udid, name = 'iPhone 17', isAvailable = true) => ({ udid, name, isAvailable });
const runtime = version => `com.apple.CoreSimulator.SimRuntime.iOS-${version}`;

test('does not boot a newer model-specific runtime than the selected Xcode SDK', () => {
  const devices = {
    [runtime('27-2-iPhone19-4')]: [phone('future-duo', 'iPhone Duo')],
    [runtime('27-1')]: [phone('compatible-duo', 'iPhone Duo')],
  };
  assert.equal(selectIOSSimulator(devices, '27.1').udid, 'compatible-duo');
});

test('selects the newest compatible runtime numerically, allowing same-minor patches', () => {
  const devices = {
    [runtime('26-4')]: [phone('older')],
    [runtime('26-4-1')]: [phone('patch')],
    [runtime('26-10')]: [phone('future')],
  };
  assert.equal(selectIOSSimulator(devices, '26.5').udid, 'patch');
  assert.equal(selectIOSSimulator(devices, '26.4').udid, 'patch');
});

test('ignores unavailable phones, other device families and non-iOS runtimes', () => {
  const devices = {
    'com.apple.CoreSimulator.SimRuntime.tvOS-27-1': [phone('tv')],
    [runtime('27-1')]: [phone('unavailable', 'iPhone Duo', false), phone('tablet', 'iPad Pro'), phone('ready')],
  };
  assert.equal(selectIOSSimulator(devices, '27.1.0').udid, 'ready');
});

test('fails explicitly when only future or unavailable iPhone runtimes exist', () => {
  assert.throws(() => selectIOSSimulator({ [runtime('27-2')]: [phone('future')] }, '27.1'), /No available iPhone simulator compatible/);
  assert.throws(() => selectIOSSimulator({}, '27.1'), /No available iPhone simulator compatible/);
});

test('rejects an unrecognized SDK instead of silently choosing any runtime', () => {
  assert.throws(() => selectIOSSimulator({}, 'unknown'), /Unrecognized/);
});
