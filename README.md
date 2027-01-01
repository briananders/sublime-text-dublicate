# Sublime Text Duplicate for VSCode

Mirrors Sublime Text's duplicate behavior in VS Code:

- **With selection** — duplicates the selected text inline
- **Without selection** — duplicates the entire current line
- Multiple empty cursors on one line produce one copy of that line. Selections still duplicate independently, even on a line that also has an empty cursor.

## Usage

Press `⌘+Shift+D` (Mac) or `Ctrl+Shift+D` (Windows/Linux) to duplicate text.

You can also run it from the command palette (`⌘+Shift+P` / `Ctrl+Shift+P`): search for **Sublime Duplicate Text**.

![Sublime Duplicate Text](images/example.gif)

## Keybindings

This extension registers the following shortcut automatically:

```json
[
  {
    "mac": "cmd+shift+d",
    "key": "ctrl+shift+d",
    "command": "sublime-duplicate-text.duplicateText",
    "when": "editorTextFocus"
  }
]
```

The command edits the active document in a single undo step. It reads the selected text and lines through VS Code and does not send document content to a service or write it to a separate file.

## Development

### Prerequisites

- Node.js 22.x or 26.x (run `nvm use` for the local default)
- npm

### Setup

```bash
npm install        # Install dependencies
npm run compile    # Compile TypeScript
npm run watch      # Watch mode
npm test           # Compile, check VSIX contents and command contracts, then launch VS Code
npm run package    # Produce the local VSIX
npm run lint       # Lint
npm run format     # Format
```

### Project Structure

```
.
├── src/              # TypeScript source files
│   └── test/         # Test suite
├── out/              # Compiled JavaScript (gitignored)
├── .github/          # CI/CD workflows
└── package.json      # Extension manifest
```

## Contributing

Contributions are welcome! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## Version History

See [CHANGELOG.md](CHANGELOG.md) for detailed version history.

## License

MIT — Copyright (c) 2017 Brian Anders

Versioning and automated deployment are documented in [DEPLOYMENT.md](DEPLOYMENT.md). Install the local commit hooks after cloning with `python3 scripts/version.py --install`. Tested main commits publish through `.github/workflows/publish.yml` once the documented account and runner prerequisites are configured.


The required local, CI and exact-revision publishing gate is `bash scripts/check.sh`. AGENTS.md requires regression-first TDD, descriptive function comments, simple domain names, preserved assertions, and current README.md and MEMORY.md. The source gate rejects uncommented named functions and requires both documents in a code-changing diff; it checks presence, not the truth of documentation or comment quality. Install tracked hooks in each clone with `python3 scripts/version.py --install`. Use `QUALITY_BASE=<base-commit> bash scripts/check.sh` to check documentation continuity for a revision range. Keep coverage floors intact and add meaningful failure and output assertions when changing behavior.

Use Node 22 or 26 and run `npm ci`, then `bash scripts/check.sh`. It runs release-policy tests, dependency audit, ESLint, Prettier, compilation, profile-cleanup tests, compiled-command contract tests and the real VS Code Electron suite. Linux CI uses `xvfb-run -a bash scripts/check.sh`. The command module enforces 100% line, branch and function coverage independently of the editor-host integration suite.


The command resolves after its editor edit completes. Selected text, reversed selections, Unicode, multiple cursors, empty lines and LF/CRLF documents retain their exact text semantics; the edit can be undone in one step. If the editor rejects or fails the edit, the command reports that failure without waiting for notification dismissal.

The packaging checks in `npm run test:runner` fail if the VSIX would include compiled tests, source maps or any Markdown file other than this README.

For offline checks after installing dependencies, run `npm run compile`, `npm run test:runner` and `npm run test:unit`. The full host suite needs a usable desktop session or Xvfb on Linux. It can download VS Code when a compatible installation is missing.
