# Agent Mandate — investor brief

## The wedge

Payments infrastructure proves that money moved. It rarely proves what a human meant an AI agent to buy. Agent Mandate is the pre-payment authority and post-payment evidence layer between an agent and existing rails.

## Initial customer

Platforms and enterprises letting agents procure cloud compute, data, software or operational services. Their immediate problem is not settlement; it is bounding delegated spend and reconstructing incidents.

## Product

- Human-readable mandate creation.
- Agent identity and policy binding.
- Real-time admission API.
- Per-action, rolling and aggregate exposure limits.
- Revocation and recovery semantics.
- Provider-linked receipts and dispute packets.

## Business model hypothesis

Usage-priced admission and receipt API plus enterprise policy management, retention, integrations and assurance exports. This remains a hypothesis until design partners demonstrate willingness to pay.

## What is working now

The public reference implementation has 30 automated tests and an interactive demonstration. It blocks altered payees, category laundering, purpose changes, currency switching, overspend, duplicate intents, stale fences and post-revocation dispatch. It preserves unresolved exposure until a provider observation arrives.

## What is not yet validated

- Production identity and signing approach.
- Non-bypass integration with a real rail.
- Provider webhook authenticity and finality.
- Customer willingness to pay.
- Dispute workflow ownership and regulatory perimeter.

## Next proof points

1. Ten interviews with agent platforms, finance teams and payment providers.
2. Two design partners supplying real mandate requirements.
3. One sandbox adapter to an existing payment rail.
4. A red-team report covering bypass, replay and stale revocation.
5. First 1,000 synthetic or sandbox decisions with zero policy-escaping allows.

## DM line

> Agent Mandate proves what a human authorised and lets an AI agent spend only inside it—30 automated tests already cover altered payees, overspend, replay, revocation and disputes.

