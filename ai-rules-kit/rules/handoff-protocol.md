# Handing over the work
Read `work_state.md` first. When the limit runs low, save the state in good time.
Check that handing over is allowed and that the next coordinator is ready.
Pass on only allowed paths and facts. Ask for a confirmation of the current and the next step.
Write the confirmation in the log. Only one coordinator hands out tasks.
Silence alone does not allow taking over.
Executors keep reports in their own files. Only the coordinator changes the shared log.
If there is nobody to take over, stop at a safe point and say where to go on.
The chat got long: the AI answers more slowly, forgets the beginning, or the program warned that it is filling up. Finish the step you started, write down the state and offer to go on in a new chat.
Give the new chat the path to the record. It reads the record first and goes on from the named step, not from the beginning.

## Who leads the project
Every project has one record "who leads". The command is `python -I "{{WORKSPACE_ROOT}}/ai-rules/tools/lead.py"`, followed by:
- `take "<project folder>" --next "<step>"` — at the start of the work. The answer shows the step of the previous chat.
- `update "<project folder>" --next "<step>"` — after every stage. Code 1 — another chat has the project now: stop.
- `release "<project folder>"` — the work is finished or handed over. The new chat does `take`.
- `show` — who leads what.

Another chat leads the project — do not lead it, ask the person. `take --force` — only when the person plainly asked this chat to lead the project.
Code 3 — the program did not recognise the chat: make up a new short name for it and add `--me <name>` to every command. Do not take a name from old records: that is another chat.
A project is the whole Git folder. It holds several projects and the person said that this one is separate — once `take --separate`.
Without Git always give the same main project folder.
The executor of a separate task does not take the record. On a website there is no program: write the owner in `work_state.md`.

## Template of work_state.md
Updated — date, time, coordinator
Goal and limits — …
Done — …
Current step and files — …
Checks and proof — …
Unfinished — …
Waiting for the person — …
I suggest next — …
