# Chirp Security Audit — Issue 1: Credential Storage & Trust Establishment

## Vulnerability 1: Weak Password Hashing (SHA-256 + Constant Salt)

### What
Passwords were hashed with `SHA-256(password + "salt")` — a single, constant
salt string shared across every user (`apps/api/chirp_api/services/utils.py`).

### How it could be exploited
1. **Rainbow tables / Pre-computation**: SHA-256 is designed for speed
   (~4 billion hashes/sec on a commodity GPU). An attacker who obtains the
   database can crack most passwords in minutes.
2. **Constant salt**: Because every user shares the same `"salt"` string, two
   users with the same password produce the same hash, making batch attacks
   trivial.
3. **Deterministic output**: `hash_password("x") == hash_password("x")` always,
   so leaked hashes can be compared across databases (credential stuffing).

### Severity
**Critical**. If the database is compromised, essentially all user passwords
are recoverable.

### Mitigation applied
- Replaced SHA-256 with **bcrypt** (cost factor 12), which is intentionally
  slow (~250 ms/hash) and generates a unique per-password salt automatically.
- Passwords longer than 72 bytes are pre-hashed with SHA-256→Base64 before
  bcrypt to avoid silent truncation (Dropbox/Django pattern).
- Legacy SHA-256 hashes are still accepted by `verify_password()` so seeded
  users can log in; on successful login the hash is transparently upgraded to
  bcrypt in `login_user()` ("rehash-on-login" migration).
- `needs_rehash()` detects legacy 64-char hex hashes and marks them for upgrade.
- All *new* registrations use bcrypt exclusively.

---

## Vulnerability 2: Broken Trust Between Client and API (Frontend Mints JWTs)

### What
Both `client-user` and `client-admin` had a copy of the API's `GRPC_JWT_SECRET`
and used `jsonwebtoken` to sign their own JWTs, including an arbitrary `role`
claim (`apps/client-user/src/lib/grpc.server.ts`,
`apps/client-admin/src/lib/grpc.server.ts`).

### How it could be exploited
1. **Privilege escalation**: Any code running on the Node SSR tier (including a
   supply-chain-compromised dependency) could mint a token with `role: "admin"`
   and call any admin endpoint. The API's `require_admin()` simply trusted the
   JWT claim without verifying against the database.
2. **Identity spoofing**: The frontend decides `userId` and `username` from the
   cookie, so a tampered cookie yields a valid token for any user.
3. **Secret exposure**: The signing secret was hardcoded in client source code,
   trivially extractable from a deployed bundle or CI logs.

### Severity
**Critical**. Any attacker who compromises the Node SSR layer (or who can read
the source code / environment) can impersonate any user *and* escalate to admin.

### Mitigation applied
1. **Clients no longer mint tokens.** The `jsonwebtoken` dependency has been
   removed from both `client-user` and `client-admin`. The API-issued session
   token (from `/auth/login`) is stored in an iron-encrypted, httpOnly cookie
   and forwarded verbatim on every gRPC call. The signing secret never leaves
   the API process.
2. **Role authority moved to the database.** `require_admin()` and
   `require_super_admin()` in `middleware/auth.py` now query `User.role` from
   the database on every call instead of trusting the JWT's `role` claim. A
   token carrying `role: "admin"` for a user whose DB role is `"user"` will be
   rejected.
3. **Session data updated.** Both `SessionData` (user) and `AdminSessionData`
   (admin) interfaces now include a `sessionToken` field; previous
   `createGrpcSessionToken()` / `createAdminGrpcSessionToken()` functions have
   been removed entirely.

---

## Test coverage

| Test file | What it proves |
|-----------|---------------|
| `tests/services/test_password_security.py` | Legacy SHA-256 determinism, bcrypt randomization, backwards-compatible verification, rehash-on-login migration |
| `tests/middleware/test_auth_middleware.py` | JWT role claim is ignored; DB role is authoritative; privilege escalation attempt is blocked |
