'use strict';

const fs = require('fs');
const path = require('path');

const INSTALL_HINT_FILENAME = 'data-root.txt';
const USER_POINTER_FILENAME = 'data-root.json';

function isNonEmptyString(value) {
  return typeof value === 'string' && value.trim() !== '';
}

function normalizeAbsolutePath(value) {
  if (typeof value !== 'string') return null;
  let raw = value.trim();
  if (!raw) return null;
  if (raw.length >= 2 && raw[0] === '"' && raw[raw.length - 1] === '"') {
    raw = raw.slice(1, -1).trim();
  }
  if (!raw || !path.isAbsolute(raw)) return null;
  return path.resolve(raw);
}

function decodeTextBuffer(buffer) {
  const buf = Buffer.isBuffer(buffer) ? buffer : Buffer.from(String(buffer == null ? '' : buffer), 'utf8');
  if (buf.length >= 2 && buf[0] === 0xff && buf[1] === 0xfe) {
    return buf.slice(2).toString('utf16le');
  }
  if (buf.length >= 3 && buf[0] === 0xef && buf[1] === 0xbb && buf[2] === 0xbf) {
    return buf.slice(3).toString('utf8');
  }
  // NSIS Unicode builds write UTF-16LE (with BOM via FileWriteUTF16LE /BOM).
  // Also tolerate BOM-less UTF-16LE files produced by hand-edited Windows tools.
  if (buf.length >= 4 && buf[1] === 0x00 && buf[3] === 0x00) {
    return buf.toString('utf16le');
  }
  return buf.toString('utf8');
}

function readTextFile(filePath) {
  try {
    return decodeTextBuffer(fs.readFileSync(filePath));
  } catch {
    return null;
  }
}

function parsePointerText(text) {
  let raw = String(text == null ? '' : text).replace(/^\uFEFF/, '').replace(/\u0000/g, '').trim();
  if (!raw) return null;
  if (raw.startsWith('{')) {
    try {
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return null;
      const candidate = parsed.root != null
        ? parsed.root
        : parsed.workspace != null
          ? parsed.workspace
          : parsed.data_root != null
            ? parsed.data_root
            : parsed.dataRoot != null
              ? parsed.dataRoot
              : parsed.path;
      if (typeof candidate !== 'string') return null;
      raw = candidate.trim();
    } catch {
      return null;
    }
  }
  if (raw.length >= 2 && ((raw[0] === '"' && raw[raw.length - 1] === '"') || (raw[0] === "'" && raw[raw.length - 1] === "'"))) {
    raw = raw.slice(1, -1).trim();
  }
  if (!raw || /[\r\n]/.test(raw)) return null;
  return raw;
}

function resolveConfigFile(input, filename) {
  if (typeof input !== 'string' || input.trim() === '') return null;
  const candidate = input.trim();
  if (path.basename(candidate).toLowerCase() === filename.toLowerCase()) return candidate;
  try {
    if (fs.statSync(candidate).isFile()) return candidate;
  } catch {
    // Directory may not exist yet; treat it as a directory and append filename.
  }
  return path.join(candidate, filename);
}

function readUserPointer(userDataDirOrFile) {
  const file = resolveConfigFile(userDataDirOrFile, USER_POINTER_FILENAME);
  if (!file) return null;
  const text = readTextFile(file);
  if (text == null) return null;
  const pointer = parsePointerText(text);
  if (!pointer) return null;
  return normalizeAbsolutePath(pointer);
}

function hasWorkspaceMarker(root) {
  const resolved = normalizeAbsolutePath(root);
  if (!resolved) return false;
  try {
    if (!fs.statSync(resolved).isDirectory()) return false;
  } catch {
    return false;
  }
  const markers = [
    path.join(resolved, 'data', 'job_agent.db'),
    path.join(resolved, 'config', 'user_config.yaml'),
    path.join(resolved, '.nexstep-workspace'),
  ];
  return markers.some((marker) => {
    try {
      return fs.existsSync(marker);
    } catch {
      return false;
    }
  });
}

function readInstallHint(installDirOrFile) {
  const file = resolveConfigFile(installDirOrFile, INSTALL_HINT_FILENAME);
  if (!file) return null;
  const text = readTextFile(file);
  if (text == null) return null;
  const pointer = parsePointerText(text);
  if (!pointer) return null;
  const root = normalizeAbsolutePath(pointer);
  if (!root) return null;
  if (!hasWorkspaceMarker(root)) return null;
  return root;
}

function resolveWorkspaceRootInfo(options = {}) {
  const env = options.env || process.env;
  const userDataInput = options.userDataDir || options.userData;
  const userDataDir = isNonEmptyString(userDataInput) ? path.resolve(String(userDataInput).trim()) : null;

  const envRootRaw = typeof env.JOB_AUTO_ROOT === 'string' ? env.JOB_AUTO_ROOT.trim() : '';
  if (envRootRaw) {
    return { root: path.resolve(envRootRaw), source: 'env' };
  }

  if (userDataDir) {
    const pointer = readUserPointer(userDataDir);
    if (pointer && hasWorkspaceMarker(pointer)) return { root: pointer, source: 'user-pointer' };
  }

  const installDir = options.installDir
    ? String(options.installDir)
    : (options.isPackaged && isNonEmptyString(options.execPath) ? path.dirname(String(options.execPath)) : null);
  if (installDir) {
    const hint = readInstallHint(installDir);
    if (hint) return { root: hint, source: 'install-hint' };
  }

  // Legacy portable compatibility: the old portable launcher explicitly provided
  // PORTABLE_EXECUTABLE_DIR. We only honor that env pointer; we never scan disks.
  const portableDirRaw = typeof env.PORTABLE_EXECUTABLE_DIR === 'string' ? env.PORTABLE_EXECUTABLE_DIR.trim() : '';
  if (portableDirRaw) {
    try {
      if (fs.statSync(portableDirRaw).isDirectory()) {
        const portableDir = path.resolve(portableDirRaw);
        const fixedCandidates = ['Job-auto-Data', 'Nexstep-Data'];
        for (const name of fixedCandidates) {
          const candidate = path.join(portableDir, name);
          try {
            if (fs.statSync(candidate).isDirectory()) {
              return { root: candidate, source: 'legacy-portable' };
            }
          } catch {
            // Fixed candidate does not exist; keep checking only the next fixed name.
          }
        }
        return {
          root: path.join(portableDir, 'Job-auto-Data'),
          source: 'legacy-portable',
        };
      }
    } catch {
      // Ignore a stale portable env variable.
    }
  }

  if (!userDataDir) {
    throw new Error('userDataDir is required to resolve the default workspace');
  }
  return { root: path.join(userDataDir, 'workspace'), source: 'user-data' };
}

function resolveWorkspaceRoot(options = {}) {
  return resolveWorkspaceRootInfo(options).root;
}

function workspaceDbPath(root) {
  const resolved = normalizeAbsolutePath(root) || path.resolve(String(root == null ? '' : root));
  return path.join(resolved, 'data', 'job_agent.db');
}

function canonicalPathForCompare(filePath, platform) {
  let resolved;
  try {
    resolved = typeof fs.realpathSync.native === 'function' ? fs.realpathSync.native(filePath) : fs.realpathSync(filePath);
  } catch {
    resolved = path.resolve(filePath);
  }
  return platform === 'win32' ? resolved.toLowerCase() : resolved;
}

function isHealthForWorkspace(payload, root, options = {}) {
  if (!isNonEmptyString(root)) return false;
  try {
    const data = typeof payload === 'string' ? JSON.parse(payload) : payload;
    if (!data || typeof data !== 'object' || Array.isArray(data)) return false;
    if (data.status !== 'ok') return false;
    if (typeof data.db !== 'string' || data.db.trim() === '') return false;
    const reportedDb = data.db.trim();
    if (!path.isAbsolute(reportedDb)) return false;
    const platform = options.platform || process.platform;
    const expected = workspaceDbPath(root);
    return canonicalPathForCompare(reportedDb, platform) === canonicalPathForCompare(expected, platform);
  } catch {
    return false;
  }
}

module.exports = {
  INSTALL_HINT_FILENAME,
  USER_POINTER_FILENAME,
  decodeTextBuffer,
  parsePointerText,
  hasWorkspaceMarker,
  readUserPointer,
  readInstallHint,
  resolveWorkspaceRootInfo,
  resolveWorkspaceRoot,
  resolveUserDataRoot: resolveWorkspaceRoot,
  workspaceDbPath,
  isHealthForWorkspace,
  isBackendHealthForWorkspace: isHealthForWorkspace,
};
