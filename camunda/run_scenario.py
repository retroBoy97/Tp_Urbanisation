"""
End-to-end scenario through Camunda: one order from creation to PAYEE, run by the two BPMN processes.

Unlike services/demo_flow.py, this script does NOT chain the services itself: Camunda does.
The script only plays the people and systems outside the processes, and checks the result
after each step:

    Merchant        sends the order; with --via-gateway to the API Gateway (target architecture),
                    otherwise straight to Camunda's start endpoint
    Warehouse       completes the user task "Préparer le colis" (normally done in Tasklist)
    Driver          confirms the delivery on ShipmentService (publishes LivraisonConfirmee)
    [TEMPORARY]     forwards LivraisonConfirmee to Camunda, standing in for ESB Exécution
    [TEMPORARY]     sends FactureValidee and PaiementEnregistre, standing in for the accounting
                    application + Finance adapter + ESB Commandes & Finance

The two TEMPORARY roles exist only until Maher's ESBs and Saidi's adapter are running.
Switch them off with --no-forward and --no-finance-events: the script then waits for those
components to send the messages instead of sending them itself.

Usage (services and Camunda running, see services/README.md and camunda/README.md):
    python run_scenario.py                 # nominal scenario, ends with the order PAYEE
    python run_scenario.py --errors        # also runs the two refusal paths of Process 1
    python run_scenario.py --no-forward --no-finance-events   # once the ESBs and adapter exist
    python run_scenario.py --pause-before-invoice   # pause to stop a service and test Retry in Cockpit
    python run_scenario.py --via-gateway --errors   # orders sent by the merchant to the API Gateway

Each OK line ends with the time spent since the previous step, in seconds.

Addresses default to localhost and can be changed with CAMUNDA_URL, ORDER_URL, SHIPMENT_URL and
GATEWAY_URL.
Requires Python 3.10+ and httpx (pip install httpx==0.29.0). Exit code 0 if every step succeeded.
"""
import argparse
import json
import os
import sys
import time
from urllib.parse import quote

import httpx

CAMUNDA = os.environ.get("CAMUNDA_URL", "http://localhost:8080/engine-rest")
ORDER_URL = os.environ.get("ORDER_URL", "http://localhost:8001")
SHIPMENT_URL = os.environ.get("SHIPMENT_URL", "http://localhost:8003")
GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://localhost:8000")

P1, P2 = "traitement-livraison-commande", "facturation-paiement"
TIMEOUT = 60  # seconds to wait for Camunda's asynchronous steps (each retry waits 10 s)

ORDER = {
    "clientId": "SHOP-12",
    "adresse": "12 rue de Marseille, Tunis",
    "articles": [
        {"sku": "SKU-ECOUTEURS", "quantite": 2, "prixUnitaire": 89.90},
        {"sku": "SKU-SOURIS", "quantite": 1, "prixUnitaire": 35.50},
    ],
}


class StepFailed(Exception):
    """A step did not reach its expected state. Stops the scenario with an explanation."""


def http(method: str, url: str, body: dict | None = None, expected: tuple = (200,)) -> dict | list | None:
    """Send a request and check its status code.

    Args:
        method (str): HTTP method
        url (str): full address
        body (dict | None): JSON body, if any
        expected (tuple): status codes that mean success

    Returns:
        dict | list | None: the JSON answer, or None for an empty answer (204)

    Raises:
        StepFailed: if the address is unreachable or answers with another status code
    """
    try:
        r = httpx.request(method, url, json=body, timeout=15)
    except httpx.HTTPError as e:
        raise StepFailed(f"{method} {url} unreachable ({e})")
    if r.status_code not in expected:
        raise StepFailed(f"{method} {url} -> {r.status_code} {r.text}")
    return r.json() if r.content else None


_last_step = time.monotonic()


def step(title: str, detail: str = "") -> None:
    """Print one completed step, with the time elapsed since the previous one."""
    global _last_step
    now = time.monotonic()
    print(f"  OK  {title}" + (f"  ({detail})" if detail else "") + f"  [{now - _last_step:.1f} s]")
    _last_step = now


def reset_clock() -> None:
    """Restart the step timer, e.g. after waiting for the user."""
    global _last_step
    _last_step = time.monotonic()


def incidents(instance_id: str) -> list[str]:
    """List the open incidents of a process instance (failed service calls after 3 retries)."""
    found = http("GET", f"{CAMUNDA}/incident?processInstanceId={instance_id}") or []
    return [f"{i['activityId']}: {i.get('incidentMessage')}" for i in found]


def wait_for(what: str, check, instance_id: str | None = None, timeout: int = TIMEOUT,
             tolerate_incidents: bool = False):
    """Poll until check() returns a truthy value, failing early if the instance has an incident.

    Args:
        what (str): description used in the error message
        check (callable): returns the awaited value, or a falsy value to keep waiting
        instance_id (str | None): process instance whose incidents are watched
        timeout (int): seconds before giving up
        tolerate_incidents (bool): report incidents and keep waiting (someone fixes the cause and
            clicks Retry in Cockpit) instead of failing

    Returns:
        the truthy value returned by check()

    Raises:
        StepFailed: after the timeout, or as soon as an incident appears (unless tolerated)
    """
    deadline = time.time() + timeout
    reported = set()
    while time.time() < deadline:
        value = check()
        if value:
            return value
        if instance_id and (open_incidents := incidents(instance_id)):
            if not tolerate_incidents:
                raise StepFailed(f"incident while waiting for {what}: {open_incidents}")
            for incident in set(open_incidents) - reported:
                print(f"  !!  incident in Cockpit: {incident}")
                print("      fix the cause, then click Retry in Cockpit (or PUT /job/{id}/retries)")
            reported.update(open_incidents)
        time.sleep(1)
    raise StepFailed(f"timeout ({timeout}s) waiting for {what}")


def order_status(commande_id: str) -> str:
    """Read the order's current status from OrderService (getOrder)."""
    return http("GET", f"{ORDER_URL}/commandes/{commande_id}")["statut"]


def expect_status(commande_id: str, statut: str) -> None:
    """Wait until OrderService shows the expected status."""
    wait_for(f"order {commande_id} in status {statut}", lambda: order_status(commande_id) == statut)


def history(instance_id: str) -> dict:
    """Read a process instance from Camunda's history (works for running and ended instances)."""
    return http("GET", f"{CAMUNDA}/history/process-instance/{instance_id}")


def variable(instance_id: str, name: str):
    """Read a process variable, from history so that it also works after the instance ended."""
    found = http("GET", f"{CAMUNDA}/history/variable-instance?processInstanceId={instance_id}"
                        f"&variableName={name}") or []
    return found[0]["value"] if found else None


def waiting_for_message(instance_id: str, message: str) -> bool:
    """Check whether the instance is waiting at a message catch event with this name."""
    found = http("GET", f"{CAMUNDA}/execution?processInstanceId={instance_id}"
                        f"&messageEventSubscriptionName={message}") or []
    return bool(found)


def ended_at(instance_id: str) -> str | None:
    """Return the id of the end event an ended instance went through, or None if still running."""
    if history(instance_id)["state"] != "COMPLETED":
        return None
    ends = http("GET", f"{CAMUNDA}/history/activity-instance?processInstanceId={instance_id}"
                       f"&activityType=noneEndEvent") or []
    return ends[0]["activityId"] if ends else "?"


def send_message(name: str, business_key: str, variables: dict, all_: bool = False) -> None:
    """Correlate a BPMN message (POST /message), as the ESBs will do in the target architecture."""
    body = {"messageName": name, "businessKey": business_key, "all": all_,
            "processVariables": variables}
    http("POST", f"{CAMUNDA}/message", body, expected=(200, 204))


def p1_instances() -> list[dict]:
    """List every instance of Process 1, running or ended, most recent first."""
    return http("GET", f"{CAMUNDA}/history/process-instance?processDefinitionKey={P1}"
                       "&sortBy=startTime&sortOrder=desc") or []


def start_order(order: dict, via_gateway: bool = False) -> str:
    """Send a CreationCommande and return the id of the Process 1 instance it started.

    Args:
        order (dict): the merchant's order
        via_gateway (bool): send the plain order to the API Gateway (POST /commandes), as a
            merchant does, instead of calling Camunda's start endpoint directly

    Returns:
        str: the process instance id

    Raises:
        StepFailed: if the order is refused or no new instance (or more than one) appears
    """
    if not via_gateway:
        body = {"variables": {"commande": {"value": json.dumps(order), "type": "Json"}}}
        return http("POST", f"{CAMUNDA}/process-definition/key/{P1}/start", body)["id"]
    # The Gateway's answer is not part of the contract: find the new instance in Camunda instead.
    before = {i["id"] for i in p1_instances()}
    http("POST", f"{GATEWAY_URL}/commandes", order, expected=(200, 201))
    new = wait_for("the new Process 1 instance in Camunda",
                   lambda: [i for i in p1_instances() if i["id"] not in before])
    if len(new) > 1:
        raise StepFailed(f"{len(new)} new instances of Process 1: another order was sent at the same time")
    return new[0]["id"]


def nominal(forward: bool, finance_events: bool, pause_before_invoice: bool = False,
            via_gateway: bool = False) -> None:
    """Run one order through Process 1 and Process 2, checking every status.

    Args:
        forward (bool): forward LivraisonConfirmee to Camunda (stand-in for ESB Exécution)
        finance_events (bool): send FactureValidee and PaiementEnregistre (stand-in for Finance)
        pause_before_invoice (bool): wait for Enter before the event is forwarded, so a service
            can be stopped to test the incident and Retry in Cockpit; incidents during invoicing
            are then reported instead of stopping the scenario
        via_gateway (bool): the merchant sends the order to the API Gateway
    """
    print("\nProcess 1 - order fulfilment and delivery")
    p1 = start_order(ORDER, via_gateway)
    step("Merchant: order sent" + (" through the API Gateway" if via_gateway else "")
         + ", Process 1 started", f"instance {p1}")

    task = wait_for("the task 'Préparer le colis'",
                    lambda: http("GET", f"{CAMUNDA}/task?processInstanceId={p1}"
                                        f"&taskDefinitionKey=preparerColis"), p1)[0]
    p1_history = history(p1)
    commande_id = p1_history["businessKey"]
    if not commande_id:
        raise StepFailed("business key not set after validation")
    # Order numbers restart at CMD-1 when the services' data is reset. Instances left in Camunda
    # with the same business key would receive this order's messages: refuse to go on.
    others = [i["id"] for i in http("GET", f"{CAMUNDA}/process-instance?businessKey={commande_id}") or []
              if i["id"] != p1]
    if others:
        raise StepFailed(f"Camunda still has running instances for {commande_id} ({others}) from before "
                         "a reset of the services. From the repository root, reset both databases with "
                         "docker compose --profile gateway down -v, then start the stack with the same options.")
    step("Camunda: order validated, stock checked and reserved", commande_id)
    statut = order_status(commande_id)
    # The parallel branch "Planifier l'expédition" may already be done; the order is RESERVEE here.
    if statut != "RESERVEE":
        raise StepFailed(f"expected RESERVEE while the parcel is being prepared, got {statut}")
    step("OrderService: status RESERVEE")

    http("POST", f"{CAMUNDA}/task/{task['id']}/complete",
         {"variables": {"colisPrepare": {"value": True, "type": "Boolean"}}}, expected=(200, 204))
    step("Warehouse: task 'Préparer le colis' completed")

    wait_for("Process 1 waiting for LivraisonConfirmee",
             lambda: waiting_for_message(p1, "LivraisonConfirmee"), p1)
    expect_status(commande_id, "EXPEDIEE")
    livraison_id = variable(p1, "livraisonId")
    step("Camunda: shipment planned, order EXPEDIEE, waiting for the delivery", livraison_id)

    event = http("POST", f"{SHIPMENT_URL}/livraisons/{livraison_id}/confirmation")
    step("Driver: delivery confirmed, LivraisonConfirmee published on the broker")

    if pause_before_invoice:
        print("\n  ||  Paused before invoicing. To test the failure handling, stop InvoiceService now:\n"
              "        docker compose stop invoice-service  # from the repository root\n"
              "      'Générer la facture' will then fail 3 times, 10 s apart, and show an incident in\n"
              "      Cockpit (http://localhost:8080/camunda). Restart the service and click Retry.")
        input("      Press Enter to continue... ")
        reset_clock()

    if forward:
        send_message("LivraisonConfirmee", commande_id, {
            "commandeId": {"value": event["commandeId"], "type": "String"},
            "livraisonId": {"value": event["livraisonId"], "type": "String"},
            "dateLivraison": {"value": event["dateLivraison"], "type": "String"},
        }, all_=True)
        step("[TEMPORARY] event forwarded to Camunda (stands in for ESB Exécution)")
    else:
        print("  ..  waiting for ESB Exécution to forward the event")

    wait_for("Process 1 to end", lambda: ended_at(p1) == "commandeLivree", p1)
    expect_status(commande_id, "LIVREE")
    step("Camunda: Process 1 ended, order LIVREE")

    print("\nProcess 2 - invoicing and payment")
    # Only an instance started after this order's Process 1: older ones may share the business key.
    started_after = quote(p1_history["startTime"])
    p2_list = wait_for("Process 2 to start",
                       lambda: http("GET", f"{CAMUNDA}/history/process-instance?processDefinitionKey={P2}"
                                           f"&processInstanceBusinessKey={commande_id}"
                                           f"&startedAfter={started_after}"))
    if len(p2_list) > 1:
        raise StepFailed(f"{len(p2_list)} instances of Process 2 for {commande_id}: the event started it twice")
    p2 = p2_list[0]["id"]
    step("Camunda: Process 2 started by the same event", f"instance {p2}")

    invoice_timeout = 600 if pause_before_invoice else TIMEOUT
    if finance_events:
        wait_for("Process 2 waiting for FactureValidee", lambda: waiting_for_message(p2, "FactureValidee"), p2,
                 timeout=invoice_timeout, tolerate_incidents=pause_before_invoice)
    facture_id = wait_for("the accounting invoice", lambda: variable(p2, "factureId"), p2,
                          timeout=invoice_timeout, tolerate_incidents=pause_before_invoice)
    montant = variable(p2, "montantTotal")
    step("Camunda: invoice generated in the accounting application", f"{facture_id}, {montant} TND")

    if finance_events:
        send_message("FactureValidee", commande_id, {"factureId": {"value": facture_id, "type": "String"}})
        step("[TEMPORARY] FactureValidee sent (stands in for the accounting app + Finance adapter)")
        expect_status(commande_id, "FACTUREE")
        step("OrderService: status FACTUREE")
        wait_for("Process 2 waiting for PaiementEnregistre",
                 lambda: waiting_for_message(p2, "PaiementEnregistre"), p2)
        send_message("PaiementEnregistre", commande_id, {
            "factureId": {"value": facture_id, "type": "String"},
            "referencePaiement": {"value": "VIR-2026-0042", "type": "String"},
            "montant": {"value": montant, "type": "Double"},
        })
        step("[TEMPORARY] PaiementEnregistre sent (stands in for the accounting app + Finance adapter)")
    else:
        print("  ..  waiting for the accountant to validate the invoice and record payment")
        # Accounting can send both messages between polls, and PAYEE requires FACTUREE.
        wait_for("the order to be invoiced", lambda: order_status(commande_id) in ("FACTUREE", "PAYEE"), p2)
        step("OrderService: invoicing confirmed")

    wait_for("Process 2 to end", lambda: ended_at(p2) == "commandePayee", p2)
    expect_status(commande_id, "PAYEE")
    step("Camunda: Process 2 ended, order PAYEE", commande_id)


def refusals(via_gateway: bool = False) -> None:
    """Run the two refusal paths of Process 1: unknown merchant, product out of stock."""
    print("\nProcess 1 - refusal paths")
    p = start_order({**ORDER, "clientId": "SHOP-99"}, via_gateway)
    wait_for("end 'Commande refusée'", lambda: ended_at(p) == "commandeRefusee", p)
    step("Unknown merchant SHOP-99: ended at 'Commande refusée'", variable(p, "motifRefus"))

    p = start_order({**ORDER, "articles": [{"sku": "SKU-ECRAN-27", "quantite": 1, "prixUnitaire": 499.0}]},
                    via_gateway)
    wait_for("end 'Stock insuffisant'", lambda: ended_at(p) == "stockInsuffisant", p)
    step("SKU-ECRAN-27 out of stock: ended at 'Stock insuffisant'", variable(p, "articlesManquants"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--errors", action="store_true", help="also run the refusal paths of Process 1")
    parser.add_argument("--no-forward", action="store_true",
                        help="do not forward LivraisonConfirmee (ESB Exécution does it)")
    parser.add_argument("--no-finance-events", action="store_true",
                        help="do not send FactureValidee / PaiementEnregistre (the Finance side does it)")
    parser.add_argument("--pause-before-invoice", action="store_true",
                        help="pause before invoicing to test an incident and Retry in Cockpit")
    parser.add_argument("--via-gateway", action="store_true",
                        help="send the orders to the API Gateway (POST /commandes) instead of Camunda")
    args = parser.parse_args()

    print(f"Camunda: {CAMUNDA}\nOrderService: {ORDER_URL}\nShipmentService: {SHIPMENT_URL}"
          + (f"\nAPI Gateway: {GATEWAY_URL}" if args.via_gateway else ""))
    try:
        http("GET", f"{CAMUNDA}/engine")
        for name in (P1, P2):
            http("GET", f"{CAMUNDA}/process-definition/key/{name}")
        step("Camunda running, both processes deployed")
        nominal(forward=not args.no_forward, finance_events=not args.no_finance_events,
                pause_before_invoice=args.pause_before_invoice, via_gateway=args.via_gateway)
        if args.errors:
            refusals(args.via_gateway)
    except StepFailed as e:
        print(f"\nFAILED: {e}")
        return 1
    print("\nScenario completed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
