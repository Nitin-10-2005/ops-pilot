# Inventory decision engine

```mermaid
flowchart LR
  Forecast["Published forecast and its origin"] --> Inputs["Analyst chooses stock, lead time and costs"]
  Inputs --> Sim["Compare replenishment policies"]
  Sim --> Saved["Optional saved scenario"]
  Sim --> Pending["Submit recommendation and record event"]
  Pending --> Review["Manager reviews forecast context and assumptions"]
  Review --> Decision["Approve or reject and append audit event"]
```

The single-decision simulator compares no new purchase, period-end order-up-to and time-phased replenishment. Repeated ordering also evaluates a reorder-point policy and supports deterministic demand and supplier disruptions. Start-of-day receipts precede demand. A negative ending balance carries backorders to the next day.

Holding cost charges daily ending on-hand units. Shortage cost charges daily outstanding backorders. A repeated-order simulation can add fixed cost per order. Immediate fill rate and cycle service measure different outcomes. The purchasing-cap optimizer enumerates feasible policy combinations for up to seven series, using decimal purchasing costs. It minimizes simulated operating cost under the cap, with separate spend and risk reporting. Input values and outcomes are simulated.

PostgreSQL stores saved scenarios independently of requests for approval. A client request ID makes retries idempotent. Manager decisions serialize on the recommendation row and append an audit event in the same transaction.

[Inventory math and verification exercises](../LEARNING_GUIDE.md#8-follow-each-business-transaction) · [Single-cycle engine](../backend/inventory.py) · [Repeated-order engine](../backend/multi_period.py) · [Authorization and transactions](../backend/recommendations.py)
