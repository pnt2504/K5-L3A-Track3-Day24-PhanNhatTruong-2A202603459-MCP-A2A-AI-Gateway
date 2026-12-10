from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .fallback import insufficient_evidence_output
from .resilience import ResilientGateway
from .trace import TraceWriter


def money(value: Any) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def solve_case(
    case: dict[str, Any], gateway: ResilientGateway, trace: TraceWriter
) -> dict[str, Any]:
    cid = case["case_id"]
    refs: list[str] = []

    async def ask(agent: str, tool: str, **args: str) -> dict[str, Any]:
        trace.emit(
            case_id=cid,
            event_type="task_assigned",
            actor="coordinator",
            target=agent,
            decision_code="CHECK_" + tool.upper(),
        )
        evidence = await gateway.call(tool, case_id=cid, **args)
        ref = evidence["evidence_ref"]
        refs.append(ref)
        trace.emit(
            case_id=cid,
            event_type="tool_result_consumed",
            actor=agent,
            tool_name=tool,
            evidence_refs=[ref],
        )
        trace.emit(
            case_id=cid,
            event_type="handoff",
            actor=agent,
            target="coordinator",
            decision_code="EVIDENCE_RETURNED",
            evidence_refs=[ref],
        )
        return evidence["data"]

    def unknown(reason: str) -> dict[str, Any]:
        result = insufficient_evidence_output(cid, reason=reason, evidence_refs=refs)
        trace.emit(
            case_id=cid,
            event_type="verification_completed",
            actor="verifier",
            decision_code="INSUFFICIENT_EVIDENCE",
            evidence_refs=refs,
        )
        return result

    ids = case.get("referenced_order_ids") or []
    if len(ids) != 1:
        return unknown("ORDER_SCOPE_UNCLEAR")
    oid = ids[0]
    order = await ask("order-agent", "get_order", order_id=oid)
    if order.get("found") is False:
        return unknown("ORDER_NOT_FOUND")

    items = (await ask("order-agent", "get_order_items", order_id=oid))["items"]
    payments = (await ask("payment-agent", "get_payments", order_id=oid))["payments"]
    refunds = (await ask("refund-agent", "get_refunds", order_id=oid))["refunds"]
    captured = [p for p in payments if p.get("status") == "captured"]
    total = sum((money(p.get("payment_value")) for p in captured), Decimal(0))
    expected = sum(
        (money(i.get("price")) + money(i.get("freight_value")) for i in items), Decimal(0)
    )
    msg = case.get("customer_message", "").lower()
    conflicts: list[dict[str, Any]] = []
    issue = ""
    party = "unknown"
    party_id = None
    amount = Decimal(0)
    entity = oid
    action = "ESCALATE_TO_MANUAL_REVIEW"

    if refunds:
        refund = refunds[-1]
        await ask("policy-agent", "get_policy", topic="refund_sla")
        if refund.get("status") == "failed":
            issue, party, amount = "refund_failed", "payment_provider", money(refund.get("amount"))
            entity, action = refund.get("refund_id"), "REISSUE_REFUND"
        elif (
            refund.get("status") == "pending"
            and refund.get("expected_by")
            and case.get("received_at", "")[:10] <= refund["expected_by"][:10]
        ):
            issue, party, action = "refund_pending", "platform", "INFORM_REFUND_STATUS"
        else:
            return unknown("REFUND_STATUS_UNCLEAR")
    elif order.get("order_status") in ("canceled", "unavailable") and total > 0:
        await ask("policy-agent", "get_policy", topic="refund")
        issue = order["order_status"] + "_order_paid"
        amount, party, action = total, "platform", "REFUND_CUSTOMER"
    elif any(
        word in msg
        for word in (
            "late",
            "delayed",
            "after the promised",
            "after the expected",
            "after the estimated",
            "delivery date",
            "shipping",
            "never received",
        )
    ):
        shipment = await ask("shipment-agent", "get_shipment", order_id=oid)
        await ask("policy-agent", "get_policy", topic="late_delivery")
        delivered, estimated = (
            shipment.get("delivered_at"),
            order.get("order_estimated_delivery_date"),
        )
        if shipment.get("found") is False or not delivered or not estimated:
            return unknown("DELIVERY_DATES_MISSING")
        if (
            order.get("order_delivered_customer_date")
            and order["order_delivered_customer_date"] != delivered
        ):
            await ask("policy-agent", "get_policy", topic="data_sources")
            conflicts.append(
                {
                    "field": "delivered_at",
                    "sources": ["order", "shipment"],
                    "selected_source": "shipment",
                    "resolution_code": "CARRIER_TRACKING_AUTHORITATIVE",
                }
            )
        if "never received" in msg or delivered[:10] <= estimated[:10]:
            issue, party, action = "unsupported_claim", "customer", "INFORM_CUSTOMER"
        else:
            limits = [i["shipping_limit_date"] for i in items if i.get("shipping_limit_date")]
            handed = shipment.get("handed_to_carrier_at")
            if not limits or not handed:
                return unknown("HANDOFF_TIME_MISSING")
            amount = sum((money(i.get("freight_value")) for i in items), Decimal(0))
            if handed > max(limits):
                issue, party = "late_delivery_seller", "seller"
                party_id = (
                    items[0].get("seller_id")
                    if len({i.get("seller_id") for i in items}) == 1
                    else None
                )
            else:
                issue, party, party_id = (
                    "late_delivery_logistics",
                    "logistics_provider",
                    shipment.get("carrier_id"),
                )
            action = "REFUND_SHIPPING"
    else:
        await ask("policy-agent", "get_policy", topic="payments")
        if not items or not captured:
            return unknown("PAYMENT_OR_ITEMS_MISSING")
        seen: set[tuple[Any, Decimal]] = set()
        duplicates = []
        for payment in captured:
            key = (payment.get("authorization_id"), money(payment.get("payment_value")))
            if key[0] and key in seen:
                duplicates.append(payment)
            seen.add(key)
        if duplicates:
            issue, party, action = "duplicate_charge", "payment_provider", "REFUND_DUPLICATE"
            amount = sum((money(p["payment_value"]) for p in duplicates), Decimal(0))
            entity = duplicates[0].get("payment_reference")
        elif total > expected:
            issue, party, action, amount = (
                "payment_mismatch",
                "platform",
                "REFUND_OVERCHARGE",
                total - expected,
            )
        elif len(captured) > 1 and total == expected:
            issue, party, action = "valid_split_payment", "customer", "EXPLAIN_SPLIT_PAYMENT"
        else:
            return unknown("PAYMENT_CLAIM_UNCLEAR")

    if (
        amount < 0
        or not refs
        or (
            issue
            in (
                "canceled_order_paid",
                "unavailable_order_paid",
                "duplicate_charge",
                "payment_mismatch",
                "refund_failed",
                "late_delivery_seller",
                "late_delivery_logistics",
            )
            and amount <= 0
        )
    ):
        return unknown("VERIFICATION_FAILED")
    status = "action_required" if amount > 0 else "no_action"
    result = {
        "schema_version": "day24-l3a-output-v2",
        "case_id": cid,
        "assessment": {"primary_issue": issue, "case_status": status, "confidence": 0.9},
        "affected_entities": {
            "order_ids": [oid],
            "item_ids": list(dict.fromkeys(i["item_id"] for i in items if i.get("item_id"))),
            "seller_ids": list(dict.fromkeys(i["seller_id"] for i in items if i.get("seller_id"))),
            "payment_references": list(
                dict.fromkeys(
                    p["payment_reference"] for p in captured if p.get("payment_reference")
                )
            ),
            "shipment_ids": [shipment["shipment_id"]]
            if "shipment" in locals() and shipment.get("shipment_id")
            else [],
        },
        "root_cause_analysis": {
            "ranked_causes": [{"cause_code": issue.upper(), "rank": 1}],
            "responsible_parties": [{"party_type": party, "party_id": party_id}],
        },
        "evidence_refs": refs,
        "data_conflicts": conflicts,
        "financial_resolution": {
            "currency": "BRL",
            "recommended_refund_brl": float(amount),
            "refund_lines": [
                {"reason_code": issue.upper(), "amount_brl": float(amount), "entity_id": entity}
            ]
            if amount
            else [],
        },
        "resolution_actions": [action],
    }
    trace.emit(
        case_id=cid,
        event_type="verification_completed",
        actor="verifier",
        decision_code="PASS",
        evidence_refs=refs,
    )
    return result
