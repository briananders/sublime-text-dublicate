import * as assert from 'assert';
import * as vscode from 'vscode';

const commandId = 'sublime-duplicate-text.duplicateText';

/** Open an untitled fixture and select exact positions before executing the public command. */
async function duplicateFixture(
  content: string,
  selections: readonly vscode.Selection[],
  endOfLine = vscode.EndOfLine.LF
): Promise<string> {
  const document = await vscode.workspace.openTextDocument({ content });
  const editor = await vscode.window.showTextDocument(document);
  await editor.edit((builder) => builder.setEndOfLine(endOfLine));
  editor.selections = [...selections];
  await vscode.commands.executeCommand(commandId);
  return document.getText();
}

suite('Duplication input and output contracts', () => {
  // Activation is a test precondition; startup timing must not decide the expected text.
  suiteSetup(async () => {
    const extension = vscode.extensions.getExtension('brian-anders.sublime-duplicate-text');
    assert.ok(extension);
    await extension.activate();
  });

  // Close only the untitled fixture editors created by this suite.
  teardown(async () => {
    await vscode.commands.executeCommand('workbench.action.revertAndCloseActiveEditor');
  });

  test('duplicates only the selected substring', async () => {
    assert.strictEqual(
      await duplicateFixture('const nebula = 42;', [new vscode.Selection(0, 6, 0, 12)]),
      'const nebulanebula = 42;'
    );
  });

  test('duplicates a multiline selection without adding an extra newline', async () => {
    assert.strictEqual(
      await duplicateFixture('red\nblue', [new vscode.Selection(0, 1, 1, 2)]),
      'red\nbled\nblue'
    );
  });

  test('duplicates the current line with no selection', async () => {
    assert.strictEqual(
      await duplicateFixture('first\nsecond', [new vscode.Selection(0, 2, 0, 2)]),
      'first\nfirst\nsecond'
    );
  });

  test('duplicates each line once when empty cursors share a line', async () => {
    assert.strictEqual(
      await duplicateFixture('north\nsouth', [
        new vscode.Selection(0, 1, 0, 1),
        new vscode.Selection(0, 4, 0, 4),
        new vscode.Selection(1, 2, 1, 2),
      ]),
      'north\nnorth\nsouth\nsouth'
    );
  });

  test('duplicates both the line and the selection when they share a line', async () => {
    assert.strictEqual(
      await duplicateFixture('red blue', [
        new vscode.Selection(0, 1, 0, 1),
        new vscode.Selection(0, 4, 0, 8),
      ]),
      'red blueblue\nred blue'
    );
  });

  // Both copies insert at the end of line 0, so only the edit order decides the result.
  test('keeps cursor order when a line copy and a selection copy share a position', async () => {
    assert.strictEqual(
      await duplicateFixture('ab\ncd', [
        new vscode.Selection(0, 0, 0, 0),
        new vscode.Selection(0, 2, 1, 1),
      ]),
      'ab\nab\nc\ncd'
    );
  });

  test('preserves CRLF line endings', async () => {
    assert.strictEqual(
      await duplicateFixture(
        'first\r\nsecond',
        [new vscode.Selection(0, 0, 0, 0)],
        vscode.EndOfLine.CRLF
      ),
      'first\r\nfirst\r\nsecond'
    );
  });

  test('duplicates an empty document into two empty lines', async () => {
    assert.strictEqual(await duplicateFixture('', [new vscode.Selection(0, 0, 0, 0)]), '\n');
  });

  test('handles independent selections in one transaction', async () => {
    assert.strictEqual(
      await duplicateFixture('red blue', [
        new vscode.Selection(0, 0, 0, 3),
        new vscode.Selection(0, 4, 0, 8),
      ]),
      'redred blueblue'
    );
  });

  test('normalizes a reversed selection and preserves Unicode', async () => {
    assert.strictEqual(
      await duplicateFixture('🌌星', [new vscode.Selection(0, 3, 0, 0)]),
      '🌌星🌌星'
    );
  });

  test('supports undo as one edit transaction', async () => {
    await duplicateFixture('source', [new vscode.Selection(0, 0, 0, 6)]);
    await vscode.commands.executeCommand('undo');
    assert.strictEqual(vscode.window.activeTextEditor?.document.getText(), 'source');
  });
});
