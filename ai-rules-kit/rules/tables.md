# Tables and dashboards
The comparison table is connected only if the person chose it in the setup (`table_style: wide` in the profile).
The section "Dashboard" applies with `numbers_style: cards`, "Comparison dashboard" with `report`, "Progress of work" when `pipeline_style` is set.
The words of the tables below are samples: write headings and texts in the language of the person.

## What the person calls it
| They say | Look | Made with |
|---|---|---|
| "Ordinary table" | markdown of the chat | nothing |
| "Comparison table" | options in columns, features in rows | `wide_table.py` |
| "Dashboard" | cards "before → after" with bars | `compare_dashboard.py` |
| "Comparison dashboard" | cards "before → after", pairs of pictures, a table with the difference | `compare_report.py` |
| "Pipeline" | progress of work: steps and states | `pipeline_view.py` |

The person asked for a look by name — make it, even if the profile has another one. The profile does not change from this.

## Look
- Like a comparison in a shop: **the items stand side by side** (each has its own column), **the features go in rows** from top to bottom.
- The names of the features are in the column on the left. An item has no such feature — "—" in the cell. Do not show empty features.
- The order: What it is → Decision → AI score → Why → your own features → Note.
- Give an AI score only together with "Why".
- Decisions: 🟢 Do it / Done, 🟡 Later / Partly, ⚪ Not needed, 🔵 your own text.
- "Before" and "After" are separate features. Above the table is the conclusion in one line.
- The exception is a plan and the progress of work: they have a look of their own (the section "Progress of work" and the skill `pipeline-table`).

## Example (markdown — write it like this in any chat)
```
### What to choose for backups
**Conclusion:** the cloud with automatic copies fits.

| Feature | 1. Cloud | 2. USB stick |
|---|---|---|
| What it is | copies go to the cloud by themselves | you copy by hand |
| Decision | 🟢 Do it | ⚪ Not needed |
| AI score | ▮▮▮▮▯ 4/5 | ▮▮▯▯▯ 2/5 |
| Why | no need to remember the backups | easy to forget and to lose |
| Before | no backups | no backups |
| After | a copy every day | a copy once a month |
| Difficulty | ●○○ | ●●○ |
```

## Nice look (a program)
- Where HTML pictures are shown (for example, the Orca chat), pass the same table to the program in one call:
  `python -I <ai-rules folder>/tools/wide_table.py -` and the table through the standard input (Bash: `<<'EOF'` … `EOF`).
  The full path to the `ai-rules` folder is in the line about tables in your rules.
- Outside the Orca chat the program saves the pages to `tools/out`. Move old pages to quarantine, do not delete them.
- In PowerShell 5.1 turn on UTF-8 first: `$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)`.
- The program itself colours "Before" red, "After" green, the bars of the scores and the marks of the decisions.
- Put the line `::orca-visual{...}` from the output into the answer unchanged. There is no such line — put in the text under the line "TEXT FOR THE ANSWER".
- The person asks to turn the table, or the items are steps in order — the key `--flip`: items in rows, features in columns. Write the data as usual.
- Put a path into a cell in backquotes: a click on it copies it. The program prints a line "Files:" with links to the files that exist — put it into the answer unchanged.
- The full look in the browser — the key `--open`. Write paths in the data with `/`.
- Outside a chat with pictures (terminal, messenger) do not call the program: write the markdown table from the example. More than 5 items — each item as a separate block.

## Dashboard (before → after in figures)
For changes in numbers: use of tokens, time, money, size. A comparison of options goes into the table above.
- Take only measured numbers. No measurement — `null`, the card will show "—". Do not make numbers up and do not round them silently.
- Say when and with what it was measured in `subtitle` or `footnote`. `better`: `lower` — less is better, `higher` — more is better.
- Start it in one call, the data goes through the standard input:
```
python -I <ai-rules folder>/tools/compare_dashboard.py - <<'EOF'
{"title": "Use of tokens", "subtitle": "An example, the numbers are made up", "better": "lower",
 "cards": [{"name": "Start of a chat", "unit": "tok.", "before": 8200, "after": 3100}]}
EOF
```
- What a number consists of — the section `stacks`, growth by steps — `series`, single cases — `oneoffs`. The format is at the top of the program file.
- Put the line `::orca-visual{...}` into the answer unchanged. If it is missing, put in the table under the line "TEXT FOR THE ANSWER".
- Without the program: the table "Measure | Before | After | Difference".

## Comparison dashboard (before → after)
Cards with bars and a table "Before / After / Difference" with the same numbers. It also fits pictures: before and after, sample and result.
```
python -I <ai-rules folder>/tools/compare_report.py - <<'EOF'
{"title": "Use of tokens", "better": "lower", "note": "An example, the numbers are made up",
 "sections": [{"unit": "tok.", "items": [{"name": "Start of a chat", "before": 8200, "after": 3100}]}],
 "rows": [{"name": "Cache", "before": "no", "after": "yes", "delta": "on", "tone": "good"}]}
EOF
```
- The program works out the difference, percents, "×2" and colours itself. No measurement — `null`. Do not make numbers up.
- Growth is good (sales, a score) — `"better": "higher"`; without a judgement — `"none"`. Your own labels — `"labels": ["Sample", "Result"]`.
- Pictures — the section `images`: `{"items": [{"name": "Front view", "before": "<path>", "after": "<path>"}]}`. Write paths with `/`. Up to 5 MB each.
- Lists "what was removed, what was added" — the section `lists`. The whole format is at the top of the program file.
- Put the line `::orca-visual{...}` into the answer unchanged. If it is missing, put in the table under the line "TEXT FOR THE ANSWER".

## Progress of work (pipeline)
A pipeline is a chain of steps of one job. Show it at the start, after a closed step and on request. The look goes by `pipeline_style`:
- `line` — one line: `**Moving the website:** 2 of 5 done (was 1) · now: move the pages · waiting for you: choose the domain · then: check the links`. Write it yourself, no program is needed.
- `table` — the table "No. | Step | Who | Before | Now", under it "Next: …".
- `board` — a scheme: the bars "before" and "now" and the list of steps. A program builds it:
```
python -I <ai-rules folder>/tools/pipeline_view.py --view board - <<'EOF'
# Moving the website
+ Make a copy | AI
>+ Set up the new server | AI
-> Move the pages | AI
? Choose the domain | you
- Check the links | AI
EOF
```
- `short` — a short table: chapters, executor, reviewer, status, time. The same program, `--view short`.
- `full` — a detailed table: also priority, rounds of fixes, planned time and what changed. The same program, `--view full`. Better with a folder of tasks: `--tickets-dir <folder>`. From simple lines a part of the columns will be empty.
- Signs: `+` done, `>` now, `-` later, `?` waiting for the person, `!` problem. Two signs in a row — before and now.
- Put `+` only after the result was checked.
- Put the line `::orca-visual{...}` into the answer unchanged. If it is missing, put in the table under the line "TEXT FOR THE ANSWER". Do not write HTML by hand: it costs many times more.
- There is a folder with files of tasks — instead of lines the key `--tickets-dir <folder>`.

## Colour, font and weight
The look is kept in `tools/table_theme.json`, all table programs read it. The person asks for another look — change only what was named:
`python -I <ai-rules folder>/tools/table_theme.py --set accent=green weight=bold` — for all at once.
Only for one — the key `--for`: `wide` (comparison table), `compare` (both dashboards) or `pipeline` (the scheme, the short and the detailed table).
The comparison table also has: `score` (the sign of the score), `pair` (the colours of "Before" and "After"), `corner` (the corner), `hint` (the conclusion above).
Your own colour — `accent=#4f46e5`: the program makes it readable on a light and a dark background by itself. The fonts `inter`, `manrope`, `onest`, `literata`, `jetbrains` are built into the kit.
Without `--set` the command shows all options. An update of the kit keeps the changed look.
An ordinary markdown table cannot be coloured this way: its look is set by the chat itself. Say so if the person expects a colour.
