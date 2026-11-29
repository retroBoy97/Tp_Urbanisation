"""Shared FastAPI setup: common error format and health check."""
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from common.models import Erreur


class ApiError(Exception):
    """
    A business error (unknown order, invalid transition, ...).
    Raised anywhere in a service, it is returned to the caller in the common error format.
    """
    def __init__(self, status: int, erreur: str, message: str):
        """Create a business error.

        Args:
            status (int): HTTP status code (404, 409, 422, 502)
            erreur (str): error code from the contract, e.g. "INTROUVABLE"
            message (str): human-readable explanation
        """
        self.status, self.erreur, self.message = status, erreur, message


def create_app(name: str) -> FastAPI:
    """Build a FastAPI app with the common error format and a /health endpoint.

    Args:
        name (str): service name, shown in Swagger and the OpenAPI file

    Returns:
        FastAPI: the app, ready to receive the service's endpoints
    """
    app = FastAPI(title=name, version="1.0.0", responses={422: {"model": Erreur}})

    @app.exception_handler(ApiError)
    async def api_error(_, e: ApiError):
        """Convert an ApiError into the common error format.

        Args:
            e (ApiError): the raised business error

        Returns:
            JSONResponse: {"erreur": ..., "message": ...} with the error's HTTP status
        """
        return JSONResponse(status_code=e.status, content={"erreur": e.erreur, "message": e.message})

    @app.exception_handler(RequestValidationError)
    async def invalid_data(_, e: RequestValidationError):
        """Convert a request validation failure into the common error format.

        Args:
            e (RequestValidationError): FastAPI's validation error

        Returns:
            JSONResponse: 422 DONNEES_INVALIDES naming the faulty field
        """
        err = e.errors()[0]
        field = ".".join(str(x) for x in err["loc"][1:])
        return JSONResponse(status_code=422, content={"erreur": "DONNEES_INVALIDES", "message": f"{field} : {err['msg'].removeprefix('Value error, ')}"})

    @app.get("/health", operation_id="health")
    def health():
        """Check that the service is running.

        Returns:
            dict: {"status": "ok"}
        """
        return {"status": "ok"}

    return app
