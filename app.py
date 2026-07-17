import sqlite3
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

DB_PATH = "seat_guard.db"

app = FastAPI()


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def reset_db():
    conn = get_conn()
    conn.execute("DROP TABLE IF EXISTS bookings")
    conn.execute("DROP TABLE IF EXISTS flights")
    conn.execute("""
        CREATE TABLE flights (
            flight_id TEXT PRIMARY KEY,
            total_seats INTEGER NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE bookings (
            booking_id TEXT PRIMARY KEY,
            flight_id TEXT NOT NULL,
            passenger_name TEXT NOT NULL,
            seats_requested INTEGER NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (flight_id) REFERENCES flights(flight_id)
        )
    """)
    conn.commit()
    conn.close()


class SeedFlightRequest(BaseModel):
    flight_id: str
    total_seats: int


class BookingRequest(BaseModel):
    booking_id: str
    flight_id: str
    passenger_name: str
    seats_requested: int


@app.post("/_test/seed_flight")
def seed_flight(req: SeedFlightRequest):
    conn = get_conn()
    conn.execute(
        "INSERT INTO flights (flight_id, total_seats) VALUES (?, ?)",
        (req.flight_id, req.total_seats),
    )
    conn.commit()
    conn.close()
    return {"flight_id": req.flight_id, "total_seats": req.total_seats}


@app.get("/flights/{flight_id}/availability")
def availability(flight_id: str):
    conn = get_conn()
    flight = conn.execute(
        "SELECT total_seats FROM flights WHERE flight_id = ?", (flight_id,)
    ).fetchone()
    if flight is None:
        conn.close()
        return JSONResponse(status_code=404, content={"error": "flight not found"})

    total_seats = flight[0]
    booked = conn.execute(
        "SELECT COALESCE(SUM(seats_requested), 0) FROM bookings "
        "WHERE flight_id = ? AND status = 'CONFIRMED'",
        (flight_id,),
    ).fetchone()[0]
    conn.close()

    return {
        "flight_id": flight_id,
        "total_seats": total_seats,
        "seats_available": total_seats - booked,
    }


@app.post("/bookings")
def create_booking(req: BookingRequest):
    if req.seats_requested <= 0:
        return JSONResponse(status_code=400, content={"error": "seats_requested must be positive"})

    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE")

    flight = conn.execute(
        "SELECT total_seats FROM flights WHERE flight_id = ?", (req.flight_id,)
    ).fetchone()
    if flight is None:
        conn.close()
        return JSONResponse(status_code=404, content={"error": "flight not found"})

    existing = conn.execute(
        "SELECT 1 FROM bookings WHERE booking_id = ?", (req.booking_id,)
    ).fetchone()
    if existing is not None:
        conn.close()
        return JSONResponse(status_code=409, content={"error": "duplicate booking_id"})

    total_seats = flight[0]
    booked = conn.execute(
        "SELECT COALESCE(SUM(seats_requested), 0) FROM bookings "
        "WHERE flight_id = ? AND status = 'CONFIRMED'",
        (req.flight_id,),
    ).fetchone()[0]
    seats_available = total_seats - booked

    if req.seats_requested > seats_available:
        conn.execute(
            "INSERT INTO bookings (booking_id, flight_id, passenger_name, seats_requested, status) "
            "VALUES (?, ?, ?, ?, 'REJECTED')",
            (req.booking_id, req.flight_id, req.passenger_name, req.seats_requested),
        )
        conn.commit()
        conn.close()
        return JSONResponse(
            status_code=409,
            content={"error": "not enough seats available", "seats_available": seats_available},
        )

    conn.execute(
        "INSERT INTO bookings (booking_id, flight_id, passenger_name, seats_requested, status) "
        "VALUES (?, ?, ?, ?, 'CONFIRMED')",
        (req.booking_id, req.flight_id, req.passenger_name, req.seats_requested),
    )
    conn.commit()
    conn.close()

    return JSONResponse(
        status_code=201,
        content={
            "booking_id": req.booking_id,
            "flight_id": req.flight_id,
            "passenger_name": req.passenger_name,
            "seats_requested": req.seats_requested,
            "status": "CONFIRMED",
        },
    )