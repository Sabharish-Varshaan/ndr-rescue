# Cost per rescued shipment

## The answer
**Messages cost about ₹0.92 per rescued shipment, if 40% of the chats end in a rescue.** The client's target is under ₹10.

> **Not included: hosting and desk staff time.** These are real costs, and we have no numbers for them yet. So this is
> **not** the full cost of a rescue. It is the cost of WhatsApp messages only.

| Chats that end in a rescue | ₹ per rescued shipment | Left under ₹10 for hosting and desk time |
|---|---|---|
| 20% | **₹1.85** | ₹8.15 |
| 40% | **₹0.92** | ₹9.08 |
| 60% | **₹0.62** | ₹9.38 |

**It reaches ₹10 at a rescue rate of about 3.7%,** which is 1 rescue in about 27 chats. Below that, messages alone cost more than the target.

The three rescue rates are examples, not results. The real rate is measured in [week 1](week1.md).

## How it is calculated
```
₹ per chat     =  messages per chat × price per message × (1 + GST)
               =  2.72 × ₹0.115 × 1.18
               =  ₹0.37

₹ per rescue   =  ₹ per chat ÷ rescue rate
```
We pay for every chat, also for the ones that fail. That is why a low rescue rate makes each rescue more expensive.

| Input | Value | Where it comes from |
|---|---|---|
| Messages per chat | 2.72 | **Measured:** 817 messages from us in the 300 sample chats. `scripts/run_eval.py` prints it |
| Price per message | ₹0.115 | **Confirmed on Meta's own rate card:** India, utility and service messages, in rupees, from 1 October 2026 (the file "INR list rates" on [Meta's pricing page](https://developers.facebook.com/docs/whatsapp/pricing), read on 26 December 2026) |
| GST | 18% | Assumption, accepted by the project owner. Meta's rate card does not mention tax |
| AI | Not included | Switched on on 26 December 2026. At most about $0.02 a day with our cap (see below) |

## Assumptions
1. **The price is Meta's list price, without a reseller.** A reseller can charge more. [AiSensy](https://m.aisensy.com/blog/whatsapp-pricing-update-october-2026/) charges ₹0.145.
   At that price the three results are ₹2.33, ₹1.16 and ₹0.78, and ₹10 is reached at about 4.7%.
2. **GST is a full cost.** If the client can claim it back, messages are cheaper: ₹0.78 at a 40% rescue rate.
3. **No free messages are counted.** Meta gives 1,000 free service messages a month for each business number. We ignore them to be careful.
4. **Every delivered message from us is charged once, and messages from customers are free.** Confirmed on Meta's pricing page.
5. **No message is a marketing message.** Those have another price.
6. **Real chats may be longer than the samples.** The eval sends no reminders. With one reminder in each of the 21 sample chats without a reply,
   the average is 2.79 messages, and the cost at 40% is ₹0.95.
7. **"Rescued" should mean delivered after our chat.** Today the console counts fixes the TMS confirmed, which is likely a higher number.
   Using it would make the cost look too low.
8. **Some parcels would be saved without us.** A comparison group shows how many.

Today the app uses a web chat, so it pays no message price at all. This page is about the cost with WhatsApp, which is not built yet.

## The full formula
```
₹ per rescued shipment = (messages + AI + hosting + desk time) ÷ rescued shipments
```
| Still missing | Where to get it |
|---|---|
| Hosting, ₹ per month | **CONFIRM** from the Railway bill (app and database) |
| Desk time: chats taken over × minutes × ₹ per minute | Chats: `HUMAN_TAKEOVER` events. Minutes and pay: **CONFIRM** with the client |
| AI: calls × tokens × price | **Measured in the second test:** 445 input and 45 output tokens per call on average. Groq's page shows $0.33 and $0.71 per million tokens ([source](https://console.groq.com/docs/model/openai/gpt-oss-120b), read on 26 December 2026), so about $0.18 per 1,000 calls. With our cap of 90 calls in 24 hours, that is at most about $0.02 a day: under ₹2 while a dollar costs less than ₹100 |

The more parcels are rescued, the smaller the hosting share of each one. Message and desk cost grow with the number of chats.

## What a rescue is worth
The client's brief says one return costs the brand ₹150 to ₹200. A delivered parcel saves that amount, minus the full cost above.
