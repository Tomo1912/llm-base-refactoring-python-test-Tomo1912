"""Unified error taxonomy for Chirp API.

Each error class maps to a specific gRPC status code. Service-layer code raises
these instead of bare `Exception`, and the gRPC interceptor
(see middleware/interceptor.py) translates them into proper gRPC errors with
structured logging and trace IDs.

Error hierarchy:
    ChirpError (base)
    ├── NotFoundError          → NOT_FOUND
    ├── AlreadyExistsError     → ALREADY_EXISTS
    ├── InvalidArgumentError   → INVALID_ARGUMENT
    ├── PermissionDeniedError  → PERMISSION_DENIED
    ├── UnauthenticatedError   → UNAUTHENTICATED
    └── InternalError          → INTERNAL
"""

import grpc


class ChirpError(Exception):
    """Base error for all Chirp API domain errors."""

    grpc_code: grpc.StatusCode = grpc.StatusCode.INTERNAL

    def __init__(self, message: str = "Internal error"):
        super().__init__(message)


class NotFoundError(ChirpError):
    """Resource was not found."""

    grpc_code = grpc.StatusCode.NOT_FOUND

    def __init__(self, resource: str = "Resource", identifier: str = ""):
        msg = f"{resource} not found" if not identifier else f"{resource} '{identifier}' not found"
        super().__init__(msg)


class AlreadyExistsError(ChirpError):
    """Resource already exists (duplicate)."""

    grpc_code = grpc.StatusCode.ALREADY_EXISTS

    def __init__(self, message: str = "Resource already exists"):
        super().__init__(message)


class InvalidArgumentError(ChirpError):
    """Client provided an invalid argument."""

    grpc_code = grpc.StatusCode.INVALID_ARGUMENT

    def __init__(self, message: str = "Invalid argument"):
        super().__init__(message)


class PermissionDeniedError(ChirpError):
    """Caller lacks permission for the operation."""

    grpc_code = grpc.StatusCode.PERMISSION_DENIED

    def __init__(self, message: str = "Permission denied"):
        super().__init__(message)


class UnauthenticatedError(ChirpError):
    """Caller is not authenticated."""

    grpc_code = grpc.StatusCode.UNAUTHENTICATED

    def __init__(self, message: str = "Not authenticated"):
        super().__init__(message)


class InternalError(ChirpError):
    """Unexpected internal error."""

    grpc_code = grpc.StatusCode.INTERNAL

    def __init__(self, message: str = "Internal server error"):
        super().__init__(message)
