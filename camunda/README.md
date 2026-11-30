# Camunda – Process orchestration

The two target processes, modelled in BPMN and executed by **Camunda 7.24 Run** (process engine, REST API, Cockpit, Tasklist). Camunda chains the operations of the services in the order defined by the processes, assigns the warehouse's manual step to Tasklist, and reacts to the business events: *Livraison confirmée* starts invoicing, and the accountant's actions in the existing accounting application (*Facture validée*, *Paiement enregistré*) move the order to its last statuses. It replaces the orchestrator role played by `services/demo_flow.py`.

For the services and their operations, see [`services/README.md`](../services/README.md); for message fields, identifiers and error codes, see [`contracts/README.md`](../contracts/README.md).

## Contents

| File | Role |
|---|---|
| `bpmn/traitement-livraison-commande.bpmn` | Process 1 – Order fulfilment and delivery |
| `bpmn/facturation-paiement.bpmn` | Process 2 – Invoicing and payment |
| `Dockerfile` | Builds the Camunda 7 Run image from the official Camunda download, with the HTTP connector and the PostgreSQL driver |
| `default.yml` | Camunda Run configuration: database, admin account, addresses of the operations called by the processes |
| [`../compose.yaml`](../compose.yaml) | Runs Camunda, its database, and the backing services |

The `.bpmn` files can be opened and edited in **Camunda Modeler** (desktop application, "Camunda 7" platform). They are deployed automatically when Camunda starts.

## Run

Requires Docker with Compose. Run all commands from the repository root.

| Action | Command |
|---|---|
| Start Camunda and the services | `docker compose up -d --build --wait` |
| Status | `docker compose ps` |
| Follow the logs | `docker compose logs -f camunda` |
| Deploy a modified BPMN file | `docker compose restart camunda` (only changed files create a new version) |
| Stop | `docker compose down` |
| Reset (delete process history and service data) | `docker compose --profile gateway down -v`, then rerun the startup command |

The first start downloads Camunda (about 100 MB) and takes about a minute.

| Web application | Address | Use |
|---|---|---|
| Cockpit | http://localhost:8080/camunda/app/cockpit/ | Deployed processes, running instances, incidents, history |
| Tasklist | http://localhost:8080/camunda/app/tasklist/ | Manual task of the warehouse: *Préparer le colis* |
| Admin | http://localhost:8080/camunda/app/admin/ | Users and groups |
| REST API | http://localhost:8080/engine-rest | Used by the API Gateway and ESB Exécution |

Account: `demo` / `demo` (demonstration only).

## Process 1 – Order fulfilment and delivery

Key: `traitement-livraison-commande`. Lanes: *Ventes*, *Logistique – entrepôt*, *Logistique – transport*.

| # | Element | Type | Operation / action | Order status after |
|---|---|---|---|---|
| 1 | Commande reçue | Start event | Started by the API Gateway with the variable `commande` | – |
| 2 | Valider la commande | Service task | `validateOrder` `POST /commandes` | `VALIDEE` |
| 3 | Commande valide ? | Exclusive gateway | `422` → end *Commande refusée* (reason in `motifRefus`) | – |
| 4 | Vérifier le stock | Service task | `checkStock` `POST /stock/verification` | – |
| 5 | Stock disponible ? | Exclusive gateway | Not available → end *Stock insuffisant* (`articlesManquants`) | – |
| 6 | Réserver les articles | Service task | `reserveItems` `POST /stock/reservations` | – |
| 7 | Passer la commande à « Réservée » | Service task | `updateOrderStatus` | `RESERVEE` |
| 8 | *(parallel gateway)* | Parallel split | The warehouse prepares the parcel **while** the delivery is planned | – |
| 8a | Préparer le colis | User task (group `entrepot`) | Done by the warehouse manager in Tasklist | – |
| 8b | Passer la commande à « Préparée » | Service task | `updateOrderStatus` | `PREPAREE` |
| 8c | Planifier l'expédition | Service task | `scheduleShipment` `POST /livraisons` | – |
| 9 | *(parallel gateway)* | Parallel join | Waits for both branches | – |
| 10 | Passer la commande à « Expédiée » | Service task | `updateOrderStatus` | `EXPEDIEE` |
| 11 | Livraison confirmée | Message catch event | Waits for the message `LivraisonConfirmee` | – |
| 12 | Passer la commande à « Livrée » | Service task | `updateOrderStatus` | `LIVREE` |
| 13 | Commande livrée | End event | – | – |

Once the order is validated, the process instance's **business key** is set to the `commandeId` (`CMD-1`…). Cockpit can find an instance by its order number, and the event is correlated with this key.

## Process 2 – Invoicing and payment

Key: `facturation-paiement`. Lanes: *Finance*, *Ventes*.

| # | Element | Type | Operation / action | Order status after |
|---|---|---|---|---|
| 1 | Livraison confirmée | Message start event | Started by the message `LivraisonConfirmee` | – |
| 2 | Lire la commande | Service task | `getOrder` `GET /commandes/{commandeId}` (amount to invoice) | – |
| 3 | Générer la facture | Service task | `generateInvoice` `POST /factures`: the invoice is placed in the accounting application by the Finance adapter | – |
| 4 | Facture validée | Message catch event | Waits for `FactureValidee`: the accountant validates the invoice in the accounting application | – |
| 5 | Passer la commande à « Facturée » | Service task | `updateOrderStatus` | `FACTUREE` |
| 6 | Paiement enregistré | Message catch event | Waits for `PaiementEnregistre`: the accountant enters the payment in the accounting application, PaymentService reports it | – |
| 7 | Passer la commande à « Payée » | Service task | `updateOrderStatus` | `PAYEE` |
| 8 | Commande payée | End event | – | – |

As required by the report (section 4.4 and the target RACI matrix), the Finance team keeps its usual screens: the accountant never works in Camunda. The validation of the invoice and the payment are entered in the existing accounting application, and reach Camunda as events (see *Finance events* below).

## The *Livraison confirmée* event

The driver's confirmation (`confirmDelivery`) makes ShipmentService publish `LivraisonConfirmee` on the broker (see [`services/README.md`](../services/README.md) → *Event and broker*). ESB Exécution reads it and delivers it to Camunda with **one** REST call:

```http
POST http://localhost:8080/engine-rest/message
Content-Type: application/json

{
  "messageName": "LivraisonConfirmee",
  "businessKey": "CMD-824",
  "all": true,
  "processVariables": {
    "commandeId":    {"value": "CMD-824"},
    "livraisonId":   {"value": "LIV-412"},
    "dateLivraison": {"value": "2026-11-15T10:29:00Z"}
  }
}
```

| Property | Value |
|---|---|
| Message name | `LivraisonConfirmee` (same as the event's `type`) |
| Correlation key | `businessKey` = `commandeId` of the event |
| `all: true` | The same message ends Process 1 (catch event) **and** starts Process 2 (start event) |
| Response | `204`; with `"resultEnabled": true`, `200` listing one `Execution` and one `ProcessDefinition` |

There is no relay through ESB Commandes & Finance: Camunda receives the event and starts invoicing itself, then calls the Finance side.

Until ESB Exécution is built, the call can be sent by hand after confirming a delivery (Swagger of ShipmentService, then the request above with `curl` or Postman).

## Finance events

Process 2 waits twice for the Finance side. Both messages go through the same REST call as above, sent by the Finance adapter through ESB Commandes & Finance, and are correlated with the order number:

| Message | When | `processVariables` |
|---|---|---|
| `FactureValidee` | The accountant validates the generated invoice in the accounting application | `factureId` |
| `PaiementEnregistre` | The accountant enters the merchant's payment in the accounting application; PaymentService reports it through the adapter | `factureId`, `referencePaiement`, `montant` |

```http
POST http://localhost:8080/engine-rest/message
Content-Type: application/json

{
  "messageName": "PaiementEnregistre",
  "businessKey": "CMD-824",
  "processVariables": {
    "factureId":         {"value": "FAC-031"},
    "referencePaiement": {"value": "VIR-2026-0042"},
    "montant":           {"value": 215.30}
  }
}
```

`PaiementEnregistre` is the message already defined in [`contracts/README.md`](../contracts/README.md). `FactureValidee` is new: `{type, commandeId, factureId}`.

**Finance integration status**

| Component | Change | Responsible |
|---|---|---|
| Accounting application and Finance adapter | Persists accounting actions and sends `FactureValidee` / `PaiementEnregistre` in the [local rehearsal](../services/finance-adapter/README.md) | Saidi |
| PaymentService | Reports the payments entered in the accounting application, instead of writing them there (`recordPayment` today) | Services owner |
| ESB Commandes & Finance | Forwards both messages to `POST /engine-rest/message` | Maher |

The local rehearsal sends both messages directly to Camunda. For ESB routing, point the adapter at `POST /finance/events` on the [Orders & Finance ESB](../esb-orders-finance/README.md).

## Starting an order (API Gateway)

```http
POST http://localhost:8080/engine-rest/process-definition/key/traitement-livraison-commande/start
Content-Type: application/json

{
  "variables": {
    "commande": {
      "type": "Json",
      "value": "{\"clientId\": \"SHOP-12\", \"adresse\": \"12 rue de Marseille, Tunis\", \"articles\": [{\"sku\": \"SKU-ECOUTEURS\", \"quantite\": 2, \"prixUnitaire\": 89.90}, {\"sku\": \"SKU-SOURIS\", \"quantite\": 1, \"prixUnitaire\": 35.50}]}"
    }
  }
}
```

`commande` is the `CreationCommande` message from the contracts. The response contains the process instance `id`. Order tracking does not go through Camunda: the Gateway calls `getOrder` on the exposed OrderService.

## How the service tasks call the operations

Each service task uses Camunda's **HTTP connector** (`http-connector`), configured in the BPMN file itself. No Java or worker code is involved.

| Part | Content |
|---|---|
| Input | `url` (address from `default.yml` + endpoint path), `method`, JSON headers, `payload` built from the process variables |
| Output `statutHttp` | Checks the HTTP status. Any status other than the expected one stops the task with the service's error message |
| Other outputs | Values read from the response with Camunda Spin (`commandeId`, `livraisonId`, `factureId`…) |

The addresses come from environment variables of the Camunda container, so the BPMN files do not depend on where the services run:

| Camunda variable | Default in the root stack | Compose override |
|---|---|---|
| `ORDER_URL` | `http://order-service:8001` | `ESB_ORDERS_FINANCE_URL` |
| `STOCK_URL` | `http://stock-service:8002` | `ESB_EXECUTION_URL` |
| `SHIPMENT_URL` | `http://shipment-service:8003` | `ESB_EXECUTION_URL` |
| `INVOICE_URL` | `http://invoice-service:8004` | `ESB_ORDERS_FINANCE_URL` |
| `PAYMENT_URL` | `http://payment-service:8005` | `ESB_ORDERS_FINANCE_URL` |
| `CAMUNDA_DB_URL` | `jdbc:postgresql://pg-camunda:5432/bd_camunda` | – |

Set the two override variables to route process calls through the Mule ESBs. Both ESBs expose the same paths and contracts as the services. The [middleware startup guide](../README.md#54-running-everything-in-order) gives the local Mule addresses.

## Failures and retries

- Every service task runs **asynchronously** (`asyncBefore`): it is committed before the call, so a failure never loses the progress already made.
- If a call fails (service down, unexpected status), Camunda retries it **3 times, 10 s apart** (`R3/PT10S`).
- After the last attempt, an **incident** appears in Cockpit with the service's error, for example `InvoiceService.generateInvoice : HTTP 502 {"erreur":"ADAPTATEUR_INDISPONIBLE", ...}`. Once the cause is fixed, **Retry** in Cockpit resumes the process where it stopped.
- The operations that can be repeated without side effects (`reserveItems`, `scheduleShipment`, `confirmDelivery`, the adapter's `POST /factures`) make these retries safe.
- The status changes that follow an event (*Livrée*, *Facturée*, *Payée*) run in the same transaction as the event correlation: if OrderService is unavailable, the `POST /message` call fails and the sender can resend the event later.

## Technical choices

| Choice | Reason |
|---|---|
| Camunda 7.24 Run | The orchestration server named in the report; includes Cockpit and Tasklist for the demonstration and the evidence. 7.24 is the last Community release |
| Image built from the official download | Camunda no longer publishes Camunda 7 images on Docker Hub. The `Dockerfile` downloads the official distribution and the libraries from Maven Central, and checks each file against its published checksum |
| HTTP connector in the BPMN | The calls, payloads and expected statuses are visible in the model; no additional code to deploy |
| PostgreSQL (BD Camunda) | Same database technology as the services; instances and history survive restarts |
| User task in Tasklist for the warehouse only | The parcel preparation remains a human step, as in the RACI matrix of the report |
| Message events for the Finance steps | The accountant keeps the existing accounting application, as required by the principle "intégrer plutôt que remplacer" |

## Differences with the report still to resolve

| Point | Report | Today | To do |
|---|---|---|---|
| ~~Calls to the services~~ | ~~Camunda calls the contracts exposed by the two ESBs~~ | **Done**: `ORDER_URL`/`STOCK_URL`/`SHIPMENT_URL`/`INVOICE_URL`/`PAYMENT_URL` now point at the two Mule ESBs | – |
| Route of *Livraison confirmée* | Section 4.3: Camunda subscribes to the event bus; section 5.5: relayed by the Finance ESB | Forwarded by ESB Exécution (`esb-execution/README.md`) | Choose one route and align the report |
| Preparation and planning | Section 3.2: preparation, *then* planning | In parallel (parallel gateway) | Update section 3.2 and the process figure |
| Merchant notifications | RACI: the merchant is informed at steps 1, 5, 7 and 9 | The merchant consults the status (`getOrder` through the Gateway) | Decide whether the Gateway notifies the merchant |
