"""Translate InvoiceService and PaymentService requests into legacy accounting file exchanges."""

import asyncio
import json
import logging
import os
import subprocess
import sys
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from common.models import DemandeFacture, DemandePaiement, FactureGeneree, PaiementEnregistre
from common.service import ApiError, create_app, error_doc

ACCOUNTING = Path(__file__).with_name("legacy_accounting.py")
LOG = logging.getLogger("uvicorn.error")
ACCOUNTING_UNAVAILABLE = error_doc("ADAPTATEUR_INDISPONIBLE", "Application comptable indisponible")


def exchange(operation, data=None):
    with TemporaryDirectory() as directory:
        file = Path(directory) / "finance.json"
        file.write_text(json.dumps({"operation": operation, "data": data}), encoding="utf-8")
        try:
            subprocess.run([sys.executable, str(ACCOUNTING), "exchange", str(file)],
                           check=True, timeout=4, stdout=subprocess.DEVNULL)
            response = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            raise ApiError(502, "ADAPTATEUR_INDISPONIBLE", "Application comptable indisponible") from error
        if "error" in response:
            raise ApiError(*response["error"])
        return response["result"]


def already_applied(client, order_url, message):
    """A delivery may have succeeded just before the adapter lost the response."""
    if not order_url:
        return False
    response = client.get(f"{order_url}/commandes/{message['businessKey']}")
    if not response.is_success:
        return False
    status = response.json().get("statut")
    return status == "PAYEE" or (status == "FACTUREE" and message["messageName"] == "FactureValidee")


def publish_events(url):
    blocked_orders = set()
    order_url = os.environ.get("FINANCE_ORDER_URL")
    with httpx.Client(timeout=3) as client:
        for event in exchange("pending"):
            message = event["message"]
            order_id = message["businessKey"]
            if order_id in blocked_orders:
                continue
            try:
                response = client.post(url, json=message)
                delivered = response.is_success or (
                    response.status_code == 400 and already_applied(client, order_url, message)
                )
            except (httpx.HTTPError, ValueError):
                delivered = False
            if delivered:
                exchange("sent", event["id"])
            else:
                blocked_orders.add(order_id)
                LOG.debug("Finance event %s still pending", event["id"])


async def relay(url):
    while True:
        try:
            await asyncio.to_thread(publish_events, url)
        except ApiError:
            LOG.warning("Finance outbox unavailable; retrying")
        await asyncio.sleep(2)


@asynccontextmanager
async def lifespan(_app):
    await asyncio.to_thread(exchange, "pending")
    url = os.environ.get("FINANCE_EVENT_URL")
    task = asyncio.create_task(relay(url)) if url else None
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = create_app("Finance adapter", lifespan=lifespan)


@app.post("/factures", status_code=201, operation_id="generateInvoice",
          responses={502: ACCOUNTING_UNAVAILABLE})
def create_invoice(demande: DemandeFacture) -> FactureGeneree:
    """Create an invoice, or return the existing one if this order was already invoiced."""
    return FactureGeneree.model_validate(exchange("invoice", demande.model_dump()))


@app.post("/paiements", status_code=201, operation_id="recordPayment",
          responses={404: error_doc("INTROUVABLE", "Facture FAC-99 inconnue"),
                     502: ACCOUNTING_UNAVAILABLE})
def save_payment(demande: DemandePaiement) -> PaiementEnregistre:
    """Save a payment if it fully settles a known invoice."""
    return PaiementEnregistre.model_validate(exchange("payment", demande.model_dump()))
