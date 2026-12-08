# Prompt 07 — Verify and Review a Completed Task

Review the current branch against the specific task prompt and `AGENTS.md`.

Do not modify files during the review.

Check:
- Does the code meet the task's acceptance criteria?
- Does it fit the documented architecture?
- Are scheduled, observed, predicted, and synthetic data kept distinct?
- Are invalid inputs, missing data, and unavailable services handled?
- Are tests meaningful and do they cover important edge cases?
- Are there security, privacy, licensing, or data leakage problems?
- Are README/API/schema docs still accurate?
- Did the implementation add unnecessary scope?

Run relevant non-destructive checks if available. Report findings by severity with file/line references. Separate confirmed defects from risks and unverified assumptions. Do not say "looks good" without evidence.
