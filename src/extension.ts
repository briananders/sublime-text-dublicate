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
  return editor.selections.map((selection) => {
    if (selection.isEmpty) {
      const line = editor.document.lineAt(selection.start.line);
      return { position: line.range.end, text: lineEnding + line.text };
    }
    return { position: selection.start, text: editor.document.getText(selection) };
  });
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
