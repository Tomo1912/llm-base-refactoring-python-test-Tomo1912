"""gRPC server interceptor for tracing, structured logging, and error mapping.

Every inbound RPC receives a unique trace ID that:
- Is set as trailing metadata (x-trace-id) so the client can log/display it
- Appears in all structured log output for the request
- Propagates via contextvars so service-layer code can access it

Unhandled exceptions are caught and mapped to gRPC status codes using the
ChirpError taxonomy (see errors.py). Unknown exceptions become INTERNAL.

NOTE: Uses grpc.aio.ServerInterceptor because main.py starts the server
with grpc.aio.server(). The handlers themselves are synchronous (run in a
ThreadPoolExecutor) but the interceptor interface must match the server type.
"""

import json
import logging
import time
import uuid
from contextvars import ContextVar

import grpc
from grpc import aio as grpc_aio

from chirp_api.errors import ChirpError

# Context variable holding the current request's trace ID.
# Service-layer code can read it via `trace_id_var.get("")`.
trace_id_var: ContextVar[str] = ContextVar("trace_id", default="")

logger = logging.getLogger("chirp_api")


class _StructuredFormatter(logging.Formatter):
    """Emit log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "msg": record.getMessage(),
            "trace_id": trace_id_var.get(""),
        }
        if record.exc_info and record.exc_info[1]:
            entry["error"] = str(record.exc_info[1])
        return json.dumps(entry, default=str)


def configure_logging() -> None:
    """Set up structured JSON logging for the API.

    Call once at startup (in main.py) before the server begins accepting RPCs.
    """
    handler = logging.StreamHandler()
    handler.setFormatter(_StructuredFormatter())

    root = logging.getLogger("chirp_api")
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


class TracingInterceptor(grpc_aio.ServerInterceptor):
    """Async-compatible server interceptor that adds tracing and error handling.

    For every RPC:
    1. Generates a UUID trace ID and stores it in a ContextVar.
    2. Logs the method name, duration, and outcome.
    3. Catches any `ChirpError` subclass and translates it to the
       corresponding gRPC status code with the error message.
    4. Catches unknown exceptions and returns INTERNAL with a safe message.
    5. Sends the trace ID back to the client as trailing metadata.
    """

    async def intercept_service(self, continuation, handler_call_details):
        """Wrap the RPC handler to add tracing and error handling."""

        next_handler = await continuation(handler_call_details)

        if next_handler is None:
            return None

        # We only wrap unary-unary for now (covers all current Chirp RPCs).
        if next_handler.unary_unary is None:
            return next_handler

        original_handler = next_handler.unary_unary

        async def traced_handler(request, context):
            # 1. Generate trace ID
            tid = uuid.uuid4().hex[:16]
            trace_id_var.set(tid)

            method = handler_call_details.method or "unknown"
            start = time.monotonic()

            # Set trailing metadata early so it's sent even on error
            await context.set_trailing_metadata([("x-trace-id", tid)])

            try:
                # Handlers are sync (run in thread pool), but grpc.aio wraps
                # them so they return coroutines; await handles both cases.
                response = original_handler(request, context)
                elapsed_ms = (time.monotonic() - start) * 1000
                logger.info("rpc_ok method=%s duration_ms=%.1f", method, elapsed_ms)
                return response

            except ChirpError as err:
                elapsed_ms = (time.monotonic() - start) * 1000
                logger.warning(
                    "rpc_error method=%s code=%s error=%s duration_ms=%.1f",
                    method, err.grpc_code.name, str(err), elapsed_ms,
                )
                await context.abort(err.grpc_code, str(err))

            except Exception:
                elapsed_ms = (time.monotonic() - start) * 1000
                logger.exception(
                    "rpc_internal_error method=%s duration_ms=%.1f",
                    method, elapsed_ms,
                )
                await context.abort(
                    grpc.StatusCode.INTERNAL, f"Internal error [trace={tid}]"
                )

        return grpc.unary_unary_rpc_method_handler(
            traced_handler,
            request_deserializer=next_handler.request_deserializer,
            response_serializer=next_handler.response_serializer,
        )
