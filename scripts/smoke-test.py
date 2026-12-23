#!/usr/bin/env python3
"""End-to-end smoke test: proves the full cognitive twin pipeline works.

Works on Windows, macOS, and Linux. Run after starting the backend:
    python scripts/smoke-test.py
"""
import json
import time
import urllib.request

BASE = "http://localhost:8000/api"

def post(path, body, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        f"{BASE}{path}", data=json.dumps(body).encode(),
        headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())

def get(path, token=None):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{BASE}{path}", headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())

print("STEP 1: Register a fresh user")
import secrets
uname = f"smoke_{secrets.token_hex(3)}"
res = post("/auth/register", {
    "username": uname,
    "email": f"{uname}@example.com",
    "password": "password123",
})
token = res["access_token"]
print(f"  -> user: {uname}, token: {token[:20]}...")

print("\nSTEP 2: List problems")
probs = get("/problems", token)
print(f"  -> {len(probs)} problems available, first: {probs[0]['title']}")

print("\nSTEP 3: Start a session for 'Two Sum'")
sess = post("/workspace/sessions", {"problem_id": 1}, token)
sid = sess["id"]
print(f"  -> session_id={sid}, status={sess['status']}")

print("\nSTEP 4: Observe (fresh - should NOT be stuck)")
obs = get(f"/workspace/sessions/{sid}/observe", token)
print(f"  -> is_stuck={obs['observation']['is_stuck']}, signal={obs['observation']['signal']}")
print(f"  -> current_state={obs['current_state']}")
print(f"  -> learning_style={obs['learning_style']['name']} ({obs['learning_style']['label']})")

print("\nSTEP 5: Push some CODE_RUN events with a BROKEN solution")
broken_code = "def solution(nums, target):\n    return [0, 0]"
res = post(f"/workspace/sessions/{sid}/run-code", {"code": broken_code}, token)
print(f"  -> all_passed={res['all_passed']}")

print("\nSTEP 6: Push the SAME broken code 3 more times (simulate stuck loop)")
for i in range(3):
    post(f"/workspace/sessions/{sid}/run-code", {"code": broken_code}, token)
    time.sleep(0.3)
print("  -> 4 total runs of the same broken code")

print("\nSTEP 7: Observe again (should detect stuck)")
obs = get(f"/workspace/sessions/{sid}/observe", token)
print(f"  -> is_stuck={obs['observation']['is_stuck']}, signal={obs['observation']['signal']}")
print(f"  -> reason: {obs['observation']['reason']}")
if obs['intervention']:
    inv = obs['intervention']
    print(f"\n*** SILENT INTERVENTION AUTO-CREATED ***")
    print(f"  -> id={inv['id']}, strategy={inv['strategy']}, confidence={inv['confidence']}")
    print(f"  -> reason: {inv['reason']}")
    print(f"  -> content: {inv['content']}")
else:
    print("  -> NO INTERVENTION (this is bad)")

print("\nSTEP 8: Check cognitive profile")
prof = get("/cognitive/profile", token)
print(f"  -> planning={prof['planning_score']}, debugging={prof['debugging_score']}")
print(f"  -> hint_dependency={prof['hint_dependency']}, persistence={prof['persistence_score']}")

print("\n=== Smoke test complete ===")
