# TMS sandbox notes

Explored 2026-12-23 with `scripts/explore_tms.py`. No personal data here.

## Basics
- Base URL: `https://d2fx6o52qv8n2b.cloudfront.net`. Auth: `Authorization: Bearer <key>`.
- Limit: 30 requests/minute per key (429 + `Retry-After`). The script waits 2.1 s between calls.
- Flaky: one random **500** came back on a GET (pincode). One retry fixed it.
- Errors look like `{"error": {"code": "BAD_DATE", "message": "..."}}`, with status 422.

## Endpoints we tried
| Call | Result |
|---|---|
| `GET /v1/ndr?status=open&page=1&per_page=2` | 200. `{data, page, per_page, total, next_page}`. total = 2000, next_page = 2 |
| `POST /v1/sandbox/ndr` | 201. Returns an NDR object with a new `awb` (prefix `DLVS`) |
| `GET /v1/shipments/{awb}` | 200. `status`, `address`, `next_attempt`, `opted_out`, `timeline[]` |
| `GET /v1/pincodes/{pin}` | 200 always. `{pincode, valid, serviceable}` |
| `POST /v1/shipments/{awb}/reattempt` | 200. Status becomes `REATTEMPT_SCHEDULED` and `next_attempt` is filled |

## NDR object fields
`ndr_id, awb, brand, reason_code, courier_remark, attempt_no, attempted_at (UTC),
payment_mode, cod_amount, customer{name, phone, preferred_language}, address{line1, city, pincode}, items[]`.
Personal fields: `customer.name`, `customer.phone`, `address.line1`. Mask these.

## Things we learned
1. **Reason codes are UPPERCASE** in the feed (e.g. `CUSTOMER_NOT_REACHABLE`). The sandbox
   accepted a made-up lowercase code without complaint. It does **not** validate `reason_code`.
2. **`preferred_language` can be `null`**. This matches the discovery note (31% missing).
3. **Pincode: `valid` and `serviceable` are separate.** `12345` → valid false. `000000` → valid true but
   not serviceable. `110001` → valid but not serviceable. `400013` → serviceable. Check both, and
   never write an address unless `serviceable` is true. The endpoint returns 200 even for bad pincodes.
4. **Idempotency works.** The same re-attempt sent twice with the same `Idempotency-Key` gave
   two identical 200 responses and only **one** `REATTEMPT_SCHEDULED` in the timeline.
5. **Date window is enforced:** "date must be between <today> and <today+3>" (IST), code `BAD_DATE`.
6. **Sunday error not seen yet.** Today is Wednesday, so the next Sunday (+4 days) is outside the
   window and we got the range error instead. Re-run on a Thursday to Saturday to see the Sunday message.
   Our own code must still block Sundays before calling the API.
7. Timestamps are UTC (`Z`), but date rules are in IST. Convert before checking "today".

## Open questions
- What does a repeated Idempotency-Key with a *different* body do?
- What happens if you re-attempt a shipment that is already `REATTEMPT_SCHEDULED`, with a new key?
- The exact Sunday error code.

## Write endpoints (checked 2026-12-23 with `scripts/explore_writes.py`, one fresh test NDR each)
All returned 200 and the updated shipment.
| Call | Body | Shipment fields that change | Timeline event |
|---|---|---|---|
| `POST .../reattempt` | `{date, slot, note}` | `status` → `REATTEMPT_SCHEDULED`, `next_attempt` → `{date, slot}` | `REATTEMPT_SCHEDULED` |
| `POST .../address` | `{line1, landmark, city, pincode}` | `address` (now includes `landmark`) | `ADDRESS_UPDATED` |
| `POST .../payment-mode` | `{"mode": "prepaid"}` | `payment_mode` `COD` → `PREPAID_PENDING`, `payment_link` filled | `PAYMENT_LINK_SENT` |
| `POST .../rto` | `{reason}` | `status` → `RTO_CONFIRMED` | `RTO_CONFIRMED` |
| `POST .../opt-out` | `{}` | `opted_out` → `true` | `CUSTOMER_OPTED_OUT` |

**Watch out:** the `ADDRESS_UPDATED` timeline `detail` contains the address line in plain text.
`mask()` masks by key name only, so timeline details can leak personal data. Never log timeline details.

## Re-booking an already scheduled shipment (checked 2026-12-23, `scripts/explore_rebook.py`)
Booked `morning`, then booked `evening` on the same date with a **new** Idempotency-Key.
- Both calls returned 200. No error, no conflict.
- `next_attempt` was **replaced** by the evening slot. There is one active booking, not two.
- The timeline shows **two** `REATTEMPT_SCHEDULED` events (morning, then evening). So counting
  timeline events does not count active bookings. Read `next_attempt` for the current booking.
- So a new key with a different slot is a valid way to change the slot. The danger is a retry with a
  new key and the *same* body: it adds noise to the timeline and to the courier's history. Always reuse the key.
