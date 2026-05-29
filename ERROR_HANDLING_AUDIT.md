# Error Handling & Observability Audit

## Pre-existing Error Handling Strategies

Three inconsistent patterns were found across 11 gRPC handlers:

### Strategy 1: Return error field (auth, posts create/update/delete, admin)
```python
except Exception as error:
    return SomeResponse(success=False, error=str(error))
```
**Problem:** No gRPC status code is set. Client receives `OK` status with `success=False`.
Monitoring systems cannot distinguish failures from successes at the transport layer.

### Strategy 2: Swallow and return empty (posts get, bookmarks, follows, notifications, search, users)
```python
except Exception:
    return EmptyResponse()
```
**Problem:** Error is silently discarded. No logging, no trace, no client feedback.
A database outage looks identical to "no results found."

### Strategy 3: context.abort (only auth_handler.GetCurrentUser)
```python
except Exception as error:
    context.abort(grpc.StatusCode.UNAUTHENTICATED, str(error))
```
**Problem:** Only one handler uses proper gRPC error signaling. And it maps ALL errors
(including DB errors) to UNAUTHENTICATED, which is semantically wrong.

### Strategy 4: No error handling (feed_handler.GetHomeFeed)
```python
# No try/except — let errors propagate as gRPC exceptions
auth = validate_session_token(request.session_token)
```
**Problem:** Unhandled exceptions become gRPC UNKNOWN with raw Python tracebacks leaked to client.

## Other Issues
- **No request tracing**: No trace/correlation IDs. Impossible to correlate client-side errors with server-side logs.
- **No structured logging**: No JSON logs. `print()` statements only.
- **No timing**: No request duration metrics.

## Fix Implemented

### 1. Error Taxonomy (`chirp_api/errors.py`)
Typed exception hierarchy mapping to gRPC status codes:

| Exception | gRPC Status Code | When to use |
|-----------|------------------|-------------|
| `NotFoundError` | `NOT_FOUND` | Resource doesn't exist |
| `AlreadyExistsError` | `ALREADY_EXISTS` | Duplicate creation |
| `InvalidArgumentError` | `INVALID_ARGUMENT` | Bad input |
| `PermissionDeniedError` | `PERMISSION_DENIED` | Lacks authorization |
| `UnauthenticatedError` | `UNAUTHENTICATED` | Not logged in / bad token |
| `InternalError` | `INTERNAL` | Unexpected server error |

### 2. gRPC Interceptor (`chirp_api/middleware/interceptor.py`)
Registered as a server interceptor in `main.py`. For every RPC:
- Generates a unique **trace ID** (16-char hex UUID prefix)
- Stores it in a `ContextVar` accessible by service code
- Logs method, duration, and outcome as structured JSON
- Sends trace ID to client as `x-trace-id` trailing metadata
- Catches `ChirpError` → maps to correct gRPC status code
- Catches unknown exceptions → `INTERNAL` with safe message + trace ID

### 3. Structured Logging
JSON-formatted log output with fields: `ts`, `level`, `msg`, `trace_id`, `error`.
Configured once at startup via `configure_logging()`.

### Backwards Compatibility
The interceptor wraps handlers non-invasively. Existing handlers still work with their
current error patterns. As services are migrated to raise `ChirpError` subclasses instead
of bare `Exception`, the interceptor will automatically map them to proper gRPC codes.
No existing tests or response contracts are broken.

## Before/After Query Count Documentation (Issue 2)

| Operation | Before (queries) | After (queries) | Reduction |
|-----------|----------------:|----------------:|----------:|
| Home feed (10 posts) | 2 + 10×3 = 32 | 2 + 3 = 5 | 84% |
| User profile posts (10 posts) | 2 + 10×3 = 32 | 2 + 3 = 5 | 84% |
| Bookmarks page (10 posts) | 1 + 10×4 = 41 | 1 + 1 + 3 = 5 | 88% |
