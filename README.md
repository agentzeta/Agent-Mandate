# Agent Mandate

[![tests](https://github.com/agentzeta/Agent-Mandate/actions/workflows/tests.yml/badge.svg)](https://github.com/agentzeta/Agent-Mandate/actions/workflows/tests.yml)
[![pages](https://github.com/agentzeta/Agent-Mandate/actions/workflows/pages.yml/badge.svg)](https://github.com/agentzeta/Agent-Mandate/actions/workflows/pages.yml)

**Human intent, enforceable at the moment an AI agent pays.**

Agent Mandate is not a wallet, card or payment rail. It is a reference mandate layer that answers six questions before and after an agent payment:

1. Who authorised the agent?
2. What purpose, beneficiary and merchant category were allowed?
3. What per-payment and aggregate limits remain?
4. Was authority still current at dispatch?
5. What did the payment provider ultimately report?
6. What evidence exists if the human disputes the transaction?

[**Open the interactive demo**](https://agentzeta.github.io/Agent-Mandate/) · [Protocol](docs/PROTOCOL.md) · [Investor brief](docs/INVESTOR_BRIEF.md)

Current release: **v0.1 reference mandate engine and interactive payment simulation**.

## One line and one number

> Agent Mandate proves what a human authorised and constrains an agent to spend inside it; **30 automated tests** cover altered payees, category laundering, overspend, replay, revocation, unresolved outcomes, disputes and audit tampering.

## Run locally

```bash
python -m unittest discover -s tests -v
python -m http.server 8000
```

Open `http://localhost:8000` for the browser demo.

## Reference flow

```mermaid
flowchart LR
    H[Human mandate] --> G[Mandate gate]
    A[Agent request] --> G
    G -->|allow + reserve| P[Existing payment rail]
    G -->|deny or escalate| X[No dispatch]
    P --> R[Outcome receipt]
    R --> E[Audit and dispute packet]
```

The rail remains responsible for moving money. Agent Mandate supplies a portable authority object, a deterministic decision and an evidence receipt.

## Implemented in v0.1

- Exact payment-request schema and canonical SHA-256 digest.
- Human, agent, purpose, currency, beneficiary and merchant-category binding.
- Per-payment and aggregate limits that include unresolved reservations.
- Idempotent retries and duplicate-intent rejection.
- Revocation epoch and stale-fence rejection.
- `UNKNOWN` outcome state until a provider observation arrives.
- Evidence-linked disputes and a bounded dispute window.
- Hash-chained local audit record with tamper detection.
- Dependency-free interactive browser demonstration.

## Honest boundary

This repository is a reference evaluator using synthetic payments. It does not hold money, custody keys, authenticate humans or agents, connect to a payment provider, determine legal liability, guarantee non-bypass or adjudicate disputes. Provider outcome authenticity must be supplied by a real adapter. The browser demonstration mirrors the rules but does not call the Python engine.

## Relationship to AgentAssure

[AgentAssure](https://github.com/agentzeta/agent-assure) is the broader authority, reconciliation and evidence research engine. Agent Mandate is the focused payment product surface: mandate issuance, payment admission, receipts and dispute evidence. Production adapters and unpublished implementation work remain outside this public repository.

## Contact

Arifa Khan · frontierstack@proton.me

