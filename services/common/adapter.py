"""Client for the Finance adapter, shared by InvoiceService and PaymentService."""
import os

import httpx
from pydantic import BaseModel

from common.service import ApiError

ADAPTER_URL = os.environ.get("FINANCE_ADAPTER_URL", "http://localhost:8090")


def call_adapter(path: str, payload: BaseModel, response_model: type[BaseModel]) -> BaseModel:
    """Send a request to the Finance adapter and return its answer.

    Args:
        path (str): adapter endpoint, e.g. "/factures"
        payload (BaseModel): the message to send
        response_model (type[BaseModel]): the expected answer, e.g. FactureGeneree

    Returns:
        BaseModel: the adapter's answer, validated against response_model

    Raises:
        ApiError: the adapter's own error (404, 422) when it refuses the request
        ApiError: 502 ADAPTATEUR_INDISPONIBLE if the adapter is unreachable or fails
    """
    try:
        r = httpx.post(ADAPTER_URL + path, json=payload.model_dump(mode="json"), timeout=5)
    except httpx.HTTPError as e:
        raise ApiError(502, "ADAPTATEUR_INDISPONIBLE", f"Adaptateur Finance injoignable : {e}")
    if 400 <= r.status_code < 500:
        body = r.json()
        raise ApiError(r.status_code, body.get("erreur", "DONNEES_INVALIDES"), body.get("message", r.text))
    if r.status_code >= 500:
        raise ApiError(502, "ADAPTATEUR_INDISPONIBLE", f"Adaptateur Finance en erreur ({r.status_code})")
    return response_model.model_validate(r.json())
