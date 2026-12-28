---
name: pipeline-table
description: Show the state of the tasks on the person's request.
---

# Table of work

1. Take the latest available list of tasks. If a folder was given, check that the files exist and the numbers are unique. Mark a missing dependency, a loop or two different statuses of one task before the output.
2. Make the table "No. | Stage | What we do | Who does it | Depends on | Status". Mark unknown values with "—". Do not count a task as closed without the result of a check.
3. For output without a network from the root of the unpacked kit, if the folder of tasks is called `issues`, use `python -I tools/render_visual.py pipeline --tickets-dir issues --target markdown`. For another folder put its path in quotation marks. To save an interactive copy, replace the last pair of parameters with `--target html --html-out plan.html` and choose a free name.
4. The program reads the heading `# 101 — Name` and the fields `Status`, `Chapter`, `Summary`, `Executor`, `Blocked by` up to the next section. Use the statuses new, claimed, review, blocked, done. With other statuses or without the program write the table by hand. Compare the number of rows and the states with the source.
5. For the short look use `python -I tools/pipeline_view.py --tickets-dir issues --view line`, for the scheme — `--view board`, for the detailed look — `--view full`.
6. Under the table write "What next" and name the first available step or the decision of the owner. While showing the plan do not start tasks.
