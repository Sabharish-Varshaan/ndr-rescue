# Discovery note: Dellivery NDR Rescue

**Client:** Ritu Malhotra, Head of Last-Mile Operations. **Pilot:** 5-day build.
**Sources:** client brief, kick-off call, 2,000 NDR events, 300 sample conversations.

## 1. The problem

About 18% of cash-on-delivery (COD) shipments fail on the first attempt. Each failure is an NDR (non-delivery report). If nobody fixes it, the parcel returns to the seller (RTO), costing the brand ₹150 to ₹200.

The desk usually reaches customers *after* the courier has marked the parcel for return. So the main problem is speed, and automation should win that first.

## 2. Users

| User | Needs |
|---|---|
| Customer | A quick fix in their own language, without a call |
| NDR desk (40 people, led by Fatima) | See every chat, and take over when needed |
| Ops head (Ritu) | Number rescued and cost per rescue |
| TMS engineer (Karan) | No duplicate bookings, no overload |
| Courier | The correct slot and address on the next run |

## 3. Process today

Delivery fails → NDR appears in the TMS → desk works from a spreadsheet → agent phones the customer (about 35% reached) → often too late → RTO.

## 4. What the data shows

| Failure reason | Share of 2,000 | Conversation goal |
|---|---|---|
| Customer not reachable | 38% | Agree a new slot |
| Address issue | 23% | House number, landmark, valid pincode |
| Asked for later delivery | 14% | Agree a new slot |
| Customer refused | 13% | Confirm the return, or re-attempt |
| COD not ready | 12% | Switch to prepaid |

- **Language is missing on 31% of events**, and the field never says "Hinglish". We open with a best guess, then follow the language the customer writes in.
- **"Stop" is ambiguous.** "STOP" is a legal opt-out, but "stop wasting my time" is labelled as abuse: close politely with no write-back.
- **Customers type addresses into the chat**, so masking only the stored phone and address would still leak personal data to the AI provider.

## 5. Success metrics

| Metric | Today | Target (4 weeks) |
|---|---|---|
| RTO rate on pilot brands | 31% | Below 24% |
| Re-attempt success | Not given, measure in week 1 | Above 70% |
| Median time to resolve | Not given, measure in week 1 | Under 2 hours |
| First message after failed attempt | Not given | Within 30 minutes |
| Cost per rescued shipment | Not given | Under ₹10 |
| Duplicate re-attempts, messages after STOP | Not given | Zero |

**"Rescued"** means the parcel was delivered after our conversation. The sandbox does not simulate delivery, so the demo console counts confirmed fixes and labels them that way.

## 6. Scope

**In scope**
- Poll the NDR feed. Polling is the source of truth because the webhook drops events.
- One conversation flow per failure reason, in English, Hindi, Hinglish and Tamil.
- Confirm with the customer before every change to the shipment. STOP is the exception and acts immediately.
- Write-back for re-attempt, address, prepaid, RTO and opt-out, with a timeline.
- One reminder, then hand over to the desk.
- Ops console with filters, chat view, human takeover and metrics.

**Out of scope**
- Real WhatsApp Business messaging (needs approval, so we use a web chat).
- Collecting payments (the TMS sends the payment link).
- Refunds, discounts, or complaints about the product.
- Outbound voice calls, unless the core is finished early.

## 7. Risks

| Risk | What we do |
|---|---|
| A write succeeds but its response is lost, and a retry double-books | Reuse one Idempotency-Key per decision, then read the shipment back |
| TMS returns 500s, or we hit 30 requests a minute | Backoff, one shared rate limiter, and slow polling that leaves room for customer replies |
| "Day after tomorrow" lands on a Sunday | Code checks the date, not the AI, and offers the next valid day |
| Wrong or unserved pincode | Check 6 digits, then the pincode endpoint, before writing |
| AI promises a discount | Fixed reply templates, and a test that checks every template |
| Personal data reaches the AI provider or logs | The AI sees only words from an allowed list; our own code reads addresses |
| Messaging someone who opted out | Opt-out is checked before every send, including reminders |

## 8. Open questions and assumptions

1. **After an address fix, should we also book a re-attempt?** The samples expect only the address update. We save the address, then book a slot only if the customer picks one.
2. **Does STOP cover one shipment or every order from that customer?** The call says "never message them again", so we block the phone number across all shipments. Demo and eval chats block one shipment, because all sandbox test NDRs share one phone.
3. **What if the customer wants a date more than 3 days away?** We offer the nearest valid days.
4. **Which hours may we message customers?** Not discussed. To confirm with Ritu before a real rollout.
