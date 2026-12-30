'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const paths = require('../paths');

function makeTempDir(t, prefix = 'nexstep-paths-') {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), prefix));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return dir;
}

function makeWorkspace(root, marker = path.join('data', 'job_agent.db')) {
  fs.mkdirSync(root, { recursive: true });
  const markerPath = path.join(root, marker);
  fs.mkdirSync(path.dirname(markerPath), { recursive: true });
  fs.writeFileSync(markerPath, 'marker');
  return root;
}

test('JOB_AUTO_ROOT has highest precedence', (t) => {
  const base = makeTempDir(t);
  const envRoot = path.join(base, 'env-root');
  const userData = path.join(base, 'user-data');
  const pointerRoot = makeWorkspace(path.join(base, 'pointer-root'));
  const hintRoot = makeWorkspace(path.join(base, 'hint-root'));
  const installDir = path.join(base, 'install');
  fs.mkdirSync(userData, { recursive: true });
  fs.writeFileSync(path.join(userData, 'data-root.json'), JSON.stringify({ root: pointerRoot }));
  fs.mkdirSync(installDir, { recursive: true });
  fs.writeFileSync(path.join(installDir, 'data-root.txt'), hintRoot);
  const info = paths.resolveWorkspaceRootInfo({
    env: { JOB_AUTO_ROOT: envRoot },
    userDataDir: userData,
    isPackaged: true,
    execPath: path.join(installDir, 'Nexstep.exe'),
  });
  assert.equal(info.root, path.resolve(envRoot));
  assert.equal(info.source, 'env');
});

test('user pointer data-root.json wins over install hint', (t) => {
  const base = makeTempDir(t);
  const userData = path.join(base, 'user-data');
  const pointerRoot = makeWorkspace(path.join(base, 'pointer-root'));
  const hintRoot = makeWorkspace(path.join(base, 'hint-root'));
  const installDir = path.join(base, 'install');
  fs.mkdirSync(userData, { recursive: true });
  fs.mkdirSync(installDir, { recursive: true });
  fs.writeFileSync(path.join(userData, 'data-root.json'), JSON.stringify({ root: pointerRoot }));
  fs.writeFileSync(path.join(installDir, 'data-root.txt'), hintRoot);
  const info = paths.resolveWorkspaceRootInfo({
    env: {},
    userDataDir: userData,
    isPackaged: true,
    execPath: path.join(installDir, 'Nexstep.exe'),
  });
  assert.equal(info.root, path.resolve(pointerRoot));
  assert.equal(info.source, 'user-pointer');
});

test('invalid user pointer is ignored and install hint is validated', (t) => {
  const base = makeTempDir(t);
  const userData = path.join(base, 'user-data');
  const hintRoot = makeWorkspace(path.join(base, 'hint-root'));
  const installDir = path.join(base, 'install');
  fs.mkdirSync(userData, { recursive: true });
  fs.mkdirSync(installDir, { recursive: true });
  fs.writeFileSync(path.join(userData, 'data-root.json'), '{broken json');
  // NSIS FileWriteUTF16LE /BOM output.
  fs.writeFileSync(path.join(installDir, 'data-root.txt'), Buffer.from('\uFEFF' + hintRoot, 'utf16le'));
  const info = paths.resolveWorkspaceRootInfo({
    env: {},
    userDataDir: userData,
    isPackaged: true,
    execPath: path.join(installDir, 'Nexstep.exe'),
  });
  assert.equal(info.root, path.resolve(hintRoot));
  assert.equal(info.source, 'install-hint');
});

test('plain or missing user pointer falls back to validated install hint', (t) => {
  const base = makeTempDir(t);
  const userData = path.join(base, 'user-data');
  const hintRoot = makeWorkspace(path.join(base, 'hint-root'));
  const installDir = path.join(base, 'install');
  fs.mkdirSync(userData, { recursive: true });
  fs.mkdirSync(installDir, { recursive: true });
  fs.writeFileSync(path.join(installDir, 'data-root.txt'), hintRoot);
  const options = { env: {}, userDataDir: userData, isPackaged: true, execPath: path.join(installDir, 'Nexstep.exe') };
  for (const root of [path.join(base, 'plain'), path.join(base, 'missing')]) {
    if (root.endsWith('plain')) fs.mkdirSync(root);
    fs.writeFileSync(path.join(userData, 'data-root.json'), JSON.stringify({ root }));
    const info = paths.resolveWorkspaceRootInfo(options);
    assert.equal(info.root, hintRoot);
    assert.equal(info.source, 'install-hint');
  }
});

test('install hint is rejected unless absolute directory with workspace marker', (t) => {
  const base = makeTempDir(t);
  const userData = path.join(base, 'user-data');
  const installDir = path.join(base, 'install');
  fs.mkdirSync(installDir, { recursive: true });
  const hintFile = path.join(installDir, 'data-root.txt');
  const plainDir = path.join(base, 'plain-dir');
  fs.mkdirSync(plainDir, { recursive: true });
  const options = {
    env: {},
    userDataDir: userData,
    isPackaged: true,
    execPath: path.join(installDir, 'Nexstep.exe'),
  };
  for (const bad of ['relative\\workspace', 'C:relative\\workspace', plainDir, path.join(base, 'missing-dir'), '']) {
    fs.writeFileSync(hintFile, bad);
    const info = paths.resolveWorkspaceRootInfo(options);
    assert.equal(info.root, path.join(userData, 'workspace'));
    assert.equal(info.source, 'user-data');
  }
});

test('packaged app never probes upward for src + .venv and never auto-searches sibling data', (t) => {
  const base = makeTempDir(t);
  fs.mkdirSync(path.join(base, 'src'), { recursive: true });
  fs.mkdirSync(path.join(base, '.venv'), { recursive: true });
  const userData = path.join(base, 'user-data');
  const exeDir = path.join(base, 'nested', 'app', 'win-unpacked');
  fs.mkdirSync(exeDir, { recursive: true });
  // Adjacent legacy data is only used when the installer writes an explicit hint;
  // the application itself must not go looking for it.
  makeWorkspace(path.join(exeDir, '..', 'Nexstep-Data'));
  const info = paths.resolveWorkspaceRootInfo({
    env: {},
    userDataDir: userData,
    isPackaged: true,
    execPath: path.join(exeDir, 'Nexstep.exe'),
  });
  assert.equal(info.root, path.join(userData, 'workspace'));
  assert.equal(info.source, 'user-data');
});

test('install hint is ignored in unpackaged development mode', (t) => {
  const base = makeTempDir(t);
  const userData = path.join(base, 'user-data');
  const installDir = path.join(base, 'dev');
  const hintRoot = makeWorkspace(path.join(base, 'hint-root'));
  fs.mkdirSync(installDir, { recursive: true });
  fs.writeFileSync(path.join(installDir, 'data-root.txt'), hintRoot);
  const info = paths.resolveWorkspaceRootInfo({
    env: {},
    userDataDir: userData,
    isPackaged: false,
    execPath: path.join(installDir, 'electron.exe'),
  });
  assert.equal(info.root, path.join(userData, 'workspace'));
  assert.equal(info.source, 'user-data');
});

test('legacy portable env compatibility supports Job-auto-Data and Nexstep-Data without scanning', (t) => {
  const base = makeTempDir(t);
  const userData = path.join(base, 'user-data');
  const portableDir = path.join(base, 'portable');
  fs.mkdirSync(portableDir, { recursive: true });
  const jobAutoData = makeWorkspace(path.join(portableDir, 'Job-auto-Data'));
  let info = paths.resolveWorkspaceRootInfo({
    env: { PORTABLE_EXECUTABLE_DIR: portableDir },
    userDataDir: userData,
    isPackaged: true,
    execPath: path.join(portableDir, 'Nexstep.exe'),
  });
  assert.equal(info.root, path.resolve(jobAutoData));
  assert.equal(info.source, 'legacy-portable');

  const portableDir2 = path.join(base, 'portable2');
  const nexstepData = makeWorkspace(path.join(portableDir2, 'Nexstep-Data'));
  fs.mkdirSync(portableDir2, { recursive: true });
  info = paths.resolveWorkspaceRootInfo({
    env: { PORTABLE_EXECUTABLE_DIR: portableDir2 },
    userDataDir: userData,
    isPackaged: true,
    execPath: path.join(portableDir2, 'Nexstep.exe'),
  });
  assert.equal(info.root, path.resolve(nexstepData));
  assert.equal(info.source, 'legacy-portable');

  info = paths.resolveWorkspaceRootInfo({
    env: {},
    userDataDir: userData,
    isPackaged: true,
    execPath: path.join(portableDir, 'Nexstep.exe'),
  });
  assert.equal(info.root, path.join(userData, 'workspace'));
});

test('workspace marker validation and pointer JSON shape', (t) => {
  const base = makeTempDir(t);
  const markerRoot = makeWorkspace(path.join(base, 'marked'), path.join('config', 'user_config.yaml'));
  assert.equal(paths.hasWorkspaceMarker(markerRoot), true);
  assert.equal(paths.hasWorkspaceMarker(base), false);
  assert.equal(paths.hasWorkspaceMarker('relative/path'), false);
  const userData = path.join(base, 'user-data');
  fs.mkdirSync(userData, { recursive: true });
  fs.writeFileSync(path.join(userData, 'data-root.json'), JSON.stringify({ data_root: markerRoot }));
  assert.equal(paths.readUserPointer(userData), path.resolve(markerRoot));
  fs.writeFileSync(path.join(userData, 'data-root.json'), JSON.stringify({ root: 'relative' }));
  assert.equal(paths.readUserPointer(userData), null);
});

test('health payload must report the db inside the current workspace', (t) => {
  const base = makeTempDir(t);
  const workspace = makeWorkspace(path.join(base, 'workspace'));
  const expectedDb = path.join(workspace, 'data', 'job_agent.db');
  assert.equal(paths.workspaceDbPath(workspace), expectedDb);
  assert.equal(paths.isHealthForWorkspace({ status: 'ok', db: expectedDb }, workspace), true);
  assert.equal(paths.isHealthForWorkspace(JSON.stringify({ status: 'ok', db: expectedDb }), workspace), true);
  assert.equal(paths.isHealthForWorkspace({ status: 'ok', db: path.join(base, 'other', 'data', 'job_agent.db') }, workspace), false);
  assert.equal(paths.isHealthForWorkspace({ db: expectedDb }, workspace), false);
  assert.equal(paths.isHealthForWorkspace({ status: 'degraded', db: expectedDb }, workspace), false);
  assert.equal(paths.isHealthForWorkspace({ status: 'ok', db: 'relative/data/job_agent.db' }, workspace), false);
  assert.equal(paths.isHealthForWorkspace('not json', workspace), false);
  assert.equal(paths.isHealthForWorkspace({ status: 'ok', db: expectedDb }, ''), false);
});
