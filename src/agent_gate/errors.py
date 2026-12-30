class GateError(Exception):
    """Base class for domain errors (mapped to HTTP codes by the API)."""


class ValidationError(GateError):
    pass


class NotFoundError(GateError):
    pass


class ConflictError(GateError):
    pass
