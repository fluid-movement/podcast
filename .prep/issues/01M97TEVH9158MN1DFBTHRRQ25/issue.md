---
title: 'TUI publish flow: unpublished changes, guard, readable errors'
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
depends_on:
  - 01M97TEVFG6PTH2EGKHKW1WSEH
---

The TUI publish flow must be clear and safe. Decision in knowledge: the TUI shows unpublished changes; publishing stays a key press (no auto-publish).

- Show the number of unpublished feed changes (new / changed / removed episodes, from the CLI's unpublished-changes JSON) in the lesson list header or footer, with the hint "p publish". Refresh it after renders finish, after publish and on `u`.
- While a publish runs, `p` does nothing but say a publish is already running; the footer shows "publishing ...".
- Publish errors (multi-line: config problems, rclone stderr) never break the layout: show the first line in the status line and keep the full text viewable (e.g. a key to show details, or a details pane), consistent with how the TUI shows other long text.
- Publishing 0 episodes is shown as a warning, not a plain success.
- After publish, lesson statuses refresh.
- The publish command has a generous timeout (e.g. 30 minutes) so a stuck rclone cannot hang the TUI forever; a timeout is shown as an error.
- Format rules stay in the Python CLI: the TUI only runs `podcast ... --json` and displays.

## Open questions
