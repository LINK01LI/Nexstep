'use strict';

const UPDATE_CHANNEL = 'stable';
const GITHUB_OWNER = 'LINK01LI';
const GITHUB_REPO = 'Nexstep';
const INSTALLER_ASSET_PATTERN = /^Nexstep-Setup-(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)\.exe$/;
// Electron-builder emits exactly two Linux x64 installer names:
//   deb:      Nexstep_<version>_amd64.deb
//   AppImage: Nexstep-<version>-x86_64.AppImage
// The looser pattern below is only a pre-filter; canonicalLinuxAssetName enforces
// the exact separator/architecture/extension pairing for each asset kind.
const LINUX_INSTALLER_ASSET_PATTERN = /^Nexstep[-_](0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)[-_](x86_64|amd64)\.(AppImage|deb)$/;
const LINUX_ASSET_PRIORITY = Object.freeze(['deb', 'AppImage']);

function canonicalLinuxAssetName(name) {
  if (typeof name !== 'string') return null;
  const match = LINUX_INSTALLER_ASSET_PATTERN.exec(name);
  if (!match) return null;
  const version = `${Number(match[1])}.${Number(match[2])}.${Number(match[3])}`;
  const canonical = match[5] === 'AppImage'
    ? `Nexstep-${version}-x86_64.AppImage`
    : `Nexstep_${version}_amd64.deb`;
  return name === canonical ? canonical : null;
}

function linuxAssetRank(name) {
  if (canonicalLinuxAssetName(name) === null) return LINUX_ASSET_PRIORITY.length + 1;
  const index = LINUX_ASSET_PRIORITY.findIndex((extension) => name.endsWith(`.${extension}`));
  return index === -1 ? LINUX_ASSET_PRIORITY.length : index;
}

function assetPatternForPlatform(platform = process.platform) {
  return platform === 'linux' ? LINUX_INSTALLER_ASSET_PATTERN : INSTALLER_ASSET_PATTERN;
}

const UPDATE_CONFIG = Object.freeze({
  channel: UPDATE_CHANNEL,
  owner: GITHUB_OWNER,
  repo: GITHUB_REPO,
  allowPrerelease: false,
  apiLatestUrl: `https://api.github.com/repos/${GITHUB_OWNER}/${GITHUB_REPO}/releases/latest`,
  releasesUrl: `https://github.com/${GITHUB_OWNER}/${GITHUB_REPO}/releases`,
  assetPattern: INSTALLER_ASSET_PATTERN,
});

const UPDATE_CHANNELS = Object.freeze({
  [UPDATE_CHANNEL]: UPDATE_CONFIG,
});

function resolveUpdateChannel(channel) {
  if (typeof channel !== 'string') return null;
  const key = channel.trim().toLowerCase();
  if (key !== UPDATE_CHANNEL) return null; // single stable channel, fail closed
  return UPDATE_CHANNELS[key] || null;
}

function parseSemver(value) {
  if (typeof value !== 'string') return null;
  const match = /^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/.exec(value.trim());
  if (!match) return null;
  const major = Number(match[1]);
  const minor = Number(match[2]);
  const patch = Number(match[3]);
  if (!Number.isSafeInteger(major) || !Number.isSafeInteger(minor) || !Number.isSafeInteger(patch)) return null;
  return { major, minor, patch, normalized: `${major}.${minor}.${patch}` };
}

function compareSemver(a, b) {
  const pa = parseSemver(String(a == null ? '' : a));
  const pb = parseSemver(String(b == null ? '' : b));
  if (!pa || !pb) return 0;
  for (const key of ['major', 'minor', 'patch']) {
    if (pa[key] > pb[key]) return 1;
    if (pa[key] < pb[key]) return -1;
  }
  return 0;
}

function isInstallerAssetName(name, platform = process.platform) {
  if (typeof name !== 'string') return false;
  if (platform === 'linux') return canonicalLinuxAssetName(name) !== null;
  return assetPatternForPlatform(platform).test(name);
}

function getInstallerAssetVersion(name, platform = process.platform) {
  if (typeof name !== 'string') return null;
  const match = assetPatternForPlatform(platform).exec(name);
  if (platform === 'linux' && canonicalLinuxAssetName(name) === null) return null;
  return match ? `${Number(match[1])}.${Number(match[2])}.${Number(match[3])}` : null;
}

function isTrustedInstallerUrl(url, assetName, config = UPDATE_CONFIG, platform = process.platform) {
  if (!config || typeof url !== 'string' || typeof assetName !== 'string') return false;
  if (!isInstallerAssetName(assetName, platform)) return false;
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return false;
  }
  if (parsed.protocol !== 'https:' || parsed.hostname.toLowerCase() !== 'github.com') return false;
  if (parsed.port || parsed.username || parsed.password || parsed.search || parsed.hash) return false;
  const segments = parsed.pathname.split('/').filter(Boolean);
  if (segments.length !== 6) return false;
  if (segments[0].toLowerCase() !== config.owner.toLowerCase()) return false;
  if (segments[1].toLowerCase() !== config.repo.toLowerCase()) return false;
  if (segments[2] !== 'releases' || segments[3] !== 'download') return false;
  let decodedName;
  try {
    decodedName = decodeURIComponent(segments[5]);
  } catch {
    return false;
  }
  if (decodedName !== assetName) return false;
  const tagVersion = parseSemver(segments[4]);
  const assetVersion = getInstallerAssetVersion(assetName, platform);
  if (tagVersion && assetVersion && tagVersion.normalized !== assetVersion) return false;
  return true;
}

function isTrustedReleasePageUrl(url, config = UPDATE_CONFIG) {
  if (!config || typeof url !== 'string') return false;
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return false;
  }
  if (parsed.protocol !== 'https:' || parsed.hostname.toLowerCase() !== 'github.com') return false;
  if (parsed.port || parsed.username || parsed.password || parsed.search || parsed.hash) return false;
  const segments = parsed.pathname.split('/').filter(Boolean);
  if (segments.length < 3) return false;
  if (segments[0].toLowerCase() !== config.owner.toLowerCase()) return false;
  if (segments[1].toLowerCase() !== config.repo.toLowerCase()) return false;
  return segments[2] === 'releases';
}

function selectInstallerAsset(assetsOrRelease, options = {}) {
  let opts = options;
  if (typeof opts === 'string') opts = { channel: opts };
  const assets = Array.isArray(assetsOrRelease)
    ? assetsOrRelease
    : (assetsOrRelease && Array.isArray(assetsOrRelease.assets) ? assetsOrRelease.assets : null);
  if (!assets) return null;
  const config = opts.config || resolveUpdateChannel(opts.channel == null ? UPDATE_CHANNEL : opts.channel);
  if (!config) return null;
  const expectedRaw = opts.expectedVersion == null ? null : parseSemver(String(opts.expectedVersion));
  const expectedVersion = expectedRaw ? expectedRaw.normalized : null;
  if (opts.expectedVersion != null && !expectedVersion) return null;
  const platform = opts.platform || process.platform;
  // Linux updates prefer the recommended deb package; AppImage remains the
  // fallback when a release has no trusted canonical deb.
  const candidates = platform === 'linux'
    ? assets.slice().sort((a, b) => linuxAssetRank(a && a.name) - linuxAssetRank(b && b.name))
    : assets;
  for (const asset of candidates) {
    if (!asset || typeof asset !== 'object') continue;
    const name = asset.name;
    if (!isInstallerAssetName(name, platform)) continue;
    const version = getInstallerAssetVersion(name, platform);
    if (expectedVersion && version !== expectedVersion) continue;
    const url = asset.browser_download_url;
    if (!isTrustedInstallerUrl(url, name, config, platform)) continue;
    return { name, url, version, asset };
  }
  return null;
}

function buildFailedUpdateInfo(currentVersion, error, channelOrConfig = UPDATE_CHANNEL) {
  const config = channelOrConfig && typeof channelOrConfig === 'object'
    ? channelOrConfig
    : resolveUpdateChannel(channelOrConfig);
  return {
    ok: false,
    channel: config ? config.channel : null,
    current_version: currentVersion,
    latest_tag: null,
    has_update: false,
    installer_name: null,
    installer_url: null,
    html_url: config ? config.releasesUrl : null,
    error: error || 'update_failed',
  };
}

function evaluateLatestRelease(release, currentVersion, options = {}) {
  const requestedChannel = options.channel == null ? UPDATE_CHANNEL : options.channel;
  const config = resolveUpdateChannel(requestedChannel);
  if (!config) return buildFailedUpdateInfo(currentVersion, 'unsupported_channel', requestedChannel);
  if (options.statusCode != null && options.statusCode !== 200) {
    return buildFailedUpdateInfo(currentVersion, `http_${options.statusCode}`, config);
  }
  if (!release || typeof release !== 'object' || Array.isArray(release)) {
    return buildFailedUpdateInfo(currentVersion, 'parse_error', config);
  }
  if (release.draft === true || release.prerelease === true) {
    return buildFailedUpdateInfo(currentVersion, 'release_not_stable', config);
  }
  const current = parseSemver(String(currentVersion == null ? '' : currentVersion));
  if (!current) return buildFailedUpdateInfo(currentVersion, 'invalid_current_version', config);
  const latestTag = typeof release.tag_name === 'string' ? release.tag_name.trim() : '';
  const latest = parseSemver(latestTag);
  if (!latest) return buildFailedUpdateInfo(currentVersion, 'invalid_latest_tag', config);
  const hasUpdate = compareSemver(latest.normalized, current.normalized) > 0;
  const selected = selectInstallerAsset(release.assets, { channel: config.channel, expectedVersion: latest.normalized, platform: options.platform });
  const htmlUrl = isTrustedReleasePageUrl(release.html_url, config) ? release.html_url : config.releasesUrl;
  return {
    ok: true,
    channel: config.channel,
    current_version: String(currentVersion),
    latest_tag: latestTag,
    has_update: hasUpdate,
    installer_name: selected ? selected.name : null,
    installer_url: selected ? selected.url : null,
    html_url: htmlUrl,
  };
}

module.exports = {
  UPDATE_CHANNEL,
  UPDATE_CONFIG,
  UPDATE_CHANNELS,
  GITHUB_OWNER,
  GITHUB_REPO,
  INSTALLER_ASSET_PATTERN,
  LINUX_INSTALLER_ASSET_PATTERN,
  LINUX_ASSET_PRIORITY,
  canonicalLinuxAssetName,
  linuxAssetRank,
  assetPatternForPlatform,
  resolveUpdateChannel,
  getUpdateChannelConfig: resolveUpdateChannel,
  parseSemver,
  compareSemver,
  isInstallerAssetName,
  getInstallerAssetVersion,
  isTrustedInstallerUrl,
  isTrustedReleasePageUrl,
  selectInstallerAsset,
  selectAsset: selectInstallerAsset,
  evaluateLatestRelease,
  buildUpdateInfo: evaluateLatestRelease,
  buildFailedUpdateInfo,
};
