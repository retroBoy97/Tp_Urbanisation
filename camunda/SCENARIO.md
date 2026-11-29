# End-to-end scenario through Camunda

`run_scenario.py` runs one order through both BPMN processes, from creation to `PAYEE`, and checks the order status after every step. Unlike `services/demo_flow.py`, it does not call the services in order itself: **Camunda does**. The script only plays the actors outside the processes.

| Role in the script | In the target architecture |
|---|---|
| Merchant: sends the order. With `--via-gateway`, to the API Gateway (`POST :8000/commandes`, plain order JSON), as in the target architecture; otherwise straight to Camunda (`POST /engine-rest/process-definition/key/traitement-livraison-commande/start`) | The merchant, through the API Gateway (Kong, Maher) |
| Warehouse: completes the user task *Préparer le colis* | The warehouse manager, in Tasklist |
| Driver: confirms the delivery (`POST /livraisons/{livraisonId}/confirmation` on ShipmentService) | The driver app |
| **[TEMPORARY]** forwards `LivraisonConfirmee` to Camunda (`POST /engine-rest/message`, `all: true`) | ESB Exécution, reading the RabbitMQ queue (Maher) |
| **[TEMPORARY]** sends `FactureValidee` and `PaiementEnregistre` | The accounting application + Finance adapter (Saidi), through ESB Commandes & Finance (Maher) |

The two TEMPORARY roles exist only until those components run. Switch them off with `--no-forward` and `--no-finance-events`: the script then waits for the real components to send the messages.

## Prerequisites

- The services running (`services/`: `docker compose up -d --build`) and Camunda running (`camunda/`: `docker compose up -d --build`).
- Python 3.10+ with `httpx` (`pip install httpx==0.29.0`).
- **Reset both stacks together.** Order numbers restart at `CMD-1` after a services reset, and would collide with old Camunda instances that have the same business key. The script stops with a clear message if it detects this.
  ```bash
  cd services && docker compose down -v && docker compose up -d
  cd ../camunda && docker compose down -v && docker compose up -d
  ```

## Run

```bash
python camunda/run_scenario.py            # nominal scenario, ends with the order PAYEE
python camunda/run_scenario.py --errors   # also the two refusal paths of Process 1
```

| Option | Effect |
|---|---|
| `--errors` | Also runs an unknown merchant (`SHOP-99` → end *Commande refusée*) and an out-of-stock product (`SKU-ECRAN-27` → end *Stock insuffisant*) |
| `--no-forward` | Does not forward `LivraisonConfirmee`; waits for ESB Exécution to do it |
| `--no-finance-events` | Does not send the Finance events; waits for the Finance side |
| `--pause-before-invoice` | Pauses before invoicing so a service can be stopped; incidents are then reported and the script waits for Retry in Cockpit |
| `--via-gateway` | Sends every order to the API Gateway (`api-gateway/`: `docker compose up -d`) instead of Camunda. The Gateway's answer does not contain the order number yet (it is assigned by *Valider la commande*, which runs just after), so the script finds the new Process 1 instance in Camunda. Run one scenario at a time in this mode |

Addresses default to `localhost` and can be changed with `CAMUNDA_URL`, `ORDER_URL`, `SHIPMENT_URL` and `GATEWAY_URL` (default `http://localhost:8000`). Exit code `0` means every step succeeded.

To route all of Camunda's calls through the two Mule ESBs (ESB Commandes & Finance on port 8082, ESB Exécution on port 8081) instead of calling the services directly, start Camunda with the override file:

```bash
cd camunda && docker compose -f docker-compose.yml -f docker-compose.esb.yml up -d
```

## Sample output (2026-11-29, fresh stacks)

```
  OK  Camunda running, both processes deployed  [0.8 s]

Process 1 - order fulfilment and delivery
  OK  Merchant: order sent, Process 1 started  [0.3 s]
  OK  Camunda: order validated, stock checked and reserved  (CMD-1)  [2.8 s]
  OK  OrderService: status RESERVEE  [0.6 s]
  OK  Warehouse: task 'Préparer le colis' completed  [0.6 s]
  OK  Camunda: shipment planned, order EXPEDIEE, waiting for the delivery  (LIV-1)  [1.8 s]
  OK  Driver: delivery confirmed, LivraisonConfirmee published on the broker  [0.5 s]
  OK  [TEMPORARY] event forwarded to Camunda (stands in for ESB Exécution)  [0.6 s]
  OK  Camunda: Process 1 ended, order LIVREE  [1.3 s]

Process 2 - invoicing and payment
  OK  Camunda: Process 2 started by the same event  [0.5 s]
  OK  Camunda: invoice generated in the accounting application  (FAC-1, 215.3 TND)  [1.7 s]
  OK  [TEMPORARY] FactureValidee sent (stands in for the accounting app + Finance adapter)  [0.6 s]
  OK  OrderService: status FACTUREE  [0.6 s]
  OK  [TEMPORARY] PaiementEnregistre sent (stands in for the accounting app + Finance adapter)  [1.1 s]
  OK  Camunda: Process 2 ended, order PAYEE  (CMD-1)  [1.5 s]

Process 1 - refusal paths
  OK  Unknown merchant SHOP-99: ended at 'Commande refusée'  (Client SHOP-99 inconnu)  [2.0 s]
  OK  SKU-ECRAN-27 out of stock: ended at 'Stock insuffisant'  (["SKU-ECRAN-27"])  [2.0 s]

Scenario completed.
```

## Known limit (open decision)

If the driver confirms the delivery **before** Process 1 waits for it (parcel not yet prepared), the event only starts Process 2: Process 1 then waits forever and invoicing fails on `409 TRANSITION_INVALIDE`. Measured on 2026-11-29. Until the BPMN is changed, always confirm the delivery after the order is `EXPEDIEE`. A fix is proposed to the BPMN owners: `LivraisonConfirmee` goes to Process 1 only, and Process 1 starts Process 2 after `LIVREE`.
