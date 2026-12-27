"""Sign-in. CPU-heavy on purpose of security: a slow password hash is what protects a stolen password table.

600,000 rounds of PBKDF2-HMAC-SHA256 is OWASP's recommendation:
https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
"""
import hashlib
import hmac

from fastapi import FastAPI, HTTPException

app = FastAPI(title="accounts")
ROUNDS = 600_000


def slow_hash(password):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), b"demo-salt", ROUNDS)


STORED = slow_hash("demo-password")  # every demo shopper has the same made-up password


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/accounts/login")
def login(shopper: str = "guest", password: str = "demo-password"):
    if not hmac.compare_digest(slow_hash(password), STORED):
        raise HTTPException(401, "wrong password")
    return {"shopper": shopper}
