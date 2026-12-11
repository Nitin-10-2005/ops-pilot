class DomainError(Exception):
    status_code: int


class NotFound(DomainError):
    status_code = 404


class Forbidden(DomainError):
    status_code = 403


class Conflict(DomainError):
    status_code = 409


class InvalidScenario(DomainError):
    status_code = 422
