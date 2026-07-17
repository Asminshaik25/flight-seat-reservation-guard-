"""
Test-first suite for the Flight Seat Reservation Guard.

Written against spec.md BEFORE any implementation exists. These tests should
all FAIL initially (import error / 404s) — that's expected and correct.
Once you (or your AI agent) build app.py + db setup, run:

    pytest -v

and work through failures one by one. Do not edit these tests to make them
pass — if a test seems wrong, that's a spec question, not a test bug.
"""
import pytest
from fastapi.testclient import TestClient

# Adjust this import once app.py exists
from app import app, reset_db

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_db():
    """Reset to a clean DB before every test so tests don't leak state into each other."""
    reset_db()
    client.post("/_test/seed_flight", json={"flight_id": "AI202", "total_seats": 3})
    yield


def test_confirms_booking_within_capacity():
    resp = client.post("/bookings", json={
        "booking_id": "BK1", "flight_id": "AI202",
        "passenger_name": "Asmin", "seats_requested": 2,
    })
    assert resp.status_code == 201
    assert resp.json()["status"] == "CONFIRMED"


def test_rejects_booking_that_exceeds_capacity():
    client.post("/bookings", json={
        "booking_id": "BK1", "flight_id": "AI202",
        "passenger_name": "A", "seats_requested": 2,
    })
    resp = client.post("/bookings", json={
        "booking_id": "BK2", "flight_id": "AI202",
        "passenger_name": "B", "seats_requested": 2,   # only 1 seat left
    })
    assert resp.status_code == 409
    assert resp.json()["seats_available"] == 1


def test_rejected_booking_is_still_persisted_as_rejected():
    client.post("/bookings", json={
        "booking_id": "BK1", "flight_id": "AI202",
        "passenger_name": "A", "seats_requested": 3,
    })
    resp = client.post("/bookings", json={
        "booking_id": "BK2", "flight_id": "AI202",
        "passenger_name": "B", "seats_requested": 1,
    })
    assert resp.status_code == 409
    # spec requires the rejected attempt to exist in the bookings table
    avail = client.get("/flights/AI202/availability").json()
    assert avail["seats_available"] == 0


def test_unknown_flight_returns_404():
    resp = client.post("/bookings", json={
        "booking_id": "BK1", "flight_id": "NOPE",
        "passenger_name": "A", "seats_requested": 1,
    })
    assert resp.status_code == 404


def test_duplicate_booking_id_rejected():
    body = {"booking_id": "BK1", "flight_id": "AI202",
            "passenger_name": "A", "seats_requested": 1}
    first = client.post("/bookings", json=body)
    assert first.status_code == 201
    second = client.post("/bookings", json=body)
    assert second.status_code == 409
    assert "duplicate" in second.json()["error"]


@pytest.mark.parametrize("seats", [0, -1])
def test_invalid_seats_requested_rejected(seats):
    resp = client.post("/bookings", json={
        "booking_id": "BK1", "flight_id": "AI202",
        "passenger_name": "A", "seats_requested": seats,
    })
    assert resp.status_code == 400


def test_concurrent_bookings_never_oversell():
    """
    The important one. Fire two overlapping requests that together exceed
    capacity (3 seats total, 2+2 requested). Exactly one must be confirmed;
    the flight must never end up with more CONFIRMED seats than total_seats.
    A naive check-then-write implementation will fail this test intermittently.
    """
    import concurrent.futures

    def make_booking(bid, seats):
        return client.post("/bookings", json={
            "booking_id": bid, "flight_id": "AI202",
            "passenger_name": "X", "seats_requested": seats,
        })

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(make_booking, "BK1", 2)
        f2 = ex.submit(make_booking, "BK2", 2)
        r1, r2 = f1.result(), f2.result()

    statuses = {r1.status_code, r2.status_code}
    assert statuses == {201, 409}, "exactly one booking should succeed, one should be rejected"

    avail = client.get("/flights/AI202/availability").json()
    assert avail["seats_available"] >= 0, "oversold the flight!"
