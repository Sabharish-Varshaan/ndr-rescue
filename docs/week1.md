# Week 1 of a real rollout: what to measure

**Goal of week 1:** learn today's real numbers, and prove we do no harm. The client's targets are for week 4.

## Before day 1
- [ ] A real channel that brings the chat to the customer. Today nothing sends the link
- [ ] Delivery results from the TMS or the client. Without them we cannot measure rescues
- [ ] Agree with the client: message hours, which brands, and who on the desk watches flagged chats
- [ ] Turn the eval endpoints off (`EVAL_ENABLED=false`)
- [ ] Keep a comparison group: some NDRs handled only by the desk, as today. Agree the size with the client

## Every day: must be zero
If one of these is not zero, stop the outreach and find the cause.

| Check | How |
|---|---|
| Messages after STOP | Any bot or desk message later than `OPTED_OUT` for the same phone, except the one confirmation that messages are off |
| Double bookings | More than one `reattempt` write with the same details for one parcel, and complaints from couriers |
| Changes without a yes | Read a sample of chats that have a write |
| Promises of money | Read the desk's replies. The bot's texts are fixed |
| Personal data in logs or AI prompts | Read a sample of the logs. Turn on nothing that logs prompts |

## The client's targets
| Measure | Before | Week 4 target | Do we have it? |
|---|---|---|---|
| RTO rate on pilot brands | 31% | Below 24% | No. Needs delivery and return results |
| Re-attempt success | **Measure in week 1** | Above 70% | No. Needs delivery results |
| Median time to resolve | **Measure in week 1** | Under 2 hours | Yes, in the console. It starts at our first message, not at the failed attempt |
| Failed attempt to first message | **Measure in week 1** | Within 30 minutes | No. We do not save the TMS's `attempted_at` time yet |
| Cost per rescued shipment | **Measure in week 1** | Under ₹10 | Message cost is estimated in [cost.md](cost.md). Hosting, desk time and the real rescue rate are missing |

## Is the chat working?
| Measure | Why | Source |
|---|---|---|
| Customers who reply | The desk reaches about 35% by phone today | Chats with a customer message ÷ chats opened |
| Replies after the reminder | Is one reminder worth it? | `reminder_sent_at`, then a customer message |
| Confirmed fixes, by reason and language | Shows the weak flow | `tms_writes` and the console filters |
| Messages the rules did not understand | New wordings to add | `DECISION` events with `intent=unsure` or `source=ai` |
| Wrong understanding | The number that matters most | A person reads a sample of chats each day and marks each one right or wrong |
| Chats that need the desk, and why | The desk's workload | `DESK_FLAGGED` events and their reason |
| Opt-outs | Are we annoying people? | `OPTED_OUT` events ÷ chats opened |

## Is the system healthy?
| Measure | Source |
|---|---|
| TMS writes that end `failed` or `unknown` | `tms_writes.status` |
| TMS errors and rate-limit answers (500, 429) | App log, with INFO messages turned on |
| How long one full poll takes | Compare with the 5-minute interval |
| Restarts and `/health` failures | Railway |

## End of the week
1. Write down the "before" numbers, and agree them with the client.
2. List the ten most common messages we did not understand. Add tests first, then rules.
3. Ask the desk what slowed them down.
4. Decide together: more brands, the same brands, or stop and fix.
