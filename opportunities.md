Make repeat duplication predictable first. After the first command, select the newly inserted range so a second invocation can repeat it. Verify cursor direction on reversed selections and confirm a single undo restores every cursor and line ending.

Add an editor-host stress fixture with hundreds of carets across a minified file. Measure edit latency and the number of whole-line reads separately so a slowdown can be attributed to command planning or editor rendering.

Add a compatibility job for the oldest supported VS Code version. Exercise command activation from a cold start, an untitled document and a read-only editor using the same packaged artifact as the current stable build.
