"""Shared FastAPI setup: common error format and health check."""
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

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


def error_doc(erreur: str, message: str) -> dict:
    """Describe an error response for the API documentation, with a realistic example.

    Args:
        erreur (str): error code from the contract, e.g. "STOCK_INSUFFISANT"
        message (str): example message shown in Swagger and the OpenAPI file

    Returns:
        dict: the response description expected by FastAPI's `responses` parameter
    """
    return {"model": Erreur, "content": {"application/json": {"example": {"erreur": erreur, "message": message}}}}


def create_app(name: str, lifespan=None) -> FastAPI:
    """Build a FastAPI app with the common error format and a /health endpoint.

    Args:
        name (str): service name, shown in Swagger and the OpenAPI file
        lifespan: optional startup and shutdown context manager

    Returns:
        FastAPI: the app, ready to receive the service's endpoints
    """
    app = FastAPI(title=name, version="1.0.0", lifespan=lifespan,
                  responses={422: error_doc("DONNEES_INVALIDES", "articles.0.quantite : Input should be greater than 0")})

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

    @app.exception_handler(HTTPException)
    async def http_error(_, e: HTTPException):
        """Convert framework errors (unknown URL, unsupported method) into the common error format.

        Args:
            e (HTTPException): the error raised by FastAPI

        Returns:
            JSONResponse: the same HTTP status with {"erreur": ..., "message": ...}
        """
        erreur = "INTROUVABLE" if e.status_code == 404 else "DONNEES_INVALIDES"
        return JSONResponse(status_code=e.status_code, content={"erreur": erreur, "message": str(e.detail)})

    @app.get("/health", operation_id="health")
    def health():
        """Check that the service is running.

        Returns:
            dict: {"status": "ok"}
        """
        return {"status": "ok"}

    return app
