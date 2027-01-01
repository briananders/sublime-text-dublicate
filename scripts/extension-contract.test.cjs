const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

/** Evaluate the compiled entry point with one explicitly controlled VS Code boundary. */
function loadExtension(stub) {
  const compiledPath = path.resolve(__dirname, '../out/extension.js');
  const extensionModule = { exports: {} };
  vm.runInNewContext(fs.readFileSync(compiledPath, 'utf8'), {
    exports: extensionModule.exports,
    module: extensionModule,
    Error,
    require(specifier) {
      assert.equal(specifier, 'vscode');
      return stub;
    },
  }, { filename: compiledPath });
  return extensionModule.exports;
}

/** Register a real compiled command against a fake host, exposing observable inserts and errors. */
function fixture({ active = true, success = true, error, empty = false, crlf = false } = {}) {
  const inserts = [];
  const errors = [];
  let command;
  const editor = {
    selections: [{ isEmpty: empty, start: { line: 0, character: 0 } }],
    document: {
      eol: 1,
      lineAt() { return { text: 'line', range: { end: { line: 0, character: 4 } } }; },
      getText() { return 'selection'; },
    },
    async edit(callback) {
      if (error !== undefined) throw error;
      callback({ insert(position, text) { inserts.push({ position, text }); } });
      return success;
    },
  };
  if (crlf) editor.document.eol = 2;
  const stub = {
    EndOfLine: { LF: 1, CRLF: 2 },
    commands: { registerCommand(identifier, handler) { assert.equal(identifier, 'sublime-duplicate-text.duplicateText'); command = handler; return { dispose() {} }; } },
    window: { activeTextEditor: undefined, showErrorMessage(message) { errors.push(message); return Promise.resolve(undefined); } },
  };
  if (active) stub.window.activeTextEditor = editor;
  const extension = loadExtension(stub);
  const context = { subscriptions: [] };
  extension.activate(context);
  assert.equal(context.subscriptions.length, 1);
  extension.deactivate();
  return { execute: () => command(), inserts, errors, editor };
}

// No-editor calls are a defined no-op, including the lack of error notifications.
test('no active editor leaves the document and notification channel untouched', async () => {
  const state = fixture({ active: false });
  await state.execute();
  assert.equal(state.inserts.length, 0);
  assert.equal(state.errors.length, 0);
});

// Awaiting the command must observe its complete transaction, rather than a background edit.
test('returns only after a selected-text insert completes', async () => {
  const state = fixture();
  await state.execute();
  assert.equal(state.inserts[0].text, 'selection');
  assert.equal(state.errors.length, 0);
});

// Both supported line endings must be chosen from the current document's own representation.
for (const [crlf, expected] of [[false, '\nline'], [true, '\r\nline']]) {
  test(`duplicates unselected lines with the requested line ending: ${crlf}`, async () => {
    const state = fixture({ empty: true, crlf });
    await state.execute();
    assert.equal(state.inserts[0].text, expected);
  });
}

// Rejected edits must not be mistaken for success or become unhandled promise rejections.
test('reports an edit rejected by the host', async () => {
  const state = fixture({ success: false });
  await state.execute();
  assert.deepEqual(state.errors, ['Failed to duplicate text']);
});

// A host exception and a non-Error rejection must both become clear user-visible failures.
for (const [error, expected] of [[new Error('editor closed'), 'editor closed'], ['read-only', 'read-only']]) {
  test(`reports a thrown edit failure: ${expected}`, async () => {
    const state = fixture({ error });
    await state.execute();
    assert.equal(state.inserts.length, 0);
    assert.deepEqual(state.errors, [`Error duplicating text: ${expected}`]);
  });
}

// Empty cursors sharing a line must read and insert that line once, without dropping selections.
test('coalesces empty cursors by line while retaining inline selections', async () => {
  const state = fixture({ crlf: true });
  const cursors = Array.from({ length: 4 }, (_, character) => ({
    isEmpty: true, start: { line: 0, character },
  }));
  state.editor.selections.push(...cursors, { isEmpty: true, start: { line: 1, character: 0 } });
  const reads = [];
  state.editor.document.lineAt = (line) => {
    reads.push(line);
    return { text: 'line' + line, range: { end: { line, character: 5 } } };
  };
  await state.execute();
  assert.deepEqual(reads, [0, 1]);
  assert.deepEqual(state.inserts.map(edit => edit.text), ['selection', '\r\nline0', '\r\nline1']);
  assert.deepEqual(state.errors, []);
});
