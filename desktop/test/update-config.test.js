'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');

const update = require('../update-config');

const GOOD_ASSET = {
  name: 'Nexstep-Setup-1.5.0.exe',
  browser_download_url: 'https://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep-Setup-1.5.0.exe',
};

test('single stable channel points at LINK01LI/Nexstep', () => {
  assert.equal(update.UPDATE_CHANNEL, 'stable');
  assert.equal(update.UPDATE_CONFIG.channel, 'stable');
  assert.equal(update.UPDATE_CONFIG.owner, 'LINK01LI');
  assert.equal(update.UPDATE_CONFIG.repo, 'Nexstep');
  assert.equal(update.UPDATE_CONFIG.apiLatestUrl, 'https://api.github.com/repos/LINK01LI/Nexstep/releases/latest');
  assert.equal(update.UPDATE_CONFIG.releasesUrl, 'https://github.com/LINK01LI/Nexstep/releases');
  assert.equal(update.resolveUpdateChannel('stable'), update.UPDATE_CONFIG);
  assert.equal(update.resolveUpdateChannel('beta'), null);
  assert.equal(update.resolveUpdateChannel(''), null);
  assert.equal(update.resolveUpdateChannel(undefined), null);
});

test('installer asset naming is strict', () => {
  for (const name of ['Nexstep-Setup-1.5.0.exe', 'Nexstep-Setup-0.0.1.exe', 'Nexstep-Setup-12.34.56.exe']) {
    assert.equal(update.isInstallerAssetName(name, 'win32'), true, name);
  }
  for (const name of [
    'Nexstep-Setup-1.5.0-beta.exe',
    'Nexstep-Setup-1.5.exe',
    'Nexstep-Setup-v1.5.0.exe',
    'Nexstep-Setup-1.5.0.msi',
    'Nexstep Setup 1.5.0.exe',
    'nexstep-setup-1.5.0.exe',
    'Other-Setup-1.5.0.exe',
    'Nexstep.exe',
    'Nexstep-Setup-1.5.0.exe.bak',
    'Nexstep-Setup-01.5.0.exe',
    'Nexstep-Setup-1.05.0.exe',
    '',
    null,
  ]) {
    assert.equal(update.isInstallerAssetName(name, 'win32'), false, String(name));
  }
});

test('installer URL must belong to this repository release download', () => {
  assert.equal(update.isTrustedInstallerUrl(GOOD_ASSET.browser_download_url, GOOD_ASSET.name, update.UPDATE_CONFIG, 'win32'), true);
  const badUrls = [
    'http://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep-Setup-1.5.0.exe',
    'https://github.com/evil/Nexstep/releases/download/v1.5.0/Nexstep-Setup-1.5.0.exe',
    'https://github.com/LINK01LI/Other/releases/download/v1.5.0/Nexstep-Setup-1.5.0.exe',
    'https://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep.exe',
    'https://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep-Setup-1.5.0.exe?download=1',
    'https://github.com/LINK01LI/Nexstep/releases/download/v1.4.0/Nexstep-Setup-1.5.0.exe',
    'https://objects.githubusercontent.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep-Setup-1.5.0.exe',
    'https://user:pass@github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep-Setup-1.5.0.exe',
    'not a url',
  ];
  for (const url of badUrls) {
    assert.equal(update.isTrustedInstallerUrl(url, GOOD_ASSET.name, update.UPDATE_CONFIG, 'win32'), false, url);
  }
});

test('selects only trusted exact installer asset; no arbitrary exe fallback', () => {
  const onlyRandomExe = [
    { name: 'Nexstep.exe', browser_download_url: 'https://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep.exe' },
    { name: 'installer.exe', browser_download_url: 'https://github.com/evil/Nexstep/releases/download/v1.5.0/installer.exe' },
  ];
  assert.equal(update.selectInstallerAsset(onlyRandomExe, { platform: 'win32' }), null);
  const mixed = [
    onlyRandomExe[0],
    { name: GOOD_ASSET.name, browser_download_url: 'https://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep-Setup-1.5.0.exe' },
    GOOD_ASSET,
  ];
  const picked = update.selectInstallerAsset(mixed, { expectedVersion: '1.5.0', platform: 'win32' });
  assert.equal(picked.name, GOOD_ASSET.name);
  assert.equal(picked.url, GOOD_ASSET.browser_download_url);
  assert.equal(update.selectInstallerAsset(mixed, 'beta'), null);
});

test('evaluateLatestRelease returns safe update info and falls back to releases page', () => {
  const release = {
    tag_name: 'v1.5.0',
    html_url: 'https://github.com/LINK01LI/Nexstep/releases/tag/v1.5.0',
    draft: false,
    prerelease: false,
    assets: [
      { name: 'Nexstep-Setup-1.5.0.exe', browser_download_url: 'https://github.com/evil/repo/releases/download/v1.5.0/Nexstep-Setup-1.5.0.exe' },
      { name: 'SomeTool.exe', browser_download_url: 'https://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/SomeTool.exe' },
    ],
  };
  const info = update.evaluateLatestRelease(release, '1.4.2', { platform: 'win32' });
  assert.equal(info.ok, true);
  assert.equal(info.has_update, true);
  assert.equal(info.latest_tag, 'v1.5.0');
  assert.equal(info.installer_name, null);
  assert.equal(info.installer_url, null);
  assert.equal(info.html_url, 'https://github.com/LINK01LI/Nexstep/releases/tag/v1.5.0');

  const good = update.evaluateLatestRelease({ ...release, assets: [GOOD_ASSET] }, '1.4.2', { platform: 'win32' });
  assert.equal(good.ok, true);
  assert.equal(good.has_update, true);
  assert.equal(good.installer_name, GOOD_ASSET.name);
  assert.equal(good.installer_url, GOOD_ASSET.browser_download_url);

  const same = update.evaluateLatestRelease({ ...release, assets: [GOOD_ASSET] }, '1.5.0', { platform: 'win32' });
  assert.equal(same.ok, true);
  assert.equal(same.has_update, false);

  const offsiteHtml = update.evaluateLatestRelease({
    ...release,
    html_url: 'https://evil.example/releases',
    assets: [GOOD_ASSET],
  }, '1.4.2', { platform: 'win32' });
  assert.equal(offsiteHtml.html_url, 'https://github.com/LINK01LI/Nexstep/releases');
});

test('channel and release state failures are fail-closed', () => {
  const release = { tag_name: 'v1.5.0', prerelease: false, draft: false, assets: [GOOD_ASSET] };
  const unknown = update.evaluateLatestRelease(release, '1.4.2', { channel: 'beta', platform: 'win32' });
  assert.equal(unknown.ok, false);
  assert.equal(unknown.has_update, false);
  assert.equal(unknown.installer_url, null);
  assert.equal(unknown.html_url, null);
  assert.equal(unknown.error, 'unsupported_channel');

  const prerelease = update.evaluateLatestRelease({ ...release, prerelease: true }, '1.4.2', { platform: 'win32' });
  assert.equal(prerelease.ok, false);
  assert.equal(prerelease.has_update, false);
  assert.equal(prerelease.installer_url, null);

  const badStatus = update.evaluateLatestRelease(release, '1.4.2', { statusCode: 500, platform: 'win32' });
  assert.equal(badStatus.ok, false);
  assert.equal(badStatus.installer_url, null);

  const badAssetVersion = update.evaluateLatestRelease({ ...release, assets: [{
    name: 'Nexstep-Setup-1.4.9.exe',
    browser_download_url: 'https://github.com/LINK01LI/Nexstep/releases/download/v1.4.9/Nexstep-Setup-1.4.9.exe',
  }] }, '1.4.2', { platform: 'win32' });
  assert.equal(badAssetVersion.has_update, true);
  assert.equal(badAssetVersion.installer_url, null);
  assert.equal(badAssetVersion.installer_name, null);
});

test('semver comparison handles multi-digit components', () => {
  assert.equal(update.compareSemver('1.10.0', '1.9.9'), 1);
  assert.equal(update.compareSemver('v2.0.0', '1.99.99'), 1);
  assert.equal(update.compareSemver('1.4.2', '1.4.2'), 0);
  assert.equal(update.parseSemver('1.5.0-beta') , null);
});

const APPIMAGE_150 = {
  name: 'Nexstep-1.5.0-x86_64.AppImage',
  browser_download_url: 'https://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep-1.5.0-x86_64.AppImage',
};
const DEB_150 = {
  name: 'Nexstep_1.5.0_amd64.deb',
  browser_download_url: 'https://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep_1.5.0_amd64.deb',
};

test('Linux selects only canonical x64 AppImage/deb assets and prefers deb', () => {
  assert.equal(update.canonicalLinuxAssetName(DEB_150.name), DEB_150.name);
  assert.equal(update.canonicalLinuxAssetName(APPIMAGE_150.name), APPIMAGE_150.name);
  assert.equal(update.isInstallerAssetName(APPIMAGE_150.name, 'linux'), true);
  assert.equal(update.isInstallerAssetName(DEB_150.name, 'linux'), true);
  assert.equal(update.isInstallerAssetName(GOOD_ASSET.name, 'linux'), false);
  assert.equal(update.isInstallerAssetName(APPIMAGE_150.name, 'win32'), false);
  assert.equal(update.getInstallerAssetVersion(DEB_150.name, 'linux'), '1.5.0');
  assert.equal(update.getInstallerAssetVersion(APPIMAGE_150.name, 'linux'), '1.5.0');
  assert.deepEqual(update.LINUX_ASSET_PRIORITY, ['deb', 'AppImage']);
  const release = {
    tag_name: 'v1.5.0', draft: false, prerelease: false,
    html_url: 'https://github.com/LINK01LI/Nexstep/releases/tag/v1.5.0',
    assets: [APPIMAGE_150, DEB_150],
  };
  const picked = update.evaluateLatestRelease(release, '1.4.2', { platform: 'linux' });
  assert.equal(picked.ok, true);
  assert.equal(picked.has_update, true);
  assert.equal(picked.installer_name, DEB_150.name);
  assert.equal(picked.installer_url, DEB_150.browser_download_url);
  assert.equal(update.selectInstallerAsset([DEB_150, APPIMAGE_150], { platform: 'linux' }).name, DEB_150.name);
  assert.equal(update.isTrustedInstallerUrl(DEB_150.browser_download_url, DEB_150.name, update.UPDATE_CONFIG, 'linux'), true);
  assert.equal(update.isTrustedInstallerUrl(APPIMAGE_150.browser_download_url, APPIMAGE_150.name, update.UPDATE_CONFIG, 'linux'), true);
});

test('Linux falls back to AppImage when the canonical deb is absent or untrusted', () => {
  const release = {
    tag_name: 'v1.5.0', draft: false, prerelease: false,
    html_url: 'https://github.com/LINK01LI/Nexstep/releases/tag/v1.5.0',
    assets: [APPIMAGE_150],
  };
  const appImageOnly = update.evaluateLatestRelease(release, '1.4.2', { platform: 'linux' });
  assert.equal(appImageOnly.installer_name, APPIMAGE_150.name);
  assert.equal(appImageOnly.installer_url, APPIMAGE_150.browser_download_url);
  const untrustedDeb = {
    name: DEB_150.name,
    browser_download_url: 'https://github.com/evil/Nexstep/releases/download/v1.5.0/Nexstep_1.5.0_amd64.deb',
  };
  const fallback = update.selectInstallerAsset([untrustedDeb, APPIMAGE_150], { expectedVersion: '1.5.0', platform: 'linux' });
  assert.equal(fallback.name, APPIMAGE_150.name);
  assert.equal(update.selectInstallerAsset([untrustedDeb], { platform: 'linux' }), null);
});

test('Linux rejects non-canonical names, wrong architecture, version, and untrusted hosts', () => {
  for (const name of [
    'Nexstep-1.5.0-arm64.AppImage',
    'Nexstep-1.5.0-x86_64.AppImage.exe',
    'Nexstep-1.5.0.AppImage',
    'Nexstep-01.5.0-x86_64.AppImage',
    'nexstep_1.5.0_i386.deb',
    'Nexstep_1.5.0_x86_64.AppImage',
    'Nexstep-1.5.0-amd64.deb',
    'Nexstep-1.5.0-x86_64.deb',
    'Nexstep_1.5.0_amd64.AppImage',
    'Nexstep_1.5.0_arm64.deb',
    'Nexstep-1.5.0-x86_64.AppImage.zsync',
    'Nexstep_1.5.0_amd64.deb.asc',
  ]) {
    assert.equal(update.isInstallerAssetName(name, 'linux'), false, name);
    assert.equal(update.getInstallerAssetVersion(name, 'linux'), null, name);
    assert.equal(update.canonicalLinuxAssetName(name), null, name);
  }
  for (const url of [
    'http://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep_1.5.0_amd64.deb',
    'https://github.com/LINK01LI/Nexstep/releases/download/v1.4.0/Nexstep_1.5.0_amd64.deb',
    'https://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep_1.5.0_amd64.deb?download=1',
    'https://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep-1.5.0-x86_64.AppImage?download=1',
    'https://objects.githubusercontent.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep_1.5.0_amd64.deb',
    'https://github.com/evil/Nexstep/releases/download/v1.5.0/Nexstep-1.5.0-x86_64.AppImage',
    'https://github.com/LINK01LI/Nexstep/releases/download/v1.5.0/Nexstep_1.5.0_amd64.deb.exe',
  ]) {
    assert.equal(update.isTrustedInstallerUrl(url, DEB_150.name, update.UPDATE_CONFIG, 'linux'), false, url);
  }
  assert.equal(update.isTrustedInstallerUrl(DEB_150.browser_download_url.replace('v1.5.0', 'v1.4.0'), DEB_150.name, update.UPDATE_CONFIG, 'linux'), false);
});
