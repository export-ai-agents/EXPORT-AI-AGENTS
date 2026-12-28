# Audit and optimisation of what is already there (Phase 2)
This protocol starts **ONLY AFTER** Phase 1 is finished and the required checks have passed (`python -I tools/install_kit.py --check --profile profile.json` and the tests of the hooks).
If Phase 1 is not checked, stop and finish Phase 1 first.
The person already sorted out repeats and contradictions before the installation (`--compare`). Do not ask about them again here.

## Step A. Collecting facts without changes
Run `python -I tools/install_kit.py --analyze-existing --profile profile.json --json`. Keep the `review_id` together with the list of suggestions. Look only at the chosen profiles.
In this step **change and move nothing**.

## Step B. Sorting into 4 categories (without edits)
Split what was found into 4 clear groups:

- 🟢 **Domain and effective** (for example, skills and scripts for video editing) → **LEAVE untouched**.
- 🟡 **Effective domain ones, but heavy at the start** (for example, rules of >60 lines in `CLAUDE.md` or domain skills that are always active and spend tokens in unrelated chats) → offer **progressive disclosure** (move the details to a reference file / set `disable-model-invocation: true` so that they load on request; 100% of the function is kept).
- 🟠 **In conflict with the rules of the base kit** → show both options (keep the earlier rule or take the rule of the kit).
- 🔴 **Unused / duplicates / outdated** → offer moving to quarantine or a replacement. **Ban**: never download or install outside programs or skills automatically without clear consent of the person.

## Step C. Consent Gate #2
Show the person a numbered list of suggestions and three options:
- `A` — approve all suggested items.
- `B` — approve only the named numbers (for example, `1, 3`).
- `C` — **refuse** (if the person refused: all existing domain settings stay 100% untouched and the base kit of Phase 1 stays installed and active).

## Step D. Applying safely and measuring "Before / After"
On the answer C record the refusal with `python -I tools/install_kit.py --optimize-existing --profile profile.json --decline-optimize`. Check that the original settings are intact and finish.
Do this only on the answer `A` or `B`:
1. Make a **second backup** of all files concerned.
2. Apply **only** the approved items with `python -I tools/install_kit.py --optimize-existing --profile profile.json --consent-optimize --review-id <review_id> --items 1,3`. Put in the identifier of the review and the chosen numbers. Only for the option A replace `--items 1,3` with `--all`. If the files or the order changed, repeat the analysis and the agreement.
3. Run the tests and make sure that the domain functions still work.
4. The installer keeps three measurements in `ai-rules/audit`. To compare again run `python -I tools/context_audit.py compare --before before.json --middle after-phase1.json --after after-phase2.json` with the full paths to the measurements. For a diagnosis by hand `python -I tools/context_audit.py snapshot --label after` shows a general estimate of the computer. Do not use it instead of the measurement of the chosen clients.
5. Show the estimate of tokens before the installation, after the base kit and after the optimisation. Give the results of the tests separately.
6. Check the field `"phase2_completed": true` in `profile.json`. On an error do not change it by hand.
