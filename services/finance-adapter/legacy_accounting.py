"""Simulated legacy accounting application with a SQLite database and JSON file exchange."""

import argparse
import json
import math
import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from pydantic import ValidationError

from common.models import DemandeFacture, DemandePaiement, FactureGeneree, PaiementEnregistre
from common.service import ApiError


@contextmanager
def database():
    path = Path(os.environ.get("FINANCE_DB", "finance.sqlite3"))
    with closing(sqlite3.connect(path, timeout=3)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS invoices (
                id INTEGER PRIMARY KEY,
                order_id TEXT NOT NULL UNIQUE,
                amount TEXT NOT NULL,
                validated INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS payments (
                invoice_id INTEGER PRIMARY KEY REFERENCES invoices(id),
                reference TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY,
                invoice_id INTEGER NOT NULL REFERENCES invoices(id),
                message_name TEXT NOT NULL,
                sent INTEGER NOT NULL DEFAULT 0,
                UNIQUE (invoice_id, message_name)
            );
        """)
        db.execute("BEGIN IMMEDIATE")
        yield db


def find_invoice(db, facture_id):
    row = db.execute("SELECT * FROM invoices WHERE 'FAC-' || id = ?", (facture_id,)).fetchone()
    if row is None:
        raise ApiError(404, "INTROUVABLE", f"Facture {facture_id} inconnue")
    return row


def add_event(db, invoice_id, name):
    db.execute(
        "INSERT OR IGNORE INTO events (invoice_id, message_name) VALUES (?, ?)",
        (invoice_id, name),
    )


def create_invoice(db, data):
    request = DemandeFacture.model_validate(data)
    if not math.isfinite(request.montant):
        raise ApiError(422, "DONNEES_INVALIDES", "Montant de facture non fini")
    db.execute(
        "INSERT INTO invoices (order_id, amount) VALUES (?, ?) ON CONFLICT (order_id) DO NOTHING",
        (request.commandeId, str(request.montant)),
    )
    invoice = db.execute("SELECT * FROM invoices WHERE order_id = ?", (request.commandeId,)).fetchone()
    return FactureGeneree(
        factureId=f"FAC-{invoice['id']}", commandeId=invoice["order_id"], montant=invoice["amount"]
    ).model_dump()


def validate_invoice(db, facture_id):
    invoice = find_invoice(db, facture_id)
    invoice_id = invoice["id"]
    db.execute("UPDATE invoices SET validated = 1 WHERE id = ?", (invoice_id,))
    add_event(db, invoice_id, "FactureValidee")
    if db.execute("SELECT 1 FROM payments WHERE invoice_id = ?", (invoice_id,)).fetchone():
        add_event(db, invoice_id, "PaiementEnregistre")
    return {"factureId": facture_id, "commandeId": invoice["order_id"], "validee": True}


def save_payment(db, data):
    request = DemandePaiement.model_validate(data)
    invoice = find_invoice(db, request.factureId)
    if request.commandeId != invoice["order_id"]:
        raise ApiError(422, "DONNEES_INVALIDES", "La facture ne correspond pas à la commande")
    if request.montant != float(invoice["amount"]):
        raise ApiError(422, "DONNEES_INVALIDES", f"Montant différent de la facture ({invoice['amount']})")
    invoice_id = invoice["id"]
    previous = db.execute("SELECT reference FROM payments WHERE invoice_id = ?", (invoice_id,)).fetchone()
    if previous and previous["reference"] != request.referencePaiement:
        raise ApiError(422, "DONNEES_INVALIDES", "La facture a déjà été réglée avec une autre référence")
    db.execute(
        "INSERT OR IGNORE INTO payments (invoice_id, reference) VALUES (?, ?)",
        (invoice_id, request.referencePaiement),
    )
    if invoice["validated"]:
        add_event(db, invoice_id, "PaiementEnregistre")
    return PaiementEnregistre(**request.model_dump()).model_dump()


def pending_events(db):
    rows = db.execute("""
        SELECT e.id, e.message_name, i.id AS invoice_id, i.order_id, i.amount, p.reference
        FROM events e JOIN invoices i ON i.id = e.invoice_id
        LEFT JOIN payments p ON p.invoice_id = i.id
        WHERE e.sent = 0 ORDER BY e.id
    """)
    pending = []
    for row in rows:
        variables = {"factureId": {"value": f"FAC-{row['invoice_id']}", "type": "String"}}
        if row["message_name"] == "PaiementEnregistre":
            variables["referencePaiement"] = {"value": row["reference"], "type": "String"}
            variables["montant"] = {"value": float(row["amount"]), "type": "Double"}
        pending.append({
            "id": row["id"],
            "message": {
                "messageName": row["message_name"],
                "businessKey": row["order_id"],
                "processVariables": variables,
            },
        })
    return pending


def mark_sent(db, event_id):
    db.execute("UPDATE events SET sent = 1 WHERE id = ?", (event_id,))


def list_invoices(db):
    return [dict(row) for row in db.execute("""
        SELECT 'FAC-' || i.id AS factureId, i.order_id AS commandeId, i.amount AS montant,
               i.validated AS validee, p.reference AS referencePaiement
        FROM invoices i LEFT JOIN payments p ON p.invoice_id = i.id ORDER BY i.id
    """)]


def exchange(path):
    """Read one request file and replace it with the response after the transaction commits."""
    operations = {
        "invoice": create_invoice,
        "payment": save_payment,
        "pending": lambda db, _: pending_events(db),
        "sent": mark_sent,
    }
    request = json.loads(path.read_text(encoding="utf-8"))
    try:
        with database() as db:
            result = operations[request["operation"]](db, request["data"])
        response = {"result": result}
    except ApiError as error:
        response = {"error": [error.status, error.erreur, error.message]}
    path.write_text(json.dumps(response, ensure_ascii=False), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list invoices and payments")
    commands.add_parser("validate", help="validate a generated invoice").add_argument("facture_id")
    pay = commands.add_parser("pay", help="enter a payment for an invoice")
    pay.add_argument("facture_id")
    pay.add_argument("reference")
    pay.add_argument("amount", type=float)
    commands.add_parser("exchange", help="process a Finance adapter exchange file").add_argument("file", type=Path)
    args = parser.parse_args()
    if args.command == "exchange":
        exchange(args.file)
        return
    try:
        with database() as db:
            if args.command == "list":
                result = list_invoices(db)
            elif args.command == "validate":
                result = validate_invoice(db, args.facture_id)
            else:
                invoice = find_invoice(db, args.facture_id)
                result = save_payment(db, {
                    "commandeId": invoice["order_id"],
                    "factureId": args.facture_id,
                    "referencePaiement": args.reference,
                    "montant": args.amount,
                })
    except (ApiError, ValidationError) as error:
        parser.exit(1, f"{error.message if isinstance(error, ApiError) else error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
