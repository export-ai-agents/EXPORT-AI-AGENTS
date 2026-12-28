---
name: to-tickets
description: On a direct request split requirements into tasks with dependencies.
---

# Task cards

1. For every requirement pick out a result that can be checked separately. Join the work, the check and the proof of this result in one card.
2. Give every card a unique name like `101.md`. Without permission to write show the contents in the chat. An example of a card:

```markdown
# 101 — Show the choice
Status: new
Mode: AFK
Chapter: 1
Summary: Check an empty choice of additions
Executor: —
Blocked by: None
Plan: 15 min (hint)
Spent: —

## Check
R1. With an empty choice only the base stays. Compare the contents before and after.
```

   Plan is minutes of AI work, taken from similar cards. There are none — divide the usual estimate by 4 and keep the mark hint. Write Spent when closing.

3. Name the numbers of the tasks that must come first. If a decision of the person is needed, set Mode to HITL and Status to blocked. The other states are new, claimed, review, done.
4. Check that all links exist, there are no loops and every requirement has a check. Mark the first available step. Do not start the work if only the cards were asked for.
