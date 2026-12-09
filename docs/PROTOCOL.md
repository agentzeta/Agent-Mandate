# Agent Mandate Protocol 0.1

## Objects

### Mandate

A human-issued constraint set binding an agent identity to a purpose, currency, eligible beneficiaries/categories, per-payment limit, aggregate limit, validity interval, policy version, revocation epoch and dispatch fence.

### Payment request

An exact object containing `agent_id`, `beneficiary`, `merchant_category`, integer `amount`, `currency`, exact `purpose` and unique `nonce`.

### Decision receipt

An immutable decision record binding the mandate, canonical request digest, operation identifier, decision reasons, reserved amount, policy version and mandate epoch. An allowed payment begins in `UNKNOWN`, not `CONFIRMED`.

### Outcome observation

A provider-specific assertion that resolves an allowed operation to `CONFIRMED`, `FAILED` or `REVERSED`, with a provider reference and stated finality basis.

### Dispute record

A time-bounded challenge attached to a terminal receipt. This prototype records a dispute; it does not adjudicate liability or compel a reversal.

## Invariants

1. The agent cannot widen its mandate through the payment request.
2. Currency, purpose, beneficiary and category changes require a new human mandate.
3. `spent + reserved + proposed <= total_limit` at authorisation.
4. A logical request cannot be dispatched twice under new operation identifiers.
5. Revocation blocks new operations but does not erase unresolved obligations.
6. A dispatch attempt is not a successful payment.
7. A terminal provider observation cannot be contradicted silently.
8. Disputes reference the exact operation receipt.

## Integration boundary

Production integrations must independently provide identity assurance, human signing, secure agent credential isolation, provider idempotency, signed provider observations, distributed concurrency control, data retention and regulatory analysis. The protocol is designed to sit before existing wallets, cards, stablecoin transfers or x402-style payment endpoints.

