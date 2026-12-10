import test from 'node:test';
import assert from 'node:assert/strict';
import { sessionDispatch } from '../src/session-config.mjs';

test('mobile sessions keep the Expo workflow and inputs', () => {
  const result = sessionDispatch({ platform: 'ios', profile: 'release', 'app-id': 'com.example.app' }, 'owner', 'app', 'session');
  assert.equal(result.workflow, 'expo-agent-session.yml');
  assert.deepEqual(result.inputs, {
    repo: 'app', owner: 'owner', branch: 'main', platform: 'ios', session_id: 'session',
    prepare_app: 'true', max_minutes: '120', idle_minutes: '15', profile: 'release',
    app_id: 'com.example.app', api_level: '35',
  });
});

test('desktop sessions select the desktop workflow and adapter', () => {
  const result = sessionDispatch({ platform: 'windows', framework: 'tauri', 'project-path': 'apps/desktop',
    ref: 'abc123', 'no-prepare': true }, 'owner', 'app', 'session');
  assert.equal(result.workflow, 'desktop-agent-session.yml');
  assert.deepEqual(result.inputs, {
    repo: 'app', owner: 'owner', branch: 'abc123', platform: 'windows', session_id: 'session',
    prepare_app: 'false', max_minutes: '120', idle_minutes: '15', framework: 'tauri',
    project_path: 'apps/desktop',
  });
});

test('native sessions select dedicated mobile and desktop workflows', () => {
  const android = sessionDispatch({ platform: 'android', framework: 'native', 'app-id': 'com.example.native',
    'project-path': 'android' }, 'owner', 'app', 'session');
  assert.equal(android.workflow, 'native-mobile-agent-session.yml');
  assert.equal(android.inputs.project_path, 'android');
  assert.equal(android.inputs.app_id, 'com.example.native');

  const windows = sessionDispatch({ platform: 'windows', framework: 'native', toolchain: 'winui3',
    'project-path': 'windows' }, 'owner', 'app', 'session');
  assert.equal(windows.workflow, 'native-desktop-agent-session.yml');
  assert.equal(windows.inputs.toolchain, 'winui3');
  assert.equal(windows.inputs.project_path, 'windows');
});

test('desktop session inputs reject unsupported frameworks and unsafe paths', () => {
  assert.throws(() => sessionDispatch({ platform: 'macos', framework: 'flutter' }, 'owner', 'app', 'session'), /framework/);
  assert.throws(() => sessionDispatch({ platform: 'windows', framework: 'native', toolchain: 'qt' }, 'owner', 'app', 'session'), /toolchain/);
  assert.throws(() => sessionDispatch({ platform: 'windows', 'project-path': '../private' }, 'owner', 'app', 'session'), /project-path/);
  assert.throws(() => sessionDispatch({ platform: 'linux' }, 'owner', 'app', 'session'), /platform/);
});


test('runner overrides reach all four workflows without changing platform or source', () => {
  const cases = [
    { platform: 'ios', framework: 'native', runner: 'xcode-27', workflow: 'native-mobile-agent-session.yml' },
    { platform: 'ios', framework: 'expo', runner: 'macos-26', workflow: 'expo-agent-session.yml' },
    { platform: 'android', framework: 'native', runner: 'ubuntu-24.04', workflow: 'native-mobile-agent-session.yml' },
    { platform: 'android', framework: 'expo', runner: 'ubuntu-latest', workflow: 'expo-agent-session.yml' },
    { platform: 'macos', framework: 'electron', runner: 'xcode-27', workflow: 'desktop-agent-session.yml' },
    { platform: 'windows', framework: 'tauri', runner: 'windows-2025', workflow: 'desktop-agent-session.yml' },
    { platform: 'macos', framework: 'native', runner: 'macos-26', workflow: 'native-desktop-agent-session.yml' },
    { platform: 'windows', framework: 'native', runner: 'windows-latest', workflow: 'native-desktop-agent-session.yml' },
  ];
  for (const item of cases) {
    const result = sessionDispatch({ platform: item.platform, framework: item.framework, 'runner-os': item.runner, ref: 'fixed-sha' }, 'owner', 'app', 'session');
    assert.equal(result.workflow, item.workflow);
    assert.equal(result.inputs.runner_os, item.runner);
    assert.equal(result.inputs.platform, item.platform);
    assert.equal(result.inputs.branch, 'fixed-sha');
  }
});

test('omitting a runner override keeps older workflow dispatches compatible', () => {
  for (const platform of ['android', 'ios', 'macos', 'windows']) {
    for (const framework of platform === 'android' || platform === 'ios' ? ['expo', 'native'] : ['electron', 'native']) {
      assert.equal(Object.hasOwn(sessionDispatch({ platform, framework }, 'owner', 'app', 'session').inputs, 'runner_os'), false);
    }
  }
});

test('incompatible OS families and structured or unsafe runner values fail before dispatch', () => {
  for (const [platform, runner] of [
    ['ios', 'ubuntu-latest'], ['android', 'macos-26'], ['windows', 'xcode-27'], ['macos', 'windows-2025'],
    ['ios', ''], ['ios', ' xcode-27'], ['ios', 'xcode-27;echo'], ['ios', '["xcode-27"]'],
    ['ios', '${{ secrets.KEY }}'], ['ios', ['xcode-27']],
  ]) {
    assert.throws(() => sessionDispatch({ platform, 'runner-os': runner }, 'owner', 'app', 'session'), /runner-os/);
  }
});
