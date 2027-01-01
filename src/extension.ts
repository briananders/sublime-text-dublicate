import {
  commands,
  EndOfLine,
  window,
  type ExtensionContext,
  type Position,
  type TextEditor,
} from 'vscode';

interface DuplicationEdit {
  position: Position;
  text: string;
}

/** Plan inserts from the unchanged document so multiple selections share one consistent snapshot. */
function planDuplicationEdits(editor: TextEditor): DuplicationEdit[] {
  let lineEnding = '\n';
  if (editor.document.eol === EndOfLine.CRLF) lineEnding = '\r\n';
  const edits: DuplicationEdit[] = [];
  const copiedLines = new Set<number>();
  for (const selection of editor.selections) {
    if (!selection.isEmpty) {
      edits.push({ position: selection.start, text: editor.document.getText(selection) });
      continue;
    }
    // A column of carets can share a long line. Read and insert that line only once.
    const lineNumber = selection.start.line;
    if (copiedLines.has(lineNumber)) continue;
    copiedLines.add(lineNumber);
    const line = editor.document.lineAt(lineNumber);
    edits.push({ position: line.range.end, text: lineEnding + line.text });
  }
  return edits;
}

/** Complete one undoable edit before the public command resolves, reporting rejected edits explicitly. */
async function duplicateText(): Promise<void> {
  const editor = window.activeTextEditor;
  if (!editor) return;
  try {
    const edits = planDuplicationEdits(editor);
    const succeeded = await editor.edit((builder) => {
      for (const edit of edits) builder.insert(edit.position, edit.text);
    });
    if (!succeeded) void window.showErrorMessage('Failed to duplicate text');
  } catch (error: unknown) {
    let message = String(error);
    if (error instanceof Error) message = error.message;
    void window.showErrorMessage(`Error duplicating text: ${message}`);
  }
}

/** Register the awaitable command and let the host own its disposable lifecycle. */
export function activate(context: ExtensionContext): void {
  const registeredCommand = commands.registerCommand(
    'sublime-duplicate-text.duplicateText',
    duplicateText
  );
  context.subscriptions.push(registeredCommand);
}

/** No external resources survive disposal of the command registration. */
export function deactivate(): void {}
