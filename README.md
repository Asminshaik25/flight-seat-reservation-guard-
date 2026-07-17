# Flight Seat Reservation Guard

A small FastAPI + SQLite service that prevents flight overbooking, built as an
exercise in **test-first, AI-assisted development** — writing the spec and
tests before any implementation exists, having an AI coding agent implement
against them, and auditing the generated code rather than trusting it blindly.

## What it does

`POST /bookings` reserves seats on a flight and guarantees the flight is never
oversold, even when multiple booking requests arrive at the same time.
`GET /flights/{flight_id}/availability` returns live seat availability.

Full behavior is defined in [`spec.md`](spec.md).

## Process

1. **[`spec.md`](spec.md)** — technical spec written first, defining the API
   contract and the concurrency requirement.
2. **[`tests/test_bookings.py`](tests/test_bookings.py)** — an 8-test PyTest
   suite written directly against the spec, before `app.py` existed. Confirmed
   all tests failed on an empty codebase before writing any implementation.
3. **[`rules.md`](rules.md)** — constraints given to the AI coding agent, plus
   the audit checklist used to review its output, and a findings log.
4. **`app.py`** — implemented by an AI coding agent against the spec and test
   suite, then reviewed by hand.

## What the audit caught

The agent's first implementation checked seat availability with a `SELECT`,
then separately inserted the booking — a classic check-then-write race
condition, with no transaction tying the two together. The test suite passed
locally in one environment purely due to incidental timing, but reproduced
reliably as a real failure on a second machine: two simultaneous requests for
the same remaining seats both got confirmed, overselling the flight.

**Fix:** wrapped the check-and-insert in an explicit `BEGIN IMMEDIATE`
transaction so the write lock is acquired before the read, closing the race
window. Verified with repeated runs of the concurrency test post-fix.

Full writeup: [`rules.md`](rules.md#findings-log).

## Running it

```bash
pip install fastapi uvicorn pytest httpx
pytest -v          # 8 passed
uvicorn app:app --reload   # run the API locally
```

## CI

Every push runs the full test suite via GitHub Actions
([`.github/workflows/tests.yml`](.github/workflows/tests.yml)) — no change
merges without passing the guardrail tests.

## Stack

FastAPI, SQLite, PyTest, GitHub Actions.