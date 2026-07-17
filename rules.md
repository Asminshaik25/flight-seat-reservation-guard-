# rules.md — AI Coding Agent Constitution for this repo

These are the ground rules I give any AI coding agent (Copilot / Claude / ChatGPT)
working in this repository, and the checklist I personally audit generated code
against before merging.

## Rules for the agent
1. Implement exactly what `spec.md` describes — no extra endpoints, no extra fields.
2. Never write your own tests. `tests/test_bookings.py` already defines correctness —
   treat it as the contract. If a test seems wrong, flag it, don't rewrite it.
3. All database writes for a single booking must be atomic — no partial state where
   a booking is confirmed but the seat count wasn't actually reserved.
4. No global mutable state as a substitute for real locking/transactions.
5. Prefer explicit, readable code over clever one-liners — this is a review exercise,
   not a code-golf exercise.

## My audit checklist (run on every AI-generated diff before merging)
- [ ] Does it pass `pytest -v` with zero modifications to the test file?
- [ ] Concurrency: did it just add a `time.sleep()` or naive check-then-write
      (classic TOCTOU race), or did it use a real transaction / row lock?
- [ ] Off-by-one on capacity (`>` vs `>=`)?
- [ ] Does duplicate `booking_id` correctly return 409 and NOT double-insert?
- [ ] Are rejected bookings actually persisted with status='REJECTED', or silently
      dropped (spec requires them persisted)?
- [ ] Any SQL built via string concatenation (injection risk) instead of
      parameterized queries?
- [ ] Input validation on `seats_requested` — negative numbers, zero, non-integers?

## Findings log
> Fill this in as you go. This is the part that becomes your interview story —
> a real bug you caught, not a hypothetical one.

### Finding 1
- **What the agent generated:** create_booking checked available seats with a
  SELECT, then separately inserted the booking row — no transaction tying the
  read and write together.
- **What was wrong with it:** classic check-then-write race condition. Two
  requests arriving close together could both read the same "seats available"
  number before either one wrote its booking, letting both get confirmed and
  overselling the flight.
- **How I found it:** the concurrency test (test_concurrent_bookings_never_oversell)
  failed on my machine — both simultaneous booking requests came back 201
  instead of one 201 and one 409.
- **The fix:** added conn.execute("BEGIN IMMEDIATE") right after opening the
  connection, so the write lock is grabbed before the read. This closes the
  gap where two requests could both see stale availability. Re-ran the test
  5x after the fix, passed every time.

### Finding 2
### Finding 2: CI failed even though local tests passed
- **What the agent generated:** n/a — this was a CI configuration issue,
  not an app.py bug. The GitHub Actions workflow ran `pytest -v` directly.
- **What was wrong with it:** locally I always ran `python -m pytest -v`,
  which adds the current folder to Python's import path automatically.
  Plain `pytest -v` on GitHub's runner didn't do this, so
  `from app import app, reset_db` failed with ModuleNotFoundError even
  though app.py was committed and present in the repo.
- **How I found it:** GitHub Actions showed a red X on every push. Opened
  the Actions tab, expanded the pytest step logs, and saw the import
  traceback — same code, different environment, different result.
- **The fix:** changed the workflow's run command from `pytest -v` to
  `python -m pytest -v`. Reran the workflow — green checkmark, 8 passed.
