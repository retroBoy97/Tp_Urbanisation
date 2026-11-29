"""
End-to-end scenario: runs one order through both processes, from creation to payment.

The script plays the orchestrator's role: it calls the services in the order defined by
Process 1 (order fulfilment and delivery) and Process 2 (invoicing and payment), and moves
the order to its next status after each business step.

Usage (from the services/ folder, with the services running):
    python demo_flow.py              # nominal scenario, ends with the order PAYEE
    python demo_flow.py --errors     # also shows how the services reject invalid requests

Service addresses default to localhost and can be changed with environment variables
(ORDER_URL, STOCK_URL, SHIPMENT_URL, INVOICE_URL, PAYMENT_URL, RABBITMQ_URL),
for example to run the scenario against services deployed on other machines.
"""
import argparse
import os
import sys
import warnings

import httpx
import pika

# pika 1.5 flags BlockingConnection as deprecated ahead of pika 2.0; the version is pinned to 1.5.0.
warnings.filterwarnings("ignore", message="BlockingConnection is deprecated")

URLS = {
    "OrderService": os.environ.get("ORDER_URL", "http://localhost:8001"),
    "StockService": os.environ.get("STOCK_URL", "http://localhost:8002"),
    "ShipmentService": os.environ.get("SHIPMENT_URL", "http://localhost:8003"),
    "InvoiceService": os.environ.get("INVOICE_URL", "http://localhost:8004"),
    "PaymentService": os.environ.get("PAYMENT_URL", "http://localhost:8005"),
}
RABBITMQ_URL = os.environ.get("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")

ORDER = {
    "clientId": "SHOP-12",
    "adresse": "12 rue de Marseille, Tunis",
    "articles": [
        {"sku": "SKU-ECOUTEURS", "quantite": 2, "prixUnitaire": 89.90},
        {"sku": "SKU-SOURIS", "quantite": 1, "prixUnitaire": 35.50},
    ],
}


class StepFailed(Exception):
    """
    A service answered with an unexpected status code.
    Stops the scenario and reports the service's error message.
    """


def call(service: str, method: str, path: str, body: dict | None = None, expected: int = 200) -> dict:
    """Send a request to a service and check the HTTP status code.

    Args:
        service (str): service name, a key of URLS, e.g. "OrderService"
        method (str): HTTP method, e.g. "POST"
        path (str): endpoint path, e.g. "/commandes"
        body (dict | None): JSON body to send, if any
        expected (int): status code that means success

    Returns:
        dict: the JSON response of the service

    Raises:
        StepFailed: if the service is unreachable or answers with another status code
    """
    try:
        r = httpx.request(method, URLS[service] + path, json=body, timeout=10)
    except httpx.HTTPError as e:
        raise StepFailed(f"{service} unreachable at {URLS[service]} ({e})")
    if r.status_code != expected:
        raise StepFailed(f"{service} {method} {path} → {r.status_code} {r.text}")
    return r.json()


def step(title: str, detail: str = "") -> None:
    """Print one completed step of the scenario.

    Args:
        title (str): what was done, e.g. "Stock reserved"
        detail (str): optional values to show, e.g. the generated ID
    """
    print(f"  ✓ {title:<38} {detail}")


def set_status(commande_id: str, statut: str) -> None:
    """Move the order to its next status in the cycle (updateOrderStatus).

    Args:
        commande_id (str): order ID, e.g. "CMD-1"
        statut (str): the next status, e.g. "RESERVEE"
    """
    call("OrderService", "PATCH", f"/commandes/{commande_id}/statut", {"statut": statut})
    step(f"Order status → {statut}")


def queued_events() -> str:
    """Read how many LivraisonConfirmee events are waiting in the broker.

    Asks RabbitMQ directly (passive queue declaration), which returns the exact count
    immediately. This is only displayed, never required.

    Returns:
        str: the number of waiting messages, or a note if the broker cannot be reached
    """
    try:
        with pika.BlockingConnection(pika.URLParameters(RABBITMQ_URL)) as conn:
            queue = conn.channel().queue_declare("livraison.confirmee", passive=True)
        return f"{queue.method.message_count} message(s) waiting in queue livraison.confirmee"
    except (pika.exceptions.AMQPError, OSError):
        return "(broker not reachable)"


def check_services() -> None:
    """Check that every service answers its health endpoint before starting.

    Raises:
        StepFailed: if a service is not running
    """
    print("Services")
    for service in URLS:
        call(service, "GET", "/health")
        step(service, URLS[service])


def process_1(order: dict) -> tuple[dict, dict]:
    """Run Process 1: order fulfilment and delivery.

    Args:
        order (dict): the merchant's order (CreationCommande)

    Returns:
        tuple[dict, dict]: the created order (Commande) and the delivery event (LivraisonConfirmee)
    """
    print("\nProcess 1 – Order fulfilment and delivery")
    commande = call("OrderService", "POST", "/commandes", order, expected=201)
    cid = commande["commandeId"]
    step("Order received and validated", f"{cid}, total {commande['montantTotal']} TND")

    articles = [{"sku": a["sku"], "quantite": a["quantite"]} for a in order["articles"]]
    dispo = call("StockService", "POST", "/stock/verification", {"commandeId": cid, "articles": articles})
    if not dispo["disponible"]:
        raise StepFailed(f"Products unavailable: {', '.join(dispo['manquants'])}")
    step("Stock checked", "all products available")

    call("StockService", "POST", "/stock/reservations", {"commandeId": cid, "articles": articles}, expected=201)
    step("Stock reserved")
    set_status(cid, "RESERVEE")

    step("Parcel prepared by the warehouse", "(manual task)")
    set_status(cid, "PREPAREE")

    livraison = call("ShipmentService", "POST", "/livraisons",
                     {"commandeId": cid, "adresse": order["adresse"]}, expected=201)
    step("Delivery scheduled", f"{livraison['livraisonId']}, planned {livraison['datePrevue'][:10]}")
    set_status(cid, "EXPEDIEE")

    event = call("ShipmentService", "POST", f"/livraisons/{livraison['livraisonId']}/confirmation")
    step("Delivery confirmed by the driver", f"event {event['type']} published")
    step("Broker", queued_events())
    set_status(cid, "LIVREE")
    return commande, event


def process_2(commande: dict, event: dict) -> None:
    """Run Process 2: invoicing and payment, started by the LivraisonConfirmee event.

    Args:
        commande (dict): the order created in Process 1
        event (dict): the LivraisonConfirmee event that triggers invoicing
    """
    cid = event["commandeId"]
    print(f"\nProcess 2 – Invoicing and payment (triggered by {event['type']} for {cid})")
    facture = call("InvoiceService", "POST", "/factures",
                   {"commandeId": cid, "montant": commande["montantTotal"]}, expected=201)
    step("Invoice generated", f"{facture['factureId']}, {facture['montant']} TND")
    set_status(cid, "FACTUREE")

    paiement = {"commandeId": cid, "factureId": facture["factureId"],
                "referencePaiement": f"VIR-{cid}", "montant": facture["montant"]}
    call("PaymentService", "POST", "/paiements", paiement, expected=201)
    step("Payment recorded", paiement["referencePaiement"])
    set_status(cid, "PAYEE")

    final = call("OrderService", "GET", f"/commandes/{cid}")
    print(f"\nResult: order {cid} is {final['statut']}")


def error_cases(commande_id: str) -> None:
    """Show that the services reject invalid requests with a clear error.

    Args:
        commande_id (str): an order that is already PAYEE
    """
    print("\nError handling")
    cases = [
        ("Unknown merchant", "OrderService", "POST", "/commandes",
         {**ORDER, "clientId": "SHOP-99"}, 422),
        ("Out-of-stock product", "StockService", "POST", "/stock/reservations",
         {"commandeId": "CMD-999", "articles": [{"sku": "SKU-ECRAN-27", "quantite": 1}]}, 409),
        ("Skipping a status", "OrderService", "PATCH", f"/commandes/{commande_id}/statut",
         {"statut": "RECUE"}, 409),
        ("Unknown order", "OrderService", "GET", "/commandes/CMD-999", None, 404),
    ]
    for title, service, method, path, body, code in cases:
        error = call(service, method, path, body, expected=code)
        step(f"{title} → {code}", f"{error['erreur']}: {error['message']}")


def main() -> int:
    """Run the scenario and report the outcome.

    Returns:
        int: 0 if every step succeeded, 1 otherwise (used as the process exit code)
    """
    parser = argparse.ArgumentParser(description="Run one order through both LogiSphere processes.")
    parser.add_argument("--errors", action="store_true", help="also demonstrate rejected requests")
    args = parser.parse_args()
    try:
        check_services()
        commande, event = process_1(ORDER)
        process_2(commande, event)
        if args.errors:
            error_cases(commande["commandeId"])
    except StepFailed as e:
        print(f"\n  ✗ {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
