# Fitting the kit once (Phase 1)
This protocol is carried out **once**, when the kit is connected for the first time.
If `profile.json` already has `"onboarded": true`, skip the questions.

## Why the kit is built this way (practices of professionals)
- **Boris Cherny / Anthropic**: a compact `CLAUDE.md` — only short rules that matter, no padding.
- **HumanLayer**: progressive disclosure (details in separate reference files on request) and the principle "Claude is not a linter" (bans and formats are checked by deterministic hooks and linters, not by a swollen prompt).
- **Matt Pocock**: the verifier-first loop — the result is confirmed by a test or a checking command before the report "ready".
- **OpenAI / Anthropic**: the budget of starting tokens and the prompt cache — a light and stable core at the start lowers the use of tokens in every chat.

## Step 0. Before the installation
Explain briefly what will change. Show the example from START_HERE.md. The answers from the start page do not replace consent.
- First find out which AI programs are available. Only for confirmed local programs check the OS and the estimate of the starting cost with `python -I tools/install_kit.py --inspect --clients codex`. Replace codex with the confirmed list. A folder that was found does not prove that the AI is available.

## Step 1. Consent Gate #1 (before any write)
1. Show the current base of starting tokens (`before`) and the list of configs found on the computer.
2. Explain how existing settings are kept. On a conflict stop before writing.
3. Ask, in the language of the person:
   `Do you agree to install the base kit of rules and fit it to you? (yes / no)`
4. If the answer is "no" — **stop at once, 0 writes to the disk**.

## Step 2. Questions
The person sent the message from the page `START.html` — the answers are there, do not ask again. Show them as one list and ask for a confirmation.
There are no answers — open this page for the person. They asked for the chat or the page does not open — go through `CHAT_QUESTIONS.md` one step at a time. It has the same questions and default values.
Do not fill in answers for the person silently. A skipped question gets the default value; list such items in one line.
Warn that the name, the occupation (`profession`) and the frequent tasks (`typical_tasks`) will be seen by the chosen programs.

What the AI is for — `use_for`: `personal` (personal matters), `projects` (projects) or `code` (code). The answer decides how many rules get into the start file. The safety rules are the same. The person skipped the question — `personal`. An empty value is the full set, like `code`: this is how earlier profiles stay.

The page does not know the paths on the computer, so ask in addition:
1. **Working folder and quarantine**: the path `workspace_root` and the folder `quarantine_dir` for the rule "do not delete". Offer a new empty folder `TO DELETE` in the working folder: the AI moves things there, only the person deletes.
2. **Programs**: confirm the available AI programs (`clients`) and the shell (harness — for example, Orca or Cursor). A shell is not a client: check by `START_HERE.md` which home folder it gives the agent. For a web chat use only `ONEFILE_PROMPT.md`.
3. **Where to show tables** (`visual_target`): `auto` / Orca `::orca-visual` / HTML Artifact (Claude Desktop and ChatGPT Canvas) / standalone HTML / Markdown. Not sure — leave `auto`.

An example of a table for the step "How to compare options?" (items are columns, features are rows):

| Feature | 1. Cloud | 2. USB stick |
|---|---|---|
| What it is | copies go to the cloud by themselves | you copy by hand |
| Decision | 🟢 Do it | ⚪ Not needed |
| AI score | ▮▮▮▮▯ 4/5 | ▮▮▯▯▯ 2/5 |
| Why | no need to remember the backups | easy to forget and to lose |

The choice goes into the profile: `table_style` (comparison table — `wide`), `numbers_style` (dashboard — `cards`, comparison dashboard — `report`), `pipeline_style` (progress of work: `line`, `table`, `short`, `board` or `full`), `table_look` (colour, font, weight, size, density — shared or separate for `wide`, `compare`, `pipeline`; the sign of the score `score`, the colours `pair`, the corner `corner` and the conclusion above `hint` — only `wide`).
The end of a report — `report_end`: `headings` (headings with signs), `lines` (three short lines) or `none` (no fixed end). For the headings `report_look` holds the sections `parts` and the signs `problems`, `done`, `undone`, `needed`. The defects and the request to the person cannot be hidden.
The password module — only Windows and only by the person's choice (`password_module`).
The module VPN and Kill Switch — the same (`vpn_module`: `no`, `guard` or `profile`).
A browser for Claude Code — `chrome_extension`: `no` or `ask`. The person installs the extension, the rules are in `START_HERE.md`.
The look of Orca — `orca_look`: `basic` (Orca as it is) or `kit` (the module `orca-look`). The signs of the tabs are `orca_marks`, the options are in `CHAT_QUESTIONS.md`.
Restore points with Git — `git_points`: `no` or `ask`. With `ask` the procedure is in `rules/git.md`. There is no Git — install it only after a separate "yes".
Git records by numbers — `commit_titles`: `no` or `ask`. With `ask` ask separately in every project, the procedure is there too.
Long memory — `long_memory`: `no`, `ask` (write after a "yes") or `auto` (write and say so). The procedure is in `rules/memory.md`. Warn: the chosen AI programs read these facts. Claude Code and Codex may have a memory of their own, the plan of the installation names it.
Telling about new versions — `updates`: `ask` or `no`. With `ask` the AI finds out the number of the latest version on GitHub once a day, when it works with files or commands. Nothing is installed without a "yes".

## Step 3. Fixing the state (once)
In `profile.template.json` the list `clients` is empty at first. Include only available and confirmed programs.
For Codex alone give `--clients codex`. Add `claude` for Claude and `gemini` for a compatible Antigravity profile only when confirmed. An example with all three — `--clients codex,claude,gemini`. Consider separate programs and pairs without Codex too.
Access to the GPT web chat does not mean that Codex is there. For every web chat check the answer by `START_HERE.md` separately. If there are no local clients, do not create a profile and do not start the installation.
For a new local profile save the answers to `answers.json` and run `python -I tools/install_kit.py --init-profile profile.json --answers answers.json --workspace "<working folder>"`. Without a file of answers give `--clients codex` with the chosen list instead. For chosen skills add `--skills slug,slug` with the identifiers from the catalogue. Without a choice leave this parameter out.
Write the other answers to the local `profile.json` after the pattern of `profile.template.json`. Replace all placeholders with real local values.
Leave the fields `"onboarded": false` and `"onboarded_at": null` as in the pattern: the installer sets them itself after a successful `--apply --consent`. Do not edit them by hand: with `"onboarded": true` the installer refuses to install the kit (code 3).
After that carry out the installation and the required check of Phase 1 by `START_HERE.md`.
