---
name: review-two-axes
description: On request judge independently the quality of a change and whether the requirements are met.
---

# Two checks

1. Fix the version of the requirements and the exact limits of the changes. If a part of the materials is missing, list it and narrow the conclusion to what is available.
2. Quality. Follow the path from the input to the effect. Check wrong data, a failure, a second start, permissions and that earlier settings stay intact. For every finding name the place, the condition, the consequence and the way to reproduce it.
3. Match. Set a change and a check against every requirement. Mark gaps, extra changes and items without proof. A lack of proof does not mean a proven defect.
4. For every changed name, parameter and file find all places where they are used and name the ones that were missed. Mark a finding "confirmed" (you saw the line) or "likely" (what you could not check).
5. Look at an edit of more than ≈200 lines in parts of ≈150–200 lines. If a test appeared together with the code, find the proof that it failed before the edit.
6. Begin the report with the risks from the most serious down. Give a separate conclusion for each check. If you did the work yourself, call it a self-check and do not pass it off as an independent one.
