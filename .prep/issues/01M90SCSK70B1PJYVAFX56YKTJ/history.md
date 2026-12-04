- 2026-12-04T15:05:05Z edited by claude-code: depends_on

- 2026-12-04T15:44:37Z edited by claude-code: depends_on

- 2026-12-04T15:44:37Z edited by claude-code: depends_on

- 2026-12-04T15:44:37Z claude-code: Dependency on render (01M90RK5Y3S9VWXJ0GSEZ7V657) removed: render code is committed (bc. this builds on render.py's code, not on its end-to-end audio check, which waits on a slow model download).

- 2026-12-04T15:46:32Z claude-code: Implemented, ready for check: added config/set/preview commands, voice list --json, render --progress-json events (render.py emit hooks, project.py config_report/set_values) and pytest tests in tests/test_machine_interface.py (8 pass).

- 2026-12-04T15:47:04Z claude-code: Implemented, ready for check: added config/set/preview commands, voice list --json, render --progress-json events, set preserves comments via ruamel.yaml round-trip, pytest tests in tests/test_machine_interface.py pass.
