# Git: restore points
Git is a program that remembers earlier versions of files. A restore point is a snapshot of the whole project folder on this computer.
The command is `python -I "{{WORKSPACE_ROOT}}/ai-rules/tools/git_point.py"`, followed by:
- `save "<before what>" --repo "<project folder>"` — before a large edit. Tell the person the number of the point. If it was not saved, do not start, name the reason.
- `list --repo "<folder>"` — which points exist. `diff <point> --repo "<folder>"` — what changed after it.
- `back <point> --consent --repo "<folder>"` — bring the files back, for one folder or file add `--file "<path>"`. First show the person the `diff` and get a "yes".
  Going back saves the state before it by itself. Files that appeared after the point stay.

- Going back was refused — something lies in the place of the files that is in no point. Do not get around it, show the person the list.
- `--repo` is the folder where Git is on. If the program named a folder above it, ask the person before you take the whole of it.

## Git is not on yet
- The program answered with code 3 — there is no Git. Explain in two words what it is for, give the official page https://git-scm.com/downloads and ask whether to install it. Then restart the AI program.
- A folder without Git — ask for a "yes" and run `start --consent --repo "<project folder>"`. Do not turn it on in the home folder or in the root of a drive.

## Prohibitions
- Sending to the internet (`push`), a new repository and opening access — a separate "yes" every time.
- Do not run `reset --hard`, `clean`, `push --force` and do not delete branches, tags or points: this wipes out work.
- Do not put keys and passwords in Git. The points leave out `.env`, `*.pem` and similar files, and folders with a Git of their own: those need a backup of their own. The program will not recognise a key in a file with an ordinary name.
- Do not touch unsaved changes made by others and do not include them in your commit.

## Uniform titles
Only if the profile has `commit_titles: ask`. Every Git record looks like `SITE-A042 · P1/140 · what was done · Opus 5.6`: code of the record, stage and task, result, model.
The program gives the codes: A001 … A999, then B001. Do not write a code yourself. Two computers may give the same code to two records: then look at the date too.
The command is `python -I "{{WORKSPACE_ROOT}}/ai-rules/tools/commit_title.py"`, followed by:
- `install --repo "<project folder>"` — shows what will change and writes nothing. Explain to the person: the titles change for all new records of the project, the person's own included. After a "yes" repeat with `--consent`. A project code of your own — `--code SITE`.
- The program mentioned an address on the internet — everyone who can see the project will see the task numbers and the model. A separate "yes" is needed, then `--published`.
- Write short messages: `git commit -m "140: what was done"`. The task is closed — `140 ✔: …`. The number exists in two stages — `P2/140: …`. A round of fixes — `140-2: …` (one digit). Tasks from 979 to 993 — `979-993: …`. No Co-Authored-By line — add the model at the end: ` · gpt-5.2`.
- `pipelines --repo "<folder>"` — after a new folder with tasks: the stage gets a number in `PIPELINES.md`.
- `find 140 --repo "<folder>"` — the records of a task, a stage (`P1`) or the project. `find SITE-A042` — one record. Titles of the former look are found too.
- `uninstall --repo "<folder>"` — turn it off. Earlier records do not change. If it was refused because the project has a check of its own, do not get around it.
