# Module "Shutdown Claude Orca" (optional)

Needed only on **Windows** and only by those who work with AI through the program **Orca**.
Others do not need the module. Start nothing from this folder without a separate consent.

## What it does
- Closes the agents (Claude, Codex, Gemini and their service programs) when the Orca window has been closed for more than 45 s.
- Completely turns off the apps Claude, ChatGPT/Codex and Antigravity if they have no window left.
- If the person wants it, turns off telemetry (sending statistics) in Claude Code and Codex.
- If the person wants it, turns on three privacy policies of Chrome.

## Why the agents stay without the module
- Orca keeps a background service of terminals, `daemon-entry.js`, so that sessions go on after a restart.
- The agents are child processes of this service, so they keep working after the window is closed.

## Files
| File | What it does |
|---|---|
| `watchdog.ps1` | The watchdog. The Orca window has been closed for more than 45 s → closes the service and the agents. |
| `install.ps1` | Sets the scheduler task `Claude Orca Shutdown` (at sign-in to Windows). `-Uninstall` takes it off. |
| `winvis.ps1` | Finds the visible windows of a process (a minimized window counts as open too). |
| `privacy.ps1` | Telemetry off. `-Check` shows, `-Undo` brings everything back as it was. |
| `chrome-policy.ps1` | Policies of Chrome: location forbidden, WebRTC without addresses of the home network, no work in the background. `-Check`, `-Undo`. |
| `status.ps1` | The check "does everything work". Only reads. |
| `tests\` | Tests on fake processes and copies of settings. They do not touch the real Orca and agents. |

## Order of the installation (for the AI assistant)
Every step is a separate consent of the person. The answer "no" at any step — stop, do not do the rest.
1. Make sure the person has Windows and Orca. If not, the module is not needed, finish.
2. Explain the drawback: the watchdog breaks the agents off in the middle of a word, unsaved work of the agents is lost.
3. Copy the folder of the module to a permanent place (not a temporary folder and not "Downloads").
4. Ask about background tasks of the person (bots, VPN, backups) that must not be closed.
   Write them into `protect.txt` in the permanent folder beside the scripts: one regular expression per line, `#` is a comment.
5. Run the tests: `powershell -ExecutionPolicy Bypass -File tests\test_watchdog.ps1`. The result has to be `FAIL 0`.
6. With consent: `powershell -ExecutionPolicy Bypass -File install.ps1`.
7. If the person wants it, with a separate consent: `privacy.ps1` (changes the user variables of Windows and `config.toml` of Codex).
   Before that: `powershell -ExecutionPolicy Bypass -File tests\test_privacy.ps1` (Python 3.11+ is needed).
8. If the person wants it, with a separate consent and administrator rights: `chrome-policy.ps1`.
9. The check: `powershell -ExecutionPolicy Bypass -File status.ps1`. The result has to be `FAIL 0`.

## VPN in the log
If the person has a VPN with a network card of its own, give its name when you set the task:
`powershell -ExecutionPolicy Bypass -File install.ps1 -TunnelAlias "<name of the card>"`.
The command `Get-NetAdapter` shows the name of the card.
When you run `install.ps1` again, give `-TunnelAlias` again, otherwise the VPN labels are turned off.
The log then marks connections with `through the tunnel of the VPN` or `❗ PAST the VPN`. Without a VPN the labels are `local` and `direct (no VPN is given)`.

## What changes outside the folder and how to bring it back
| Where | What | Bring back with |
|---|---|---|
| Windows scheduler | the task `Claude Orca Shutdown` | `install.ps1 -Uninstall` |
| User variables of Windows | `DISABLE_TELEMETRY`, `DISABLE_ERROR_REPORTING`, `CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY`, `DO_NOT_TRACK` | `privacy.ps1 -Undo` |
| `config.toml` Codex (of the person and the Orca copy) | the block `[analytics]`/`[feedback]`, copies before the change are in `_backup\` | `privacy.ps1 -Undo` |
| Registry `HKCU\Software\Policies\Google\Chrome` | 3 policies | `chrome-policy.ps1 -Undo` (as an administrator) |

## Limits
- The Orca function "continue the session after a restart" does not work after the window is closed.
- An app cannot work only from the icon near the clock (without a window) for more than 45 s.
- Updates of Claude Code are not turned off: they bring security fixes.
- Antigravity is a separate program with settings of its own, the module does not change them.

## Sources
- Policies of Chrome — https://chromeenterprise.google/policies/
- Microsoft: Job Objects — https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects
- Claude Code, environment variables — https://code.claude.com/docs/en/env-vars
- Codex, settings `[analytics]` and `[feedback]` — https://developers.openai.com/codex/config-reference
