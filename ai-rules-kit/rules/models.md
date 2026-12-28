# Choosing a model
The rule: the most economical model that is almost as good as the best one for this task.
The guide is a gap of no more than ≈3 points out of 100 in independent tests.
Count the economy by how much of your subscription limit is used, not by the price per token (a piece of text).

## Size of the task
| Size | Code | Review | Model | Reasoning depth |
|---|---|---|---|---|
| Light | up to ≈50 lines, 1–2 files | up to ≈50 lines | economical | low |
| Medium | ≈50–300 lines | ≈50–200 lines | economical | medium |
| Large | more than ≈300 lines, architecture, hard debugging | more than ≈200 lines | strong | high |

- The size is on the border — take the larger one. The borders are approximate.
- Not accepted the first time — give the next round to a model one size up.
- Review a large edit in parts of ≈150–200 lines, each in a separate pass.
- Take the deepest level of reasoning (`xhigh`) only if the high one did not manage or the work takes more than 30 minutes without a stop.
- Do not make the weakest model a reviewer of code. Searching and documents suit it.
- The limit ran out — take a spare model of the same strength: a strong one for a strong one, an economical one for an economical one.
- After a task write down "model, depth, size" and how much of the limit it took. Make the next choice by these records.

An example for December 2026, not a requirement. Compare it with your subscription.

| Company | Economical | Strong |
|---|---|---|
| Anthropic | Sonnet 5.6 | Opus 5.6 |
| OpenAI | gpt-6.2-sol | gpt-6.3-astra |
| Google | gemini-helium | gemini-4-neon |

## A new model came out
Do not change the model at once. First a check, then the consent of the owner.
1. Collect at least three sources, two of them independent. Compare the company's own figures with measurements by others.
2. Compare with the old model: code, finding bugs in a review, the price of a whole task, use of the limit, new features, complaints.
   Compare only the same tests of the same version. An opinion without figures does not count.
3. Decide. Switch if it is better by 2 points or more in two independent tests and a task became dearer by no more than 20%.
   You may also switch at the same quality if it uses less. Do not switch if the gain shows only in the company's own figures
   or independent measurements differ from them by more than 5 points without an explanation.
4. Give it 1–3 ordinary tasks. Compare the use of the limit and the number of rounds of fixes.
   Repeat the tasks from `IMPOSSIBLE.md`: the new model may manage them. Add the result there.
5. Show the owner a table "old — new" with links. After a "yes" save a copy of the settings.
   Replace the name of the model everywhere it is written and search to make sure the old name is not left in the active settings.
