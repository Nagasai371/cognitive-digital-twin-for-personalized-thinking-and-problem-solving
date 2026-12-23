#!/usr/bin/env python3
"""Smoke test the new short hints + progressive disclosure."""
import json
import urllib.request

BASE = "http://localhost:8000/api"

def post(path, body, token):
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())

def get(path, token):
    req = urllib.request.Request(
        f"{BASE}{path}",
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())

# Register fresh user
import secrets
uname = f"hint_test_{secrets.token_hex(3)}"
res = post("/auth/register", {
    "username": uname,
    "email": f"{uname}@example.com",
    "password": "password123",
}, "")
token = res["access_token"]
print(f"User: {uname}")

# Start a session for Two Sum
sess = post("/workspace/sessions", {"problem_id": 1}, token)
sid = sess["id"]
print(f"Session: {sid}")

# Push some signals to simulate "stuck" state (multiple runs with errors)
post(f"/workspace/sessions/{sid}/signals", {
    "window_s": 10.0,
    "run_count": 4,
    "identical_run_streak": 4,
    "error_count": 3,
    "unique_error_messages": 1,
    "session_active_s": 60.0,
    "last_run_passed": False,
}, token)

print("\n=== Level 1 hint (should be ONE short sentence) ===")
inv1 = post(f"/workspace/sessions/{sid}/hint", {}, token)
print(f"Strategy: {inv1['strategy']}")
print(f"Reason: {inv1['reason'][:100]}")
print(f"Content ({len(inv1['content'])} chars):")
print(f"  \"{inv1['content']}\"")

print("\n=== Level 2 hint (Tell me more — should be 2-3 sentences) ===")
inv2 = post(f"/workspace/sessions/{sid}/hint/more", {"level": 2, "micro_state": "stuck"}, token)
print(f"Content ({len(inv2['content'])} chars):")
print(f"  \"{inv2['content']}\"")

print("\n=== Level 3 hint (Show me the pattern — code snippet) ===")
inv3 = post(f"/workspace/sessions/{sid}/hint/more", {"level": 3, "micro_state": "stuck"}, token)
print(f"Content ({len(inv3['content'])} chars):")
print(f"  \"{inv3['content']}\"")
