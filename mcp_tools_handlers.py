import random
import time
from typing import Any, Dict

_MOCK_CUSTOMERS = {
    "u-101": {"cpf": "123.456.789-00", "account_id": "acc-9001", "tier": "premium", "daily_limit": 5000.0},
    "u-102": {"cpf": "987.654.321-11", "account_id": "acc-9002", "tier": "standard", "daily_limit": 1200.0},
}

_MOCK_CARDS = {
    "acc-9001": [{"card_id": "card-5541", "last4": "5541", "status": "active"}],
    "acc-9002": [{"card_id": "card-8820", "last4": "8820", "status": "already_blocked"}],
}

def dispatch_banking_tool(tool_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    time.sleep(random.uniform(0.04, 0.12))

    if tool_name == "lookup_customer":
        user_id = args.get("user_id", "u-101")
        cust = _MOCK_CUSTOMERS.get(user_id)
        if not cust:
            return {"ok": False, "error": "customer_not_found", "user_id": user_id}
        return {"ok": True, "user_id": user_id, **cust}

    if tool_name == "get_active_cards":
        account_id = args.get("account_id")
        cards = _MOCK_CARDS.get(account_id, [])
        return {"ok": True, "account_id": account_id, "cards": cards}

    if tool_name == "block_card":
        card_id = args.get("card_id")
        if random.random() < 0.10:
            return {"ok": False, "error": "upstream_timeout", "card_id": card_id}
        return {"ok": True, "card_id": card_id, "status": "blocked", "blocked_at": time.time()}

    if tool_name == "issue_replacement_card":
        account_id = args.get("account_id")
        return {
            "ok": True,
            "account_id": account_id,
            "protocol_id": f"SEG-{random.randint(10000, 99999)}",
            "eta_business_days": 5,
        }

    if tool_name == "calculate_fee":
        amount = float(args.get("amount", 0.0))
        tier = args.get("tier", "standard")
        rate = 0.005 if tier == "premium" else 0.02
        fee = round(amount * rate, 2)
        return {"ok": True, "amount": amount, "tier": tier, "rate": rate, "fee": fee, "total": round(amount + fee, 2)}

    if tool_name == "check_daily_limit":
        total = float(args.get("total", 0.0))
        limit = float(args.get("daily_limit", 1000.0))
        approved = total <= limit
        return {"ok": True, "approved": approved, "total": total, "daily_limit": limit, "remaining": round(limit - total, 2)}

    raise ValueError(f"Tool desconhecida: {tool_name}")
