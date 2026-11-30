"""Regression checks for the accounting file exchange and durable event delivery."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from finance_adapter import app, exchange, publish_events
from legacy_accounting import database, validate_invoice


class FinanceAdapterTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {
            "FINANCE_DB": str(Path(directory) / "finance.sqlite3"),
            "FINANCE_EVENT_URL": "",
            "FINANCE_ORDER_URL": "http://orders",
        }))
        self.client = self.enterContext(TestClient(app))
        self.order = {"commandeId": "CMD-24", "montant": 215.30}
        self.payment = {
            **self.order,
            "factureId": "FAC-1",
            "referencePaiement": "VIR-24",
        }

    def test_retried_invoice_and_payment_across_processes(self):
        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(lambda _: self.client.post("/factures", json=self.order), range(3)))
        self.assertEqual([result.status_code for result in results], [201, 201, 201])
        self.assertEqual({result.json()["factureId"] for result in results}, {"FAC-1"})

        self.assertEqual(self.client.post("/paiements", json={**self.payment, "factureId": "FAC-99"}).status_code, 404)
        for invalid in ({"commandeId": "CMD-25"}, {"montant": 215.31}):
            self.assertEqual(self.client.post("/paiements", json={**self.payment, **invalid}).status_code, 422)
        for _ in range(2):
            self.assertEqual(self.client.post("/paiements", json=self.payment).status_code, 201)
        self.assertEqual(self.client.post("/paiements", json={**self.payment, "referencePaiement": "other"}).status_code, 422)
        self.assertEqual(exchange("pending"), [])

        with database() as db:
            validate_invoice(db, "FAC-1")
            validate_invoice(db, "FAC-1")
        self.assertEqual([event["message"]["messageName"] for event in exchange("pending")],
                         ["FactureValidee", "PaiementEnregistre"])

    def test_rejected_event_retries_before_payment_is_sent(self):
        self.client.post("/factures", json=self.order).raise_for_status()
        with database() as db:
            validate_invoice(db, "FAC-1")
        self.client.post("/paiements", json=self.payment).raise_for_status()
        posted = []
        status = "LIVREE"

        def target(request):
            if request.method == "GET":
                return httpx.Response(200, json={"statut": status})
            name = json.loads(request.content)["messageName"]
            posted.append(name)
            return httpx.Response(400 if name == "FactureValidee" else 204)

        for expected in (["FactureValidee"], ["FactureValidee", "PaiementEnregistre"]):
            posted.clear()
            with patch("finance_adapter.httpx.Client", return_value=httpx.Client(transport=httpx.MockTransport(target))):
                publish_events("http://relay/engine-rest/message")
            self.assertEqual(posted, expected)
            status = "FACTUREE"
        self.assertEqual(exchange("pending"), [])
