# What is new

`EAIA 1.0.1` is a release: a global update, a large change, fixes. The count began anew: `EAIA 1.0.1` is newer than every number without `EAIA`.

## EAIA 1.4.0
### New
- "My settings" in your own words | Before: the AI had no line about it in its start file and could miss the request | Now: write "my settings" or name the change at once, in any language, and the AI opens the filled page or shows "before → after"
- Payment websites past the VPN | Before: a payment page that refuses a VPN did not open, or the VPN had to be turned off | Now: you name such a website, say "yes" to it, and only it goes directly; it sees your usual address, AI and Google are refused; Windows, only with your own profile | Setting: pay_sites
- Long memory | Before: a new chat knew nothing about you except the settings | Now: short facts in plain files on your computer that every one of your AI programs reads; ask "what do you remember" or "forget this"; the usual forms of passwords, cards and passports are refused, but check what you ask to remember; off until you choose it | Setting: long_memory
### Changed
- The kit has a logo: it stands on the setup page and in the browser tab.
- Not tried live yet: payment websites with a running VPN program, long memory in Codex and Antigravity (it was tried in Claude Code). They passed the tests.
- Long memory with "ask": the AI may not offer to remember something by itself. Say "remember this".

## EAIA 1.3.1
### New
- End of a report | Before: three lines, the same for everybody | Now: headings with signs — problems, done, not done, needed from you — or three lines, or no fixed end; you choose the signs and whether "done" and "not done" are shown, problems and requests always stay | Setting: report_end
- Tabs of Codex and Antigravity in Orca | Before: numbers and signs were set only for Claude Code | Now: Codex and Antigravity have them too, a tab you named yourself is left alone
- `/clpages` in Orca | Before: finished tabs were closed one by one by hand | Now: one command closes the finished tabs of the project; the main tab, working ones, questions and tabs you named stay open. Tabs of Codex and Gemini are closed only with the sign "may be closed": these programs do not report work that goes on in the background. The look of Orca is on already: ask the AI to turn it on once more
- Helpers in Orca | Before: a helper could start in the main copy of the project, beside the chat that leads | Now: every helper gets a workspace of its own under the project and knows where to read files that are not in Git; a start in the main copy is stopped
- Decisions of a project | Before: they got lost in long chats | Now: `DECISIONS.md` keeps one line for each decision, the newest on top
- Turned table | Before: options only stood side by side | Now: ask to turn the table and the options go in rows; a click on a path copies it, and links to the files stand under the table (in a chat with pictures)
- "Install the new version" | Before: the former settings came back without a question | Now: one question — update and keep your settings, or set up anew
### Changed
- Git records by number have a new look: `SITE-A042 · P1/140 · what was done · Opus 5.6`. Every record has its own code, a round of fixes is `140-2`, a row of tasks is `979-993`. In projects where it is on the new look starts by itself, earlier records stay and are still found. Two computers may give the same code.
- Depth of checking: a new level L0 for a text, a plan or an idea, where nothing is run. The AI advises the level with the reason and the price, you choose.
- A file made for you is shown in the chat or given as a full path, not as the name of a folder.
- Plans of a large project are called `SPEC.md`, `PLAN.md`, `PROGRESS.md`. A project with small letters keeps its names.
- Not tried in a live window of Orca yet: `/clpages` and helpers in their own workspaces. They passed the tests with a pretended Orca.
- The files you start with a double click have English names: "Update the kit.cmd", "Add a password.cmd", "Turn protection on.cmd" and others. The former ones go to the folder of copies. Your own shortcuts to the former names stop working: make them again.
- Programs, modules and their windows write in English. The AI retells it in your language, the setup page, the tables and the comparison report speak your language as before.
### Fixed
- Codex on Windows: the checks before commands start when the path to Python has a space. Codex asks you to approve them once more with the command /hooks.

## EAIA 1.2.0
### New
- My settings | Before: to change one answer you went through all the questions again | Now: the page opens filled in, you change what you need and see "before → after" before anything is written
- New questions after an update | Before: you had to find out about new settings yourself | Now: the page shows only the questions you have not answered yet
- Update button | Before: only the AI named a new version | Now: "My settings" shows the new version and gives a ready message for the AI
### Changed
- An update keeps your choices, the checks you turned off and the lines you added to the rules yourself.
- The rules of the kit and the message for the AI are now in English. The page opens in your language, and the AI answers in the language you chose.
- The repository on GitHub is open: no sign-in and no invitation is needed to install or update.
### Fixed
- Going back to the former version no longer stops when a program has added something to its own settings.
- Going back to the former version brings back the page of the report too.
- A click on the step with the look of tables is no longer lost.

## EAIA 1.1.0
### New
- A kit for personal matters | Before: everybody got the rules for large projects and code | Now: a choice of "Personal", "Projects" or "Code", rules you do not need stay out of the start file
- Setup of Orca | Before: the signs of tabs were the same for everybody | Now: the page has its own sign for every state, the sample tabs change at once
- Comparison with your rules before the installation | Before: the kit was installed beside them, and your rules were repeated | Now: first you see what is there already, what is new and what contradicts, and you choose: everything, only the new or nothing
- List of changes before the installation | Before: a long technical plan | Now: in short — which file changes, what is added, where the copy is and how to go back
- Passport of the kit | Before: an AI that was given the archive to check gathered the facts from the files itself | Now: whom it suits, what it does not do, what it changes on the computer and what is not measured — in the README
- Git records by numbers | Before: every AI signed records in its own way | Now: if you wish — `SITE/P1/140 · what was done · Opus 5.6`, all records of a task are found by its number
### Changed
- Signs of Orca tabs (for Claude Code): ⭐ main, ⏳ works, 🔔 waits for an answer, 🚨 works and waits. The sign of the main tab no longer disappears while the AI works, and it moves to where you write.
- To a question or 1–3 simple actions the AI answers at once: without a plan, a table and the three lines at the end.
- Simple requests go faster: the AI checks for a new version of the kit only when it works with files or commands, and does not write a separate test for a change of one line.
- The start page is called START.html: the Russian name was damaged by some unpacking programs.
- Without your "yes" the assistant does not close your programs: the VPN, the messenger, the AI itself and its shell, even when memory is short.
### Fixed
- The module that closes Orca finds its background service again: in Orca 1.4.321 the service has a new name.
- A tab opened after Orca was closed in the middle of an answer no longer shows "works".
- Start page: the light under the pointer no longer freezes after a click when the computer is busy.
- Claude Code on Windows: the checks before commands did not start, and the ban on deleting was held only by words. Now they start and see PowerShell commands as well. An update repairs the old entry by itself.
- Antigravity: the checks were connected but not called. Now they are called.
- Codex: the installer says that new checks have to be approved with the command /hooks, otherwise Codex skips them.

## EAIA 1.0.1
### New
- The page "what changed" | Before: a list of lines in the chat | Now: the page opens by itself when a new version is out: new things, changes and fixes apart
- Skipped versions | Before: only the last one was seen | Now: the page gathers the changes of all versions you skipped
- Sign-in to GitHub | Before: the kit did not say that new versions are not seen without a sign-in | Now: step-by-step instructions, and the AI names a problem with the sign-in at once
- The folder "TO DELETE" | Before: the AI moved things not needed and kept the journal by hand | Now: a program moves them, overwrites nothing, writes the journal and can put them back
- Git restore points | Before: only the advice to make a copy | Now: a snapshot of the project before a large change and the way back after your "yes"
- A program for those who only have a website of an AI | Before: the kit did not help to install one | Now: the answer "Help me install a program" and the file INSTALL_APP.md
- Look of Orca | Before: plain names of tabs | Now: if you wish — numbers, signs and your own projects
- Languages of the page | Before: only Russian | Now: seven languages
### Changed
- New numbers: EAIA 1.0.1, EAIA 1.0.2 and so on. The count began anew, so they are newer than all former numbers. A kit with a former number is updated from the archive once.
- The folder for things not needed is called TO DELETE. Before, the AI could erase files inside it, now only a person deletes.
- The address of the repository on GitHub is export-ai-agents/Export-AI-Agents. The former address redirects.
- When there is no new version, the AI does not speak about updates at all.
- The setup page turns smoothly, shows the numbers of the steps and the "i" hints.
- VPN module 1.4.1: a spare entry, the flag of the country, a check of voice in Discord, a search for zapret and GoodbyeDPI.
- One project is led by one chat, a second one stops and asks you.
### Fixed
- The guard against deleting closes more ways around it, mirror copies and rimraf among them, and does not get in the way of help and of trial runs.
- No gh program or no sign-in to GitHub: before, nothing was said about it for a week.

## VT 1.1.0.1
- Step 8: the detailed table, the short one and the diagram are gathered in one card, it opens a list. While it is open, the sample below it is dimmed.
- Step 8: beside the sample stands "How to read it": what AFK, HITL, the bars beside a model, the statuses, P and a round are. The field "Signs" with the statuses is also at the bottom of the table itself, detailed and short.
- Step 9: in the lists of fonts and of the table corner every button takes one line and has the same height.
- Steps 7–9: the size of text and cards does not change, whichever table you choose.
- "The message is copied" appears over the whole screen: the page under it goes into a blur and comes back just as smoothly. The number of characters stands under the message itself.
- The other messages of the page stand on half-transparent glass at the bottom and also leave smoothly. If a file with answers does not fit, there is a yellow sign instead of the green tick.
- The animation of the page is on for everybody, even when effects are off in Windows. You can turn it off with a link on the first screen, the choice is remembered.
- The Russian forms of address are written with a capital letter.
- An AI on a website begins with ready words: unpack the archive and open the page.
- VPN module 1.2.0 follows the design of the authors' VPN project 3.6.0, without their data. Beside the profile lies `profile-new.json` for new programs: Xray 26.12.22 does not accept the former format.
- An XHTTP profile keeps two connections. Known "what is my address" websites go through the VPN, even when the websites of your own country go directly.
- "Check VPN" suggests what to do when the VPN is on but websites do not open.
- VPN module 1.3.0 finds zapret and GoodbyeDPI: together with a VPN, zapret can break voice in Discord. It turns them off only after a "yes", and you can bring them back at any moment.
- "Check VPN" also checks the road for voice in Discord.
- VPN module 1.4.0 follows the authors' VPN project 3.7.1, without their data: the country of the VPN can be added to the name of the profile, and the program shows the right flag.
- VPN module 1.4.1, the released version 3.7.1: a window warns when the spare link has the same address, port and name as the main one. Such entries go silent together.
- Step 5: beside the question stands "What rights the assistant has": what the answer changes, what the AI always asks about, how the author has it and why we do not advise that to you.
- Step 5: a new question for those who have Claude Code: "Claude in the Chrome browser". By default "Not needed": the extension is neither installed nor offered.
- A new optional module "Look of Orca" (`modules/orca-look`): numbers and signs of tabs, projects with their own names, tasks in their own branches, the starting project `HELLO WORLD`. By default Orca stays as it is, the command `off` brings that back.
- Step 1: the answer "Through Orca". Those who choose it get a new step 10, "How should Orca look?": plain Orca or as the developer has it, with a picture, signs and the way of working. Old saved answers fit.
- Rules: new tasks are numbered in hundreds, checking has three levels, a long chat hands its work to a new one with a note.
- The guard against deleting closes three more ways around it and gets in the way less often: it lets through `git rm --cached`, help, a trial run with `-WhatIf` and words about deleting in plain text. The guard of commands does not allow closing programs by name, only by the number of the process.
- One project is led by one chat: the program `tools/lead.py` remembers which. A second chat stops and asks you.
- Rules: the time of a task is in minutes of the AI's work, the full set of tests runs at the end and after fixes. Tasks the AI could not do are gathered in `IMPOSSIBLE.md`, a new model tries them again.

## VT 1.1.0.0
- Give the archive to an assistant on the computer, and it opens the setup page by itself. You do not want the page? Write "in the chat".
- On a website the AI says honestly that it cannot open the page or install a program, and leads you on one step at a time.
- A new answer on the first step: "Help me install a program". The page picks a program for your AI and gives the official link.
- A new file `INSTALL_APP.md`: which program to install, from where, what to check. Every program needs a separate "yes".
- The setup page turns slowly and smoothly, the animation can be turned on and off. All steps fit on a computer screen without scrolling.
- The language of the page is at the top right: Russian, Ukrainian, Kazakh, English, German, Spanish, French. The translation was made by an AI, write about mistakes in your feedback.
- "Take the developer's settings" and the screen "Before and after" at the end.
- An "i" sign beside the questions: what it does, an example, advice.
- Pipeline: the detailed view with chapters, executor and reviewer is back (`pipeline_style: full`).
- One click of the wheel turns one page. If a step is not filled in, the page shows what is missing.
- Numbers of steps: the ones you passed are filled, the next ones are closed until you reach them.
- Language and theme are switched by round signs at the top right.
- A light with a trail follows the mouse, a click makes circles as on water. The light does not disappear when pages turn. The animation can be turned off.
- The instructions and the small dictionary open over any page with the "?" button.
- A new view "Comparison dashboard": "before → after" cards, a table with the difference, pictures side by side (`numbers_style: report`, the program `tools/compare_report.py`).
- Clear names: "Plain table", "Comparison table", "Dashboard", "Comparison dashboard", "Pipeline". Any view can be asked for by its name.
- Pipeline: the detailed table is shown on the page in full, a short one has appeared (`pipeline_style: short`).
- Step 9 goes from top to bottom: which table, its settings, how it will look. Any of the three can be set up, switched to another view or turned off. Colour and font also apply to the detailed pipeline table.
- The look of tables is chosen with tiles, each has an "i" hint. New: the sign of the AI score, the colours of "Before" and "After", the corner of the table, the conclusion on top.
- The last page is a ready message with a large "Copy" button.
- The buttons at the bottom are of glass, with an arrow. The light theme looks like frosted glass. The theme changes smoothly, without jerks.
- A check of a foreign skill or plugin before it is installed: `tools/check_foreign.py`. It also finds hidden commands in their short form.
- The review of work looks for other places that use what was changed, and separates the confirmed from the likely.
- A fast wheel, double clicks and any keys no longer disturb the turning of pages.

## V1.0.0
The first release for everybody. Built out of the checked `VT 1.0.0.2`.
- Setup page: questions one at a time, a ready message for the AI. It works in Chrome, Firefox and Safari, on a computer and on a phone.
- The kit tells about a new version and installs it only after a "yes". You can go back to the former one, your changes in the rules are kept.
- Copies of your files are made before the installation. It works on Windows, macOS and Linux and needs Python 3.9 or newer.
- Optional, for Windows: a password store and a Kill Switch, which forbids chosen programs to reach the internet past the VPN.
- Feedback for the author: the command /exporttest. The kit sends nothing by itself.

## VT 1.0.0.2
- An interrupted installation is undone, even when a new file of the kit was busy in another program.

## VT 1.0.0.1
- Going back to the former version also works after the second phase of the setup, and when a file was busy in another program.
- VPN module 1.1.3: programs from folders with a short Windows name are found too.

## VT 1.0.0.0
- New version numbers. The former number of this line is 5.5.0.
- The kit itself tells about a new version and installs it only after a "yes". You can go back to the former one.
- A short review for the author: the program takes no name, paths or texts of rules and shows the review to you. You send it yourself.
- The installation works on Python 3.9: before, it crashed there and was rolled back.
- The page was checked in Chrome, Firefox and on the engine of Safari, also at the size of a phone.
- VPN module 1.1.2: "on" is written only when the protection is complete.
