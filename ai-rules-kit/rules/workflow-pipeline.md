# How the work goes
1. Agree on the goal, the limits, the plan and the way to check.
2. Write down the problem, the solution, the user scenario and the acceptance criteria.
3. Split the work into tasks with a result that can be checked. Mark the dependencies.
   For work of more than three tasks keep four files: `SPEC.md` (numbered signs that it is ready),
   `PLAN.md` (order, dependencies, the check of every task), `PROGRESS.md` (what is done and what comes next), `DECISIONS.md`.
   A project that has them in small letters keeps its names.
   `DECISIONS.md` holds one line for each decision of the person, the newest on top: date · topic · decision. Mark a replaced one, do not erase it.
   Do not load it into every chat, search it by topic. A prohibition needed in every chat goes into the rule file of the project too.
   The name, the goal, the prohibitions or the sign of readiness are not known: ask for all of them in one message.
   Turn every sign of readiness into a test where possible.
4. The executor does one task. If possible, writes the test first.
   Does what was asked. Lists other useful things in the report.
   The test must fail first and pass after the edit. Do not weaken a test for the sake of the result.
   While working run the tests of what changed. The full set — once at the end and after every round of fixes.
   Check risky things (moving data, rare errors) as many times as needed.
   Before the start compare the remaining limit with the size of the task. Not enough — split the task or wait for the reset.
5. One independent reviewer judges the quality of the code and the match with the task in one pass.
   Choose a model of another company if access and passing the data on are allowed.
   An edit of more than ≈200 lines is reviewed in parts. For security and architecture add a second separate review.
   Without a reviewer accept only edits of text that do not change how the program works.
   Choose the model of the executor and the reviewer by `models.md`.
6. Fix the remarks, write down the lessons and send the fixes back for review.
   Two edits of the same place did not help — bring your own edits of this place back to the working state and start it anew. Do not touch edits made by others.
7. The tester runs the full set of checks. On an error go back to step 6.
   For integrations and protective checks follow a safe action from the start to the effect.
   Mark an imitation as such. A check that could not be run does not count as passed.
8. Hand over the result with proof and a restore point. Update the state of the work.
   After a large edit name in one line what was removed from the earlier version and why.
9. Go on to the next allowed task without open dependencies.
   If a decision of the person is needed, put the question separately.

The Coordinator hands out and accepts the work. The Executor is responsible for the changes.
The independent Cross-Reviewer looks for defects. The Tester checks the result.
The Writer updates the instructions and the log. The author of the code does not count as an independent reviewer of it.

| No. | Stage | What we do | Who does it | Depends on | Status |
|---|---|---|---|---|---|
| 1 | Acceptance | Compare the result with the task | Coordinator | Tests | Waiting |

What next — name the nearest step and the reason for waiting.
Number the tasks by hundreds for each chapter: the first chapter is 101, 102, the second is 201. A fix is 101.1.
Do not renumber tasks already started with numbers like 1a.
In a large task list the decisions the executor will take alone. Show them to the person in plain words before the start.
After two failed rounds or without progress stop and show the reason.
Add such a task to `IMPOSSIBLE.md` of the project: date, task, model, what was given, which check failed, a guess at the reason.
Do not make up records, do not write secrets or personal data there.

## Depth of checking
Set the level in the task before the work starts. In doubt between two, take the higher one.
The level goes by the risk of the edit, not by the project. The person chooses it. Advise in one line: the level, the reason, the price in time. No answer means your advice, say so in the report.

| Level | When | What to prove |
|---|---|---|
| L0 none | a text, a plan, a picture, an idea: there is nothing to break | run nothing, read the result once more yourself |
| L1 simple | one reversible edit, a one-time script | own checks passed |
| L2 ordinary | a program and settings in use | L1, bad and empty data, an independent reviewer |
| L3 full | a release, a program or service people use, hooks, shared settings, data without a backup | L2, a trial in a separate copy, a deliberate break, load, the way back proven in practice |

A deliberate break must show an error: a check that catches nothing does not count.
A part of the level does not fit — write down the reason. Do not skip it silently.
L0 is not for code, settings, hooks, nor for a document that goes to other people: at least L1 there.
Many tasks without the person: L1 for each, then one common L2 or L3 for the whole result before you show it. Hooks, shared settings and a program people use do not wait for the end, check them at once.
Check only what the project has. No server — no load, write the reason. Name in the report what was not checked.
