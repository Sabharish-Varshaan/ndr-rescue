# Cost per rescued shipment

**There are no prices here yet.** Every value marked **CONFIRM** must be filled in from a real bill or a real count. The client's target is under ₹10.

## Formula
Use the same period for everything, for example one month.

```
                             H + A + M + D
₹ per rescued shipment  =  -----------------
                                   R

H = hosting    = app server + database
A = AI         = AI calls × (input tokens × input price + output tokens × output price)
M = messaging  = messages sent × price per message
D = desk time  = chats handled by a person × minutes per chat × ₹ per minute
R = rescued shipments
```

## Values to fill in
**Today A = 0:** `LLM_API_KEY` is not set on the live app, so there are no AI calls. The AI rows matter only after it is turned on.

| Symbol | Value | Where to get it | Status |
|---|---|---|---|
| H | App and database, ₹ per month | Railway bill, changed to rupees | **CONFIRM** |
| AI calls | Number per month | `DECISION` events with `source=ai`, **plus** failed and unsure calls, which the timeline does not count. Better: the provider's usage page | **CONFIRM** |
| Tokens per call | Input and output | Provider's usage page. Our code caps the output at 1,000 tokens per call | **CONFIRM** |
| AI prices | ₹ per token | Provider's price page | **CONFIRM** when the AI is turned on |
| Messages sent | Number per month | `AGENT_MESSAGE` and `HUMAN_MESSAGE` events | Can be counted |
| Price per message | ₹ | 0 for today's web chat. A real channel has its own price | **CONFIRM** |
| Chats handled by a person | Number per month | `HUMAN_TAKEOVER` events | Can be counted |
| Minutes per chat, ₹ per minute | Desk time and pay | Ask the client | **CONFIRM** |
| R | Rescued shipments | See below | **CONFIRM the definition** |

## Assumptions to confirm
1. **CONFIRM: what counts as rescued.** The right meaning is "delivered after our chat". Today we can only count fixes that the TMS confirmed.
   That number is likely higher than real rescues, so it would make the cost look lower than it is.
2. **CONFIRM: some of these parcels would have been saved anyway.** For a fair number, compare with a group that did not get the chat (see [week1.md](week1.md)).
3. **CONFIRM: is desk time included?** If the client only means software cost, set D to 0 and say so next to the result.
4. **CONFIRM: building cost is left out.** The formula covers running the service only.
5. **CONFIRM: tax and exchange rate** for bills in another currency.

## Check against the target
To stay under ₹10:

```
H + A + M + D  <  10 × R
```

H is almost the same with few or many parcels, so its share per rescue falls as R grows. A, M and D grow with the number of chats,
**including the chats that fail**.

## What a rescue is worth
The client's brief says one return costs the brand ₹150 to ₹200. So:

```
saving for the brand  =  R × (150 to 200)  −  (H + A + M + D)
```

**CONFIRM:** use this only with delivered parcels as R. A confirmed fix that is not delivered saves nothing.
