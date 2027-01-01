import * as assert from 'assert';
import * as vscode from 'vscode';

suite('Extension Test Suite', () => {
  vscode.window.showInformationMessage('Start all tests.');

  // Startup activation can finish after the test host starts; await it before checking commands.
  suiteSetup(async () => {
    const extension = vscode.extensions.getExtension('brian-anders.sublime-duplicate-text');
    assert.ok(extension, 'The extension must be installed in the test host');
    await extension.activate();
  });

  test('Extension should be present', () => {
    assert.ok(vscode.extensions.getExtension('brian-anders.sublime-duplicate-text'));
  });

  test('Should register duplicateText command', async () => {
    const commands = await vscode.commands.getCommands(true);
    assert.strictEqual(
      commands.includes('sublime-duplicate-text.duplicateText'),
      true,
      'Command should be registered'
    );
  });
});
