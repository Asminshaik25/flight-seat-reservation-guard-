# Spec: Flight Seat Reservation Guard

## Goal
A small service that lets agents reserve seats on a flight without ever overselling
inventory, even when multiple booking requests arrive at (nearly) the same time.

## Data model (SQLite)
```sql
CREATE TABLE flights (
    flight_id TEXT PRIMARY KEY,
    total_seats INTEGER NOT NULL
);

CREATE TABLE bookings (
    booking_id TEXT PRIMARY KEY,
    flight_id TEXT NOT NULL,
    passenger_name TEXT NOT NULL,
    seats_requested INTEGER NOT NULL,
    status TEXT NOT NULL,          -- 'CONFIRMED' or 'REJECTED'
    FOREIGN KEY (flight_id) REFERENCES flights(flight_id)
);
```

## Endpoint: `POST /bookings`

**Request body:**
```json
{
  "booking_id": "BK123",
  "flight_id": "AI202",
  "passenger_name": "Asmin Shaik",
  "seats_requested": 2
}
```

**Behavior:**
1. Look up the flight. If it doesn't exist -> `404`, body `{"error": "flight not found"}`.
2. Sum `seats_requested` across all `CONFIRMED` bookings for that flight.
3. If `already_booked + seats_requested > total_seats` -> reject:
   insert a row with `status='REJECTED'`, return `409` with
   `{"error": "not enough seats available", "seats_available": N}`.
4. Otherwise -> confirm: insert a row with `status='CONFIRMED'`, return `201` with the
   booking record.
5. `seats_requested` must be a positive integer (>0). Otherwise -> `400`.
6. `booking_id` must be unique. If it already exists -> `409`
   `{"error": "duplicate booking_id"}`.
7. **Concurrency requirement:** if two requests for the same flight arrive at the same
   time and together they would exceed capacity, only the number of seats actually
   available may be confirmed — never both if it would oversell. (This is the part
   most naive AI-generated implementations get wrong — see rules.md.)

## Endpoint: `GET /flights/{flight_id}/availability`
Returns `{"flight_id": ..., "total_seats": ..., "seats_available": ...}`.

## Out of scope (don't build these)
- Auth, payments, cancellations. Keep the surface area small — the point of this
  exercise is depth on correctness and concurrency, not breadth of features.
