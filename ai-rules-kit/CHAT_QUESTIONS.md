# The setup questions for a chat

These are the same questions and options as on the page `START.html`. Go through them if the person asked to set things up "in the chat" or the page does not open.
The person sent the ready message from the page: do not ask anything again.

## How to ask
- Ask in the person's language: translate the questions and the options. The names of the settings and their values stay as they are written here.
- The default language of answers is the one the person writes in, if it is in the list.
- One step is one message. Follow the order: the simple things first, the look of the tables at the end.
- Write "Step N of M", the question and the options with letters. Mark the default option.
- "next" keeps the default. "enough" keeps the defaults for all the rest. "back" returns to the previous step.
- Do not fill in answers for the person silently. Do not ask for passwords and personal data.
- At the steps about tables and the pipeline show a small example of every look. The examples are in `rules/tables.md`. Say that the numbers in an example are made up.
- At the end show all the answers as a list and ask what to correct. The answers do not replace the "yes" to the installation.

## The person already uses the kit
- They want a new version: first the one question from `START_HERE.md`, section "An earlier kit is installed". "Anew" — go through the questions below, the earlier answers are not carried over. "Update" — do not ask them again.
- They only want to look at the settings or change them: do not go through the questions again and do not reset the earlier answers.
- You have access to files: `tools/update_kit.py --settings` from the installed folder `ai-rules`. The program shows what is set and opens a page that is filled in.
- You have no access: list the settings you see in your instructions, and ask whether they are right and what to change. At the end give one message with all the settings, old and new.

## 1. Where do you use AI?
This decides what can be set up. In a chat the rules last for one conversation, in an app they always apply.
The person needs help with a program: guide them by `INSTALL_APP.md`, one step is one message. Then go on with the questions as for a program on the computer.
- **Where**
  - a) In a chat — ChatGPT, Claude or Gemini in a browser or app. Nothing to install — **default**
  - b) In an app on a computer — Codex, Claude Code, Antigravity. The assistant sees folders and edits files
  - c) Help me install an app — I only use a website now and need an assistant that works with files
- **Which AI do you use** (only if "Help me install an app")
  - a) ChatGPT — The free plan works too — **default**
  - b) Claude — Needs a Pro plan or higher
  - c) Gemini — The app is Antigravity, there is a free plan
- **Which apps do you have** (only if "In an app on a computer", pick any) → `clients`
  - a) Codex `codex`
  - b) Claude Code `claude`
  - c) Antigravity `gemini`
- **How do you run them** (only if "In an app on a computer") → `harness`
  - a) Directly `no` — **default**
  - b) Through Orca `orca` — An app where several AIs work in one window
  - c) Through another shell app `yes` — A shell app, like Cursor, runs the AI inside itself
- **Name of the shell app** (only if "Through another shell app", may be skipped)

## 2. How should AI talk to you?
You can leave the name out.
- **Form of address** → `addressing`
  - a) Informal “Ty” `на ты` — **default**
  - b) Formal “Vy” `на вы`
- **Name** (may be skipped) → `user_name`
- **Language of answers** → `language`
  - a) Русский `ru` — **default**
  - b) English `en`
  - c) Українська `uk`
  - d) Қазақша `kk`
  - e) Deutsch `de`
  - f) Español `es`
  - g) Français `fr`

## 3. How should AI explain things?
This sets how long and how complex the answers are.
- **Wording** → `tech_level`
  - a) In plain words `non-programmer` — Each term is explained in two or three words — **default**
  - b) Technical `developer` — For people who write code
- **Length** → `communication_style`
  - a) Short `aviation` — Conclusion first, then facts and the next step — **default**
  - b) Detailed `detailed` — An explanation and an example after the conclusion

## 4. What do you need help with?
The first answer decides how many rules the AI gets. The rest is for examples and can be skipped. Don't write passwords or personal data.
- **What you use AI for** → `use_for`
  - a) Personal matters `personal` — Questions, letters, documents, plans — **default**
  - b) Projects `projects` — Big jobs: a plan, a task table, a log
  - c) Code `code` — Plus helpers and code review
- **What do you do** (may be skipped)
  - a) Don't say — **default**
  - b) Developer
  - c) Designer
  - d) Video editor
  - e) Entrepreneur
  - f) Teacher
  - g) Everyday tasks
  - h) Other
- **Your occupation** (only if "Other", may be skipped)
- **Frequent tasks** (may be skipped) → `typical_tasks`

## 5. When should AI ask permission?
Money, passwords and personal data always need your “yes”. This can't be switched off.
- **Ask** → `autonomy_mode`
  - a) Almost always `cautious` — Before every change
  - b) Before anything risky `balanced` — Makes simple, reversible edits on its own — **default**
  - c) Less often `high` — Works on its own inside the working folder
- **Claude in the Chrome browser** (only if there is Claude Code) → `chrome_extension`
  - a) Not needed `no` — The extension is not installed and the assistant does not offer it — **default**
  - b) Ask `ask` — You install the official extension yourself. AI asks before the first use in every chat

## 6. How should AI compare options?
For example, what to buy or which method to pick. The sample shows one comparison in two styles.
- **Comparison style** → `table_style`
  - a) Plain table `markdown` — Each option is a row. Cheaper: ≈124 tokens in this example — **default**
  - b) Comparison table `wide` — Each option is a column, like in a shop. Costs more: ≈151 tokens in the same example

## 7. How should AI show results in numbers?
When something changed: token usage, time, money. The numbers here are made up.
- **Result style** → `numbers_style`
  - a) Plain table `table` — Columns “Before”, “After”, “Difference”. Works in any chat — **default**
  - b) Dashboard `cards` — A big number, the difference and two bars. Needs HTML, a web page inside the chat
  - c) Comparison dashboard `report` — “Before → after” cards with a table of differences below. Pictures side by side are possible. Needs HTML display

## 8. How should AI show progress on a big job?
A pipeline is a chain of steps: done, now, next.
These need HTML display and a program from the kit: "Short table", "Diagram", "Detailed table".
- **Pipeline style** → `pipeline_style`
  - a) One line `line` — Cheapest: ≈42 tokens in this example
  - b) Table `table` — All steps, works in any chat: ≈142 tokens — **default**
  - c) Short table `short` — Chapters, who does and who checks, status, time
  - d) Diagram `board` — “Before” and “after” bars: ≈95 tokens
  - e) Detailed table `full` — Also importance, rounds, planned time, changes

## 9. How should AI finish a report?
After a job AI says what is done and what it needs from you. A short answer to a question has no such ending.
Show how the headings look, in the person's language: `### ⚠️ Defects and risks`, `### 🟢 Done`, `### ❌ Not done`, `### 🔔 Needed from you`.
The defects and the request to the person cannot be hidden. The signs are a detail: name the usual ones and ask once whether to change them.
- **Ending** → `report_end`
  - a) Headings with signs `headings` — You find your part at a glance. Empty sections are left out — **default**
  - b) Three short lines `lines` — Done, not done, needed from you
  - c) No fixed ending `none` — In plain text, the request comes last
- **Sections** (only if "Headings with signs") → `report_look.parts`
  - a) All four `all` — **default**
  - b) Without “Done” `no_done`
  - c) Without “Not done” `no_undone`
  - d) Only defects and requests `needed`
- **Sign: defects and risks** (only if "Headings with signs") → `report_look.problems`
  - a) ⚠️ `⚠️` — **default**
  - b) 🔴 `🔴`
  - c) 🚩 `🚩`
  - d) No sign `none`
- **Sign: done** (only if "All four" or "Without “Not done”") → `report_look.done`
  - a) 🟢 `🟢` — **default**
  - b) ✅ `✅`
  - c) 👍 `👍`
  - d) No sign `none`
- **Sign: not done** (only if "All four" or "Without “Done”") → `report_look.undone`
  - a) ❌ `❌` — **default**
  - b) ⚪ `⚪`
  - c) ⏸️ `⏸️`
  - d) No sign `none`
- **Sign: needed from you** (only if "Headings with signs") → `report_look.needed`
  - a) 🔔 `🔔` — **default**
  - b) 👉 `👉`
  - c) 🙋 `🙋`
  - d) No sign `none`

## 10. Style the tables your way
Pick a table and style it. It applies where AI draws the table as a picture or a web page.
Ask only about the ones that are switched on: "Comparison table", "Dashboard", "Pipeline". Nothing is switched on: skip the step.
First ask: one look for all tables or a separate one for each.
Instead of a ready colour the person may name their own as `#4f46e5`, in small letters. The program itself makes it readable on a light and a dark background.
Inter, Manrope, Onest, Literata and JetBrains Mono are open fonts for interfaces, they are already in the kit.
One look: the names are below. A separate one: add the section `table_look.wide.accent` — Comparison table, `table_look.compare.accent` — Dashboard, `table_look.pipeline.accent` — Pipeline.
- **Colour** → `table_look.accent`
  - a) Blue `blue` — **default**
  - b) Green `green`
  - c) Violet `violet`
  - d) Orange `orange`
  - e) Teal `teal`
  - f) Pink `pink`
  - g) Mono `mono`
- **Font** → `table_look.font`
  - a) Regular `sans` — **default**
  - b) Serif `serif`
  - c) Code style `mono`
  - d) Wide `wide`
  - e) Inter `inter`
  - f) Manrope `manrope`
  - g) Onest `onest`
  - h) Literata `literata`
  - i) JetBrains Mono `jetbrains`
- **Weight** → `table_look.weight`
  - a) Light `light`
  - b) Normal `normal` — **default**
  - c) Bold `bold`
- **Text size** → `table_look.size`
  - a) Small `s`
  - b) Medium `m` — **default**
  - c) Large `l`
- **Spacing** → `table_look.density`
  - a) Tight `compact`
  - b) Normal `normal` — **default**
  - c) Roomy `roomy`
- **AI rating** (only for the "Comparison table") → `table_look.score`
  - a) Bars `bars` — **default**
  - b) Stars `stars`
  - c) Dots `dots`
  - d) Number only `number`
- **Before and after colours** (only for the "Comparison table") → `table_look.pair`
  - a) Red and green `redgreen` — **default**
  - b) Yellow and blue `amberblue`
  - c) Grey and the table colour `accent`
  - d) No colour `plain`
- **Table corner** (only for the "Comparison table") → `table_look.corner`
  - a) Empty `empty` — **default**
  - b) The word “Criterion” `word`
  - c) Arrows `arrows`
- **Advice on top** (only for the "Comparison table") → `table_look.hint`
  - a) Show `on` — **default**
  - b) Hide `off`

## 11. Orca setup (only if the person works in Orca)
The app itself does not change, only tab names and the way of working. You can go back to the usual look at any time.
What a name looks like: `003 · ⭐⏳ Website`. The sign of the main tab comes first, the state after it. Only Claude has the signs of work and of a question.
Warn: the installation only copies files. The person switches the module on later, in an Orca chat, and only after a "yes".
- **Look** (only if "Through Orca") → `orca_look`
  - a) Plain Orca `basic` — As it is right after installation. The kit changes nothing in it — **default**
  - b) Like the developer’s `kit` — Numbers and signs on tabs, projects with their own names, tasks in their own branches
- **Main tab** (only if "Like the developer’s") → `orca_marks.main`
  - a) ⭐ `⭐` — **default**
  - b) 👑 `👑`
  - c) 🏠 `🏠`
  - d) 🧭 `🧭`
  - e) 🎯 `🎯`
- **AI is working** (only if "Like the developer’s") → `orca_marks.busy`
  - a) ⏳ `⏳` — **default**
  - b) 🔄 `🔄`
  - c) 🧠 `🧠`
  - d) 🔵 `🔵`
- **Waits for your answer** (only if "Like the developer’s") → `orca_marks.ask`
  - a) 🔔 `🔔` — **default**
  - b) ❓ `❓`
  - c) 🙋 `🙋`
  - d) 🟡 `🟡`
- **Works and waits** (only if "Like the developer’s") → `orca_marks.both`
  - a) 🚨 `🚨` — **default**
  - b) 📣 `📣`
  - c) 🟠 `🟠`
  - d) 👀 `👀`
- **Answer is ready** (only if "Like the developer’s") → `orca_marks.ready`
  - a) No sign `none` — **default**
  - b) ✅ `✅`
  - c) 🟢 `🟢`
  - d) 👍 `👍`
- **Can be closed** (only if "Like the developer’s") → `orca_marks.closed`
  - a) ❌ `❌` — **default**
  - b) ⛔ `⛔`
  - c) ⚫ `⚫`
  - d) 💤 `💤`

## 12. Need protection when the VPN drops? (only for a program on the computer)
A Kill Switch stops apps from going online outside the VPN. The kit has no VPN itself. Module 1.6.0, Windows only. Based on the VPN project of the kit's authors, version 3.7.1, 25.12.2026.
First ask whether there is a VPN. If not, the answer is `no`, go on. Do not ask for a VPN link, a proxy or passwords in the chat.
Warn: the installation does not change the network, the person switches the protection on and off themselves. The look `look.ps1` shows the programs after the installation.
Payment websites: only names the person gives, no advice of your own. They see the usual address of the person, who says "yes" to each name later in "Enter VPN data.cmd".
- **VPN and Kill Switch** → `vpn_module`
  - a) Not needed `no` — You have no VPN, or your VPN app already has a Kill Switch — **default**
  - b) Kill Switch for apps `guard` — Your VPN already works. AI finds browsers, Claude, ChatGPT, Discord and others, you tick the ones you need
  - c) Kill Switch and your own profile `profile` — You have a vless:// link, a proxy is optional. You type them into a window yourself, AI doesn't see them
- **Do payment websites refuse the VPN?** (only if "Kill Switch and your own profile", may be skipped) → `pay_sites`

## 13. What would you like to add? (only for a program on the computer)
AI deletes nothing: it moves what is not needed to the “TO DELETE” folder, and only you delete. This protection and the protection of keys are always installed.
- **Skills: ready-made instructions AI uses when you ask** (may be skipped, pick any) → `skills`
  - a) Plan first `lplan` — AI agrees the decisions with you, then does the work
  - b) Task table `pipeline-table` — All project tasks: what's done, what's next
  - c) Handoff `handoff` — A note to continue in a new chat
  - d) Research with sources `research` — An answer with a link for every fact
  - e) Requirements `to-spec` — Turns a conversation into a written brief
  - f) Split into tasks `to-tickets` — Divides a big job into small parts
  - g) Work review `review-two-axes` — Is it done well, and is it what you asked for
  - h) Test first `tdd` — For code: the test is written before the program
- **Restore points (Git)** → `git_points`
  - a) Save `ask` — Before a big change AI saves a snapshot of the project and, with your “yes”, brings it back. Git is free and is not installed without asking — **default**
  - b) Not needed `no`
- **Long memory** → `long_memory`
  - a) Not needed `no` — **default**
  - b) Ask me first `ask` — AI offers a fact, you say “yes”
  - c) Write by itself `auto` — AI tells you in one line
- **New versions of the kit** → `updates`
  - a) Tell me `ask` — Once a day, when AI works with files, it checks the latest version number on GitHub. If there is a new one, it opens a page with the changes. Installs nothing without your “yes” — **default**
  - b) Don't check `no` — See new ones in “My settings”
- **Password vault** → `password_module`
  - a) Not needed `no` — **default**
  - b) Add `yes` — Windows only. You type the password into a window on your computer, AI uses it without seeing it in the chat
- **Git records by number** → `commit_titles`
  - a) As usual `no` — **default**
  - b) With the task number `ask` — AI asks in each project: “SITE-A042 · P1/140 · result · model”
- **Stop AI when Orca closes** (only if "Through Orca")
  - a) Not needed — **default**
  - b) Add — Windows only. Stops agents after the window is closed

## How to save the answers (a program on the computer)
Write the answers to `answers.json`. The name of a setting stands after the arrow, the value is in backquotes.
A dot in a name means a nested set. `password_module` is `true` or `false`. The occupation from step 4 is the key `profession`. An example:
```json
{"kit_answers": 1, "addressing": "на ты", "language": "en", "clients": ["codex"], "numbers_style": "cards", "pipeline_style": "line", "table_look": {"accent": "green", "compare": {"weight": "bold"}}}
```
Then go to `START_HERE.md`, section "An agent with access to the computer".

## A chat without access to files
Repeat the answers in one list and keep to them until the end of the dialogue. Use the colour, the font and the weight only when you draw a table as HTML.
