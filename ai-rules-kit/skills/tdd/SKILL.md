---
name: tdd
description: On request develop by checking the behaviour first.
---

# Development through a test

1. Choose one behaviour that can be observed. Find the nearest existing test and a safe way to run it in an isolated working copy.
2. Add the smallest scenario with a clear expected result. Run it before the fix. Check the exact reason of the failure. A missing dependency does not confirm a defect.
3. Make the smallest fix, repeat the scenario and the related checks. Make sure that without the fix the scenario told the earlier behaviour apart.
4. If needed, simplify the solution and repeat the checks. Report the original error, the result and the limits of the check. Without an environment to run in, present the scenario as unchecked.
