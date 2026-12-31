# Handing over a task
S — 1–3 actions, do it yourself. M — up to three files and about an hour, make one task.
L — more, or not clear yet, split it into M or mark out stages with checks.
Choose the model by the size of the task, the procedure is in `models.md`. Do not pass on private data.

Write the task in English in `issues/<id>.md`. Give the goal, the paths, the limits of the edits,
the ban on deleting, running Python only from files, the criteria of success and the conditions for stopping.
If the scope changes, stop and tell the coordinator. Pass on one line.

`Plan` is minutes of AI work, not of a person. Take them from `Spent` of similar tasks, write `Spent` when you close one.
Nothing similar — divide the usual estimate by 4 and mark it: `Plan: 15 min (hint)`. This is a hint, not a deadline.
The time went over two `Plan`, or four with the `hint` mark: the executor stops and writes why.
A limit of the task stands in the way of the goal — the executor says so in the first line of the report and does not break the limit.

`Read issues/<id>.md and do it. Work silently. Reply only per the Report section, in English.`

This is for a background executor. In a chat the owner reads, use instead of the last sentence
`Reply to the owner in their language.`
Several executors at the same time work in separate copies of the project, each in its own.
The main copy is for the chat that leads. In Orca every helper of any AI, one that only reads too, gets a child workspace: the command `task` of the module "Look of Orca".

Limit the output of commands before it gets into the chat. Keep the total, the exit code and the text of errors.
Read large files in parts. Between unrelated tasks update `work_state.md` and start a new chat.

Keep `evidence/<id>.md` while working (Progress / Surprises / Decisions / Result).
Return up to 150 words (up to 300 for an L that cannot be split) in the form Done / Not done / Changed files / Tests / Questions.
The coordinator checks the proof and arranges an independent review.
For code the report needs two outputs: the test failed before the edit and passed after it.
The owner gets a short description in their own language. Leave long logs in files.
Before handing out automatically, check the dependencies and that there is no other executor.
Stop the queue when consent is needed. Provide a way to go on by hand.
