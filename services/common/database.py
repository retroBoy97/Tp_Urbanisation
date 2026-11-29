"""Shared database access for the services that own tables (Order, Stock, Shipment)."""
import os

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from psycopg import OperationalError
from psycopg.rows import namedtuple_row
from psycopg_pool import ConnectionPool, PoolTimeout


def create_pool(app: FastAPI) -> ConnectionPool:
    """Open the connection pool of a service and handle database outages.

    Each connection is checked before use, so connections broken by a database restart are
    replaced automatically and the service recovers without being restarted. While the
    database is unreachable, requests fail after 5 seconds with 503 BASE_INDISPONIBLE.

    Args:
        app (FastAPI): the service's app, which receives the database error handler

    Returns:
        ConnectionPool: the pool to use with `with pool.connection() as conn:`
    """
    pool = ConnectionPool(
        os.environ["DATABASE_URL"],
        kwargs={"row_factory": namedtuple_row},
        check=ConnectionPool.check_connection,
        timeout=5,
    )

    @app.exception_handler(OperationalError)
    @app.exception_handler(PoolTimeout)
    async def database_unavailable(_, e: Exception):
        """Convert a database outage into the common error format.

        Args:
            e (Exception): the connection error raised by psycopg

        Returns:
            JSONResponse: 503 BASE_INDISPONIBLE
        """
        return JSONResponse(status_code=503, content={"erreur": "BASE_INDISPONIBLE",
                                                      "message": "Base de données indisponible, réessayer plus tard"})

    return pool
