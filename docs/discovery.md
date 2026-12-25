# Discovery note: Dellivery NDR Rescue

**Client:** Ritu Malhotra, Head of Last-Mile Operations. **Pilot:** 5-day build.
**Sources:** client brief, kick-off call, 2,000 NDR events, 300 sample conversations.

## 1. The problem
About 18% of cash-on-delivery (COD) shipments fail on the first attempt. Each failure is an NDR (non-delivery report). If nobody fixes it, the parcel returns to the seller (RTO), costing the brand ₹150 to ₹200. The desk usually calls *after* the courier has marked the return, so speed comes first.

## 2. Users
| User | Needs |
|---|---|
| Customer | A quick fix in their own language, without a call |
| NDR desk (40 people, led by Fatima) | See every chat, take over when needed |
| Ops head (Ritu) | Number rescued, cost per rescue |
| TMS engineer (Karan) | No duplicate bookings, no overload |
| Courier | The right slot and address on the next run |

## 3. Process today
Delivery fails → NDR appears in the TMS → desk works from a spreadsheet → agent phones the customer (about 35% reached) → often too late → RTO.

## 4. What the data shows
| Failure reason | Share | Goal of the chat |
|---|---|---|
| Customer not reachable | 38% | Agree a new slot |
| Address issue | 23% | House number, landmark, valid pincode |
| Asked for later delivery | 14% | Agree a new slot |
| Customer refused | 13% | Confirm the return, or re-attempt |
| COD not ready | 12% | Switch to prepaid |

- **Language is missing on 31% of events** and never says "Hinglish". We guess first, then follow the customer.
- **"Stop" is ambiguous.** "STOP" is an opt-out. "Stop wasting my time" is abuse: close politely.
- **Customers type addresses into the chat**, so hiding only the stored ones is not enough.

## 5. Success metrics
| Metric | Today | Target (4 weeks) |
|---|---|---|
| RTO rate on pilot brands | 31% | Below 24% |
| Re-attempt success | Measure in week 1 | Above 70% |
| Median time to resolve | Measure in week 1 | Under 2 hours |
| First message after failure | Not given | Within 30 minutes |
| Cost per rescued shipment | Not given | Under ₹10 |
| Double bookings, messages after STOP | Not given | Zero |

**"Rescued"** means delivered after our chat. The sandbox does not simulate delivery, so the console counts confirmed fixes and says so.

## 6. Scope
**In:** polling the NDR feed (the webhook drops events), a chat per failure reason in English, Hindi, Hinglish and Tamil, a clear yes before every change (STOP acts at once), write-back with a timeline, one reminder and then the desk, and a console with filters, takeover and metrics.

**Out:** real WhatsApp messaging (needs approval, so we use a web chat), collecting payments (the TMS sends the link), refunds, discounts, product complaints, and voice calls.

## 7. Risks
| Risk | What we do |
|---|---|
| A write is saved but the answer is lost, and a retry double-books | One idempotency key per decision, then read the shipment back |
| TMS errors, or 30 requests a minute reached | Backoff, one shared rate limiter, slow polling |
| A date lands on a Sunday | Code checks dates, not the AI, and offers valid days |
| Wrong or unserved pincode | Check 6 digits, then the pincode endpoint |
| A promised discount | Fixed reply templates, checked by a test |
| Personal data reaches the AI or logs | The AI sees only allowed words; our own code reads addresses |
| Messaging someone who opted out | Checked before every send, reminders included |

## 8. Assumptions to confirm
1. **After an address fix** we save the address, and book a slot only if the customer picks one.
2. **STOP covers every parcel** of that phone number. Demo and eval chats block one parcel, because test NDRs share a phone.
3. **A date more than 3 days away:** we offer the nearest valid days.
4. **Message hours** were not discussed. Agree them with Ritu before a real rollout.
