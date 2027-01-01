const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { test } = require('node:test');

/** Exercise the compiled harness while substituting only the external VS Code process. */
function checkProfileCleanup(shouldFail) {
  const temporaryDirectory = fs.mkdtempSync(path.join(os.tmpdir(), 'sdt-runner-'));
  const optionsPath = path.join(temporaryDirectory, 'options.json');
  try {
    const program = `
      const fs = require('node:fs');
      const modulePath = require.resolve('@vscode/test-electron');
      require.cache[modulePath] = {
        id: modulePath,
        filename: modulePath,
        loaded: true,
        exports: {
          runTests: async (options) => {
            fs.writeFileSync(process.env.TEST_OPTIONS_PATH, JSON.stringify(options));
            if (process.env.TEST_HOST_FAILURE === '1') {
              throw new Error('Simulated VS Code host failure');
            }
          }
        }
      };
      require('./out/test/runTest.js');
    `;
    let expectedStatus = 0;
    let failureFlag = '0';
    if (shouldFail) {
      expectedStatus = 1;
      failureFlag = '1';
    }
    const result = spawnSync(process.execPath, ['-e', program], {
      cwd: path.resolve(__dirname, '..'),
      env: { ...process.env, TEST_OPTIONS_PATH: optionsPath, TEST_HOST_FAILURE: failureFlag },
      encoding: 'utf8',
    });
    assert.equal(result.status, expectedStatus, result.stderr);
    const options = JSON.parse(fs.readFileSync(optionsPath, 'utf8'));
    const profile = options.launchArgs[1];
    assert.equal(options.launchArgs[0], '--user-data-dir');
    assert.equal(options.launchArgs[2], '--extensions-dir');
    assert.equal(options.launchArgs[3], path.join(profile, 'extensions'));
    assert.ok(Buffer.byteLength(path.join(profile, '1.14-main.sock')) <= 103);
    assert.equal(fs.existsSync(profile), false, 'Temporary profiles must be removed on either outcome');
  } finally {
    fs.rmSync(temporaryDirectory, { recursive: true, force: true });
  }
}

// Successful hosts must release their temporary profile and extension directory.
test('cleans a short isolated profile after successful extension tests', () => checkProfileCleanup(false));

// Host failure must preserve its failing exit status while still cleaning up.
test('cleans the profile and preserves failure when the extension host rejects', () => checkProfileCleanup(true));

// The legacy entry point must delegate to the maintained implementation instead of drifting.
test('legacy CommonJS entry point uses the compiled extension', () => {
  const vm = require('node:vm');
  const extensionPath = path.resolve(__dirname, '../extension.js');
  const maintainedExports = { activate() {}, deactivate() {} };
  const legacyModule = { exports: {} };
  vm.runInNewContext(fs.readFileSync(extensionPath, 'utf8'), {
    module: legacyModule,
    exports: legacyModule.exports,
    require(specifier) {
      assert.equal(specifier, './out/extension.js');
      return maintainedExports;
    },
  });
  assert.equal(legacyModule.exports, maintainedExports);
});

/** Query the installed packaging tool with the same ignore rules used for the VSIX. */
function packagedFiles() {
  const cli = path.resolve(__dirname, '../node_modules/@vscode/vsce/vsce');
  const result = spawnSync(process.execPath, [cli, 'ls', '--no-dependencies'], {
    encoding: 'utf8',
    // A stuck packaging tool must fail the gate instead of hanging it.
    timeout: 60_000,
  });
  assert.ifError(result.error);
  assert.equal(result.status, 0, result.stderr);
  return result.stdout.trim().split(/\r?\n/);
}

// Inspect the publishing tool's actual inclusion list after compilation.
test('ships the extension without test executables or source maps', () => {
  const entries = packagedFiles();
  assert.ok(entries.includes('out/extension.js'));
  assert.deepEqual(entries.filter(name => name.startsWith('out/test/') || name.endsWith('.map')), []);
});

// Repository notes are for maintainers; the README is the only document users should receive.
test('ships no internal documentation', () => {
  const documents = packagedFiles().filter(name => name.toLowerCase().endsWith('.md'));
  assert.deepEqual(documents, ['README.md']);
});

// The VSIX must carry the same license and ownership already declared to users.
test('includes the declared license notice in the extension package', () => {
  const root = path.resolve(__dirname, '..');
  const manifest = JSON.parse(fs.readFileSync(path.join(root, 'package.json'), 'utf8'));
  const readme = fs.readFileSync(path.join(root, 'README.md'), 'utf8');
  assert.ok(packagedFiles().includes('LICENSE'));
  const license = fs.readFileSync(path.join(root, 'LICENSE'), 'utf8');
  // This works because MIT's identifier matches its title; "Apache-2.0", for example, would not.
  assert.ok(license.startsWith(manifest.license + ' License'));
  const notice = license.match(/^Copyright .+$/m);
  assert.ok(notice && readme.includes(notice[0]));
});
