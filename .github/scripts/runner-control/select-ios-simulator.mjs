import fs from 'node:fs';
import { pathToFileURL } from 'node:url';

export function selectIOSSimulator(devices, sdkVersion) {
  const sdk = /^(\d+)\.(\d+)(?:\.\d+)?$/.exec(sdkVersion);
  if (!sdk) throw Error(`Unrecognized iOS Simulator SDK version: ${sdkVersion}`);
  const sdkMajor = Number(sdk[1]), sdkMinor = Number(sdk[2]);
  const candidates = Object.entries(devices).flatMap(([runtime, entries]) => {
    const match = /^com\.apple\.CoreSimulator\.SimRuntime\.iOS-(\d+)-(\d+)(?:-(\d+))?(?:-|$)/.exec(runtime);
    if (!match) return [];
    const version = match.slice(1).map(part => Number(part || 0));
    if (version[0] > sdkMajor || (version[0] === sdkMajor && version[1] > sdkMinor)) return [];
    return entries.filter(device => device.isAvailable && device.name.startsWith('iPhone'))
      .map(device => ({ ...device, runtime, version }));
  }).sort((a, b) => b.version[0] - a.version[0] || b.version[1] - a.version[1] || b.version[2] - a.version[2]);
  if (!candidates.length) throw Error(`No available iPhone simulator compatible with iOS SDK ${sdkVersion}`);
  return candidates[0];
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const device = selectIOSSimulator(JSON.parse(fs.readFileSync(process.argv[2], 'utf8')).devices, process.argv[3]);
  console.error(`Selected ${device.name}: ${device.runtime} (SDK ${process.argv[3]})`);
  process.stdout.write(device.udid);
}
