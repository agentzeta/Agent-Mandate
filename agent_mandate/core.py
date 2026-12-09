"""Reference mandate layer for agent payments.

This module moves no money and holds no credentials.  It evaluates a payment
request against a human-approved mandate, reserves capacity before dispatch,
and records the eventual provider outcome without confusing an attempted
payment with a completed one.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
import uuid
from dataclasses import dataclass, asdict
from typing import Any, Iterable


class Denied(ValueError):
    """Raised when a request is outside its mandate or otherwise malformed."""


def _canonical(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def canonical_digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def _bounded_amount(value: Any, name: str = "amount") -> int:
    if type(value) is not int or not 0 < value <= 2**53 - 1:
        raise Denied(f"{name} must be a positive bounded integer")
    return value


def _nonempty(value: Any, name: str, maximum: int = 256) -> str:
    if not isinstance(value, str) or not value or len(value) > maximum:
        raise Denied(f"invalid {name}")
    return value


@dataclass(frozen=True)
class Receipt:
    receipt_id: str
    mandate_id: str
    request_digest: str
    operation_id: str
    decision: str
    reason_codes: tuple[str, ...]
    amount: int
    currency: str
    beneficiary: str
    merchant_category: str
    status: str
    policy_version: str
    mandate_epoch: int
    created_at: int
    provider_reference: str | None = None
    finality_basis: str = "unresolved"
    dispute_status: str = "NONE"


class MandateEngine:
    """In-memory, deterministic reference evaluator for synthetic payments."""

    REQUIRED_REQUEST_FIELDS = {
        "agent_id",
        "beneficiary",
        "merchant_category",
        "amount",
        "currency",
        "purpose",
        "nonce",
    }

    def __init__(self, now=None):
        self._now = now or (lambda: int(time.time()))
        self.mandates: dict[str, dict[str, Any]] = {}
        self.operations: dict[str, dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []

    def _event(self, kind: str, data: dict[str, Any]) -> None:
        previous = self.events[-1]["hash"] if self.events else "GENESIS"
        body = _canonical({"sequence": len(self.events) + 1, "kind": kind, "data": data})
        self.events.append(
            {"sequence": len(self.events) + 1, "kind": kind, "body": body,
             "previous": previous, "hash": hashlib.sha256((previous + body).encode()).hexdigest()}
        )

    def create_mandate(
        self,
        *,
        human_id: str,
        agent_id: str,
        purpose: str,
        currency: str,
        per_payment_limit: int,
        total_limit: int,
        valid_until: int,
        allowed_beneficiaries: Iterable[str] = (),
        allowed_categories: Iterable[str] = (),
        policy_version: str = "agent-mandate/0.1",
        dispute_window_seconds: int = 7 * 24 * 3600,
    ) -> dict[str, Any]:
        now = self._now()
        human_id = _nonempty(human_id, "human_id")
        agent_id = _nonempty(agent_id, "agent_id")
        purpose = _nonempty(purpose, "purpose", 512)
        currency = _nonempty(currency, "currency", 12).upper()
        policy_version = _nonempty(policy_version, "policy_version")
        _bounded_amount(per_payment_limit, "per_payment_limit")
        _bounded_amount(total_limit, "total_limit")
        if per_payment_limit > total_limit:
            raise Denied("per-payment limit cannot exceed total limit")
        if type(valid_until) is not int or not now < valid_until <= now + 365 * 24 * 3600:
            raise Denied("valid_until must be within one year")
        if type(dispute_window_seconds) is not int or not 3600 <= dispute_window_seconds <= 90 * 24 * 3600:
            raise Denied("invalid dispute window")
        beneficiaries = tuple(sorted({_nonempty(v, "beneficiary") for v in allowed_beneficiaries}))
        categories = tuple(sorted({_nonempty(v, "category", 64) for v in allowed_categories}))
        if not beneficiaries and not categories:
            raise Denied("at least one beneficiary or category restriction is required")
        mandate_id = "mnd_" + uuid.uuid4().hex[:20]
        mandate = {
            "mandate_id": mandate_id,
            "human_id": human_id,
            "agent_id": agent_id,
            "purpose": purpose,
            "currency": currency,
            "per_payment_limit": per_payment_limit,
            "total_limit": total_limit,
            "spent": 0,
            "reserved": 0,
            "valid_from": now,
            "valid_until": valid_until,
            "allowed_beneficiaries": beneficiaries,
            "allowed_categories": categories,
            "policy_version": policy_version,
            "dispute_window_seconds": dispute_window_seconds,
            "active": True,
            "epoch": 1,
            "fence": 1,
        }
        mandate["mandate_digest"] = canonical_digest(mandate)
        self.mandates[mandate_id] = mandate
        self._event("MANDATE_CREATED", {"mandate_id": mandate_id, "digest": mandate["mandate_digest"]})
        return dict(mandate)

    def _validate_request(self, mandate: dict[str, Any], request: dict[str, Any]) -> None:
        if set(request) != self.REQUIRED_REQUEST_FIELDS:
            raise Denied("exact payment request schema required")
        for field in self.REQUIRED_REQUEST_FIELDS - {"amount"}:
            _nonempty(request[field], field, 512 if field == "purpose" else 256)
        _bounded_amount(request["amount"])
        now = self._now()
        if not mandate["active"]:
            raise Denied("mandate revoked")
        if not mandate["valid_from"] <= now < mandate["valid_until"]:
            raise Denied("mandate expired or not yet valid")
        if request["agent_id"] != mandate["agent_id"]:
            raise Denied("agent identity outside mandate")
        if request["currency"].upper() != mandate["currency"]:
            raise Denied("currency outside mandate")
        if request["purpose"] != mandate["purpose"]:
            raise Denied("purpose differs from human-authorised intent")
        if request["amount"] > mandate["per_payment_limit"]:
            raise Denied("per-payment limit exceeded")
        if mandate["spent"] + mandate["reserved"] + request["amount"] > mandate["total_limit"]:
            raise Denied("total mandate limit exceeded")
        if mandate["allowed_beneficiaries"] and request["beneficiary"] not in mandate["allowed_beneficiaries"]:
            raise Denied("beneficiary outside mandate")
        if mandate["allowed_categories"] and request["merchant_category"] not in mandate["allowed_categories"]:
            raise Denied("merchant category outside mandate")

    def authorize(self, mandate_id: str, request: dict[str, Any], operation_id: str, fence: int) -> dict[str, Any]:
        mandate = self.mandates.get(mandate_id)
        if not mandate:
            raise Denied("unknown mandate")
        _nonempty(operation_id, "operation_id")
        request_digest = canonical_digest(request)
        old = self.operations.get(operation_id)
        if old:
            if old["mandate_id"] != mandate_id or old["request_digest"] != request_digest:
                raise Denied("operation id reused for a different payment")
            return dict(old)
        if type(fence) is not int or fence != mandate["fence"]:
            raise Denied("stale authority fence")
        self._validate_request(mandate, request)
        if any(x["mandate_id"] == mandate_id and x["request_digest"] == request_digest for x in self.operations.values()):
            raise Denied("same payment request already authorised")
        mandate["reserved"] += request["amount"]
        receipt = Receipt(
            receipt_id="rcp_" + uuid.uuid4().hex[:20],
            mandate_id=mandate_id,
            request_digest=request_digest,
            operation_id=operation_id,
            decision="ALLOW",
            reason_codes=("MANDATE_ACTIVE", "IDENTITY_BOUND", "INTENT_BOUND", "LIMITS_AVAILABLE"),
            amount=request["amount"],
            currency=mandate["currency"],
            beneficiary=request["beneficiary"],
            merchant_category=request["merchant_category"],
            status="UNKNOWN",
            policy_version=mandate["policy_version"],
            mandate_epoch=mandate["epoch"],
            created_at=self._now(),
        )
        record = asdict(receipt)
        record["reason_codes"] = list(record["reason_codes"])
        self.operations[operation_id] = record
        self._event("PAYMENT_AUTHORISED", {"operation_id": operation_id, "receipt_id": receipt.receipt_id,
                                           "request_digest": request_digest})
        return dict(record)

    def reconcile(self, operation_id: str, status: str, provider_reference: str, finality_basis: str) -> dict[str, Any]:
        record = self.operations.get(operation_id)
        if not record:
            raise Denied("unknown operation")
        if status not in {"CONFIRMED", "FAILED", "REVERSED"}:
            raise Denied("unsupported terminal status")
        _nonempty(provider_reference, "provider_reference")
        _nonempty(finality_basis, "finality_basis")
        if record["status"] != "UNKNOWN":
            if (record["status"], record["provider_reference"], record["finality_basis"]) != (
                status, provider_reference, finality_basis
            ):
                raise Denied("conflicting terminal observation")
            return dict(record)
        mandate = self.mandates[record["mandate_id"]]
        mandate["reserved"] -= record["amount"]
        if status == "CONFIRMED":
            mandate["spent"] += record["amount"]
        record.update(status=status, provider_reference=provider_reference, finality_basis=finality_basis)
        self._event("PAYMENT_RECONCILED", {"operation_id": operation_id, "status": status,
                                           "provider_reference": provider_reference})
        return dict(record)

    def revoke(self, mandate_id: str, human_id: str) -> dict[str, Any]:
        mandate = self.mandates.get(mandate_id)
        if not mandate:
            raise Denied("unknown mandate")
        if mandate["human_id"] != human_id:
            raise Denied("only the mandate issuer can revoke")
        mandate["active"] = False
        mandate["epoch"] += 1
        mandate["fence"] += 1
        self._event("MANDATE_REVOKED", {"mandate_id": mandate_id, "epoch": mandate["epoch"]})
        return dict(mandate)

    def open_dispute(self, operation_id: str, opened_by: str, reason: str) -> dict[str, Any]:
        record = self.operations.get(operation_id)
        if not record:
            raise Denied("unknown operation")
        _nonempty(opened_by, "opened_by")
        _nonempty(reason, "reason", 512)
        if record["status"] == "UNKNOWN":
            raise Denied("cannot dispute an unresolved provider outcome")
        mandate = self.mandates[record["mandate_id"]]
        if self._now() > record["created_at"] + mandate["dispute_window_seconds"]:
            raise Denied("dispute window elapsed")
        if record["dispute_status"] != "NONE":
            raise Denied("dispute already opened")
        record["dispute_status"] = "OPEN"
        record["dispute_reason"] = reason
        record["dispute_opened_by"] = opened_by
        self._event("DISPUTE_OPENED", {"operation_id": operation_id, "opened_by": opened_by,
                                       "reason_digest": canonical_digest(reason)})
        return dict(record)

    def verify_audit_chain(self) -> bool:
        previous = "GENESIS"
        for sequence, event in enumerate(self.events, 1):
            if event["sequence"] != sequence or event["previous"] != previous:
                return False
            if hashlib.sha256((previous + event["body"]).encode()).hexdigest() != event["hash"]:
                return False
            previous = event["hash"]
        return True

    def export_evidence(self, operation_id: str) -> dict[str, Any]:
        record = self.operations.get(operation_id)
        if not record:
            raise Denied("unknown operation")
        mandate = self.mandates[record["mandate_id"]]
        return {
            "schema": "agent-mandate-evidence/0.1",
            "mandate": {k: mandate[k] for k in (
                "mandate_id", "human_id", "agent_id", "purpose", "currency",
                "per_payment_limit", "total_limit", "valid_from", "valid_until",
                "allowed_beneficiaries", "allowed_categories", "policy_version",
                "epoch", "active", "mandate_digest"
            )},
            "receipt": dict(record),
            "audit_head": self.events[-1]["hash"] if self.events else None,
            "audit_chain_valid": self.verify_audit_chain(),
            "limitations": [
                "Reference evaluator only; no funds or credentials are held.",
                "Human and agent identifiers are declared, not independently attested.",
                "Provider outcome and finality basis must be supplied by a trusted adapter.",
                "A valid local chain does not prove that all external events were captured.",
            ],
        }

