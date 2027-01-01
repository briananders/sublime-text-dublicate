import * as path from 'path';
import * as fs from 'fs';
import * as os from 'os';
import { runTests } from '@vscode/test-electron';

/** Run the packaged extension tests in a downloaded VS Code development host. */
async function main(): Promise<void> {
  // Repository paths can exceed macOS's Unix socket limit; isolate the host in a short temporary profile.
  const testProfile = fs.mkdtempSync(path.join(os.tmpdir(), 'sdt-'));
  try {
    // The folder containing the Extension Manifest package.json
    // Passed to `--extensionDevelopmentPath`
    const extensionDevelopmentPath = path.resolve(__dirname, '../../');

    // The path to the extension test script
    // Passed to --extensionTestsPath
    const extensionTestsPath = path.resolve(__dirname, './suite/index');

    // Download VS Code, unzip it and run the integration test
    await runTests({
      extensionDevelopmentPath,
      extensionTestsPath,
      launchArgs: [
        '--user-data-dir',
        testProfile,
        '--extensions-dir',
        path.join(testProfile, 'extensions'),
      ],
    });
  } catch {
    // eslint-disable-next-line no-console
    console.error('Failed to run tests');
    process.exitCode = 1;
  } finally {
    fs.rmSync(testProfile, { recursive: true, force: true });
  }
}

main();
