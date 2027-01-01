# Module "Look of Orca" (optional)

Only for people who work with an AI through the program **Orca**. Works in Windows, macOS and Linux.
It was tried live in Windows with Orca 1.4.321, Claude Code 2.1.357, Codex 0.179.0 and Antigravity 1.6.4. It has not been tried on macOS and Linux.
Run nothing from this folder without the separate consent of the person.

## What the person gets
| Plain Orca | With the module |
|---|---|
| a tab is named with the first words of the message | `001 · ⭐ Site`: number, sign, name of the project |
| the project is called `main` | the project has its own name |
| the copy for a task is a random word | `Task 702 · Codex`, branch `job-702-codex-<time>` |
| questions and projects are mixed up | `HELLO WORLD`, a starting project for questions and new tasks |

### Signs
The sign of the main tab comes first, then the state: `003 · ⭐⏳ Site`.

| Sign | Name in the command | What it means |
|---|---|---|
| ⭐ | `--main` | the main tab: the person wrote here last, or the work was handed over to it |
| ⏳ | `--busy` | the AI or its helpers are working. Appears after 5 s |
| 🔔 | `--ask` | the AI is waiting for an answer of the person |
| 🚨 | `--both` | the AI has asked a question and the helpers are still working |
| no sign | `--ready` | the answer is ready, no questions |
| ❌ may be closed | `--closed` | the work was handed over to a new tab |

The person chooses the signs on the setup page. To change them later — "My settings": `ai-rules/tools/update_kit.py --settings --no-open --set orca_marks.main=🏠` shows "before → after", after a "yes" repeat it with `--consent`. The program may name one more command `marks` — run it too.
To try a sign without writing it into the settings: `marks --main 🏠 --ready ✅`.
- **What fits:** one emoji, a different one for each state. Only `--ready` can have no sign: `--ready none`.
- **When it changes:** in open tabs at once, in empty ones after the first message. Tabs the person has named do not change.
- **To go back:** `marks --reset`, as chosen in the setup.
- **Advice:** ⚠️ and similar signs are black and white on some computers. The signs on the setup page are in colour.

## How it works
1. A question or an idea goes to the starting project.
2. The idea has become real work: it gets its own folder, its own Git (history of changes) and its own line on the left.
3. Most of the work is a separate task: its own copy of the project and its own branch, a child workspace under the project. The main copy does not change.
   The chat that leads stays in the main workspace. Every helper of any AI (Claude too), even one that only reads and reports, gets a child workspace.
4. The number and the sign show which tab is the main one and where an answer is awaited.
5. The chat has grown long: the work moves to a new tab, the old one gets ❌.
6. There are many finished tabs: the person writes `/clpages`.

### `/clpages`: close the tabs that may be closed
It works in this project: from its main copy also in all copies for tasks, from a copy only in this copy and in what grew out of it.

| Closed | Left open |
|---|---|
| ❌ may be closed: the work was handed over | the main tab and the tab the command came from |
| Claude Code and Antigravity: the answer is ready, no questions, no background work | a tab where the AI, its helpers or background commands are working |
| | a tab that waits for an answer, a tab the person named, a tab the module does not know, an unclear state |
| | a finished tab of Codex, Gemini or another program without ❌: they do not report work that goes on after the answer |

- **How to start it:** `/clpages` in Claude Code, Antigravity and Gemini CLI, `$clpages` in Codex. It comes with `on` and goes with `off`. The module was turned on earlier: repeat `on`. A command file you have changed is neither written over nor removed.
- **The main tab stays the main one:** `/clpages` written in another tab does not move ⭐.
- **What is seen:** Orca has no command for closing a chat, so the program presses its button "Close tab". Workspaces change on the screen for a few seconds, then the former one comes back. The mouse does not move.
- **Nothing is lost:** the chat stays in the history. The last closed tab opens again with Ctrl+Shift+T, on a Mac with Cmd+Shift+T.
- **Languages:** the button is found in every language of Orca 1.4. Another name in a later version: tabs stay open and the program says so.

## Files
| File | What it does |
|---|---|
| `orca_look.py` | all the commands below |
| `archive_guard.py` | the guard: does not let Orca remove a copy that holds unsaved work |

## Commands
Run them from a chat in Orca: `python -I orca_look.py <command>`. Python 3.9 or newer is needed.
| Command | What it does |
|---|---|
| `look` | shows how things are now. Changes nothing |
| `on --start <folder>` | the starting project and numbers for new tabs of Claude, Codex and Antigravity |
| `off` | removes the hooks, gives the names back |
| `project <folder>` | makes the folder a project of Orca. Makes a Git if there is none |
| `task <project> <number> --agent claude --prompt "<text>"` | a task in its own copy and branch. The AI is `claude`, `codex` or another one from `orca agent installed` |
| `marks` | shows the signs, with keys changes them |
| `next --handoff <file>` | goes on with the work of this tab in a new one |
| `close-ready` | the command `/clpages`. Only when the person wrote it, not from a helper |
| `guard <project>` | writes the guard into `orca.yaml` of the project |

## How to turn it on (for the AI)
Each step needs its own consent. The answer is "no": stop.
1. Run the module from the installed folder `ai-rules/modules/orca-look`, not from the unpacked archive: the hooks remember this path.
2. Make sure you are in a chat in Orca: `look` answers. If it does not, tell the person and change nothing.
3. Say what will change: the settings of Claude Code, and of Codex and Antigravity if they are installed (copies are kept), and the names of new tabs.
4. Ask where the starting project should be. Advice: a separate folder `HELLO WORLD` next to the other projects.
5. Run `on --start <folder>`.
6. The command mentioned `/hooks`: Codex is waiting for the consent of the person. Ask the person to open `codex` in a terminal, type `/hooks` and approve the commands of `orca_look`. Do not approve them yourself. Without consent Codex works as before, but its tabs have no names.
7. Ask the person to open a new chat in the starting project. Claude shows `001 · ⭐ …` after 5–15 s, Codex and Antigravity after the first message.
8. Add projects one at a time, only those the person has named: `project <folder>`.
9. Offer the guard separately: `guard <project>`. Orca will ask whether to trust the file; the person answers.

The person has several Claude accounts in Orca: repeat `on` in a chat of each account, their settings are separate. Codex or Antigravity was installed later: repeat `on` too.

## What to do when (for the AI)
- **New work.** The person asks to make a project of an idea: offer a separate folder and `project`. Do not create anything before a "yes". The starting folder will not do for a project: Orca opened it without Git.
- **A task.** Before `task` show the files not saved in Git: the task will not see them. The person confirms the list of files to save.
- **What the copy does not hold.** `task` adds the path of the main copy to the prompt: files that Git does not hold are read there, nothing is changed there.
- **A helper.** Start it with `task`, not with `orca agent launch` in the main workspace. A second chat in a child workspace: `orca agent launch --worktree "path:<full path of the copy>"`. A folder without Git has no copies: a helper works in the folder itself, tell the person.
- **Secrets.** Do not run `git add -A`. A new project saves only `.gitignore` in Git.
- **A long chat.** Write a handoff file: what is done, what comes next, what is not allowed. The project is recorded as led by this chat (`tools/lead.py`): free it with `release`. Then `next --handoff <file>`.
- **Removal.** Copies and branches are deleted by the person. Tabs are closed by the person or by `/clpages`. Do not press the buttons of the window yourself.
- **The check of commands.** `command_guard` stops `orca terminal close`, a helper that starts `/clpages`, and `orca worktree rm` while a protected tab is open in that copy: the person closes the tab first.
  It also stops `orca agent launch` in the main copy of a project, or without a full path: `--worktree "path:<full path>"` or `id:<repo>::<path>`. `next` is not stopped.
- **Removal by command.** `orca worktree rm` runs the guard only with the key `--run-hooks`. The person asked you to remove a copy: add this key. Do not use `--allow-failed-archive-hook`: it goes around the guard.

## What the module does not do
- **Not tried in a live window yet.** `/clpages` and helpers in child workspaces passed the tests with a pretended Orca only. Something looks wrong: stop and tell the person.
- **Names given by others.** A tab the person has named or renamed is not touched any more.
- **Old tabs.** Tabs opened before the module was turned on stay as they were.
- **Codex and Antigravity.** The name appears after the first message: they do not report a tab earlier. A tab the person named while it was empty is not changed. The first message makes the tab the main one at once, even if a program sent it.
- **Codex.** It does not report helpers that work after the answer, so it has no 🚨. After a failure of the model ⏳ may stay until the next event in any tab.
- **Other AIs.** They get a number only through `task` and `next`. They have no 🔔, 🚨 and ⏳.
- **Terminal.** The module names only chats of Orca, not tabs of the terminal.
- **Closing tabs.** The module closes nothing by itself: ❌ is only a hint. Tabs are closed by `/clpages`.

🔔 is set by the text of the answer: a question at the end, "Needed from you", "waiting for your…". Sometimes it is wrong.
⏳ goes out by itself: after 6 h for an answer, 3 h for helpers, 1 h for background commands. This is checked at the next event in any tab. Orca was closed in the middle of an answer: ⏳ goes out when the chat is opened again.

## What changes outside the folder and how to undo it
| Where | What | How to undo |
|---|---|---|
| `settings.json` of Claude Code | 8 hooks (commands run at events of a chat); the copy is in `~/.ai-rules-kit/orca-look/backup` | `off` |
| `hooks.json` of Codex (`~/.codex` or `CODEX_HOME`) | 7 hooks; the copy is in the same place | `off` |
| `~/.gemini/config/hooks.json` of Antigravity | the section `orca-look`: 4 hooks; the copy is in the same place | `off` |
| `skills/clpages` of Claude Code, Codex and Antigravity (`~/.gemini/config`), `~/.gemini/commands/clpages.toml` of Gemini CLI | the command `/clpages` | `off` |
| Orca | names of tabs and main copies, new projects | names: `off`; the person removes a project from Orca |
| Folder of the project | Git, `.gitignore`, `orca.yaml` | files of the project, the person decides |
| `~/.ai-rules-kit/orca-look` | numbers, signs, journal, copies of settings | the person removes the folder after `off` |

- **Names of tasks.** Names of copies such as "Task 702 · Codex" stay after `off`: they are names of tasks, not of tabs.
- **Order.** First `off`, then remove the folder of the module. If the folder was removed earlier, chats still work but the hooks stay in the settings: unpack the module again and run `off`.
- **Privacy.** The module does not save the text of messages and sends nothing to the internet.

## A long history of chats
Claude Code deletes old chats by itself. The setting `cleanupPeriodDays` in `settings.json` gives the number of days. Change it only when the person asks.

## Sources
- Orca, commands — `orca --help`
- Claude Code, hooks — https://code.claude.com/docs/en/hooks
- Claude Code, settings — https://code.claude.com/docs/en/settings
- Codex, hooks — https://learn.chatgpt.com/docs/hooks
- Antigravity, hooks — https://antigravity.google/docs/hooks/
