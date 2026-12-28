import json
import os
import secrets
import time
import requests

MCP_URL = os.getenv("MCP_URL", "http://localhost:8000/mcp")

def make_traceparent() -> tuple[str, str]:
    trace_id = secrets.token_hex(16)
    span_id = secrets.token_hex(8)
    return trace_id, f"00-{trace_id}-{span_id}-01"

def call_mcp(tool_name: str, arguments: dict, traceparent: str, rpc_id: int) -> dict:
    payload = {
        "jsonrpc": "2.0",
        "id": rpc_id,
        "method": "tools/call",
        "params": {"name": tool_name, "arguments": arguments},
    }
    resp = requests.post(
        MCP_URL,
        headers={"Content-Type": "application/json", "traceparent": traceparent},
        json=payload,
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data["result"]["content"][0]["text"]
    return json.loads(text)

def run_lost_card_agent(user_id: str) -> dict:
    trace_id, traceparent = make_traceparent()
    steps = []
    rpc_id = 1

    cust = call_mcp("lookup_customer", {"user_id": user_id}, traceparent, rpc_id); rpc_id += 1
    steps.append({"step": 1, "tool": "lookup_customer", "result": cust})
    if not cust.get("ok"):
        return {"trace_id": trace_id, "status": "aborted", "reason": "customer_not_found", "steps": steps}

    cards_res = call_mcp("get_active_cards", {"account_id": cust["account_id"]}, traceparent, rpc_id); rpc_id += 1
    steps.append({"step": 2, "tool": "get_active_cards", "result": cards_res})
    cards = cards_res.get("cards", [])
    if not cards:
        return {"trace_id": trace_id, "status": "completed", "reason": "no_cards_found", "steps": steps}

    card = cards[0]

    if card["status"] == "active":
        block_res = call_mcp("block_card", {"card_id": card["card_id"]}, traceparent, rpc_id); rpc_id += 1
        steps.append({"step": 3, "tool": "block_card", "result": block_res})
        if not block_res.get("ok"):
            time.sleep(0.1)
            block_res = call_mcp("block_card", {"card_id": card["card_id"]}, traceparent, rpc_id); rpc_id += 1
            steps.append({"step": "3-retry", "tool": "block_card", "result": block_res})
    else:
        steps.append({"step": 3, "tool": "block_card", "skipped": True, "reason": "already_blocked"})

    rep_res = call_mcp("issue_replacement_card", {"account_id": cust["account_id"]}, traceparent, rpc_id)
    steps.append({"step": 4, "tool": "issue_replacement_card", "result": rep_res})

    return {"trace_id": trace_id, "status": "completed", "steps": steps}

if __name__ == "__main__":
    for uid in ("u-101", "u-102"):
        out = run_lost_card_agent(uid)
        print(json.dumps(out, ensure_ascii=False, indent=2))
