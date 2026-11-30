# LogiSphere – Information System Urbanisation

## 1. Overview

LogiSphere is a logistics company serving e-commerce merchants: it stores their products, prepares and delivers their orders, then invoices them. Its information system grew department by department (Sales, Logistics, Finance, HR), leaving each application isolated: orders are re-entered by hand, statuses are inconsistent from one tool to another, and invoices are produced manually after delivery.

The project applies an **urbanisation** approach, following the TOGAF ADM method and ArchiMate notation, to move this system to a target architecture that keeps the existing applications while making them communicate:

- a single entry point for merchants (**API Gateway**);
- business processes chained automatically by an **orchestration server** (Camunda);
- applications connected through **two ESBs** (Execution, Orders & Finance) using a **common data format**;
- a **broker** for business events such as *Livraison confirmée*;
- one master application per data item and a single, unified order status cycle.

The architecture work (baseline, target, business processes, application and data views) is documented in the project report. The current phase is the **technical validation (proof of concept)**: implementing the two target processes, *Order fulfilment and delivery* and *Invoicing and payment*, on real middleware, with components deployed on separate machines and communicating during a live request.

### Run the local demo

From the repository root, run:

```bash
docker compose up -d --build --wait
uv run --with httpx==0.29.0 python camunda/run_scenario.py --errors
```

The root `compose.yaml` starts Camunda in direct mode with the services, PostgreSQL, RabbitMQ, and the persistent Finance adapter. The default scenario supplies the delivery and Finance events. Use the [accounting rehearsal](services/finance-adapter/README.md) to generate Finance events from the accounting app. For the Mule ESBs and Kong, see [Running everything, in order](#54-running-everything-in-order).

If the old separate projects are still running, stop their containers to free the ports. This keeps their data in the old volumes:

```bash
for project in logisphere logisphere-camunda logisphere-gateway; do
  for container in $(docker ps -q --filter "label=com.docker.compose.project=$project"); do
    docker stop "$container"
  done
done
```

The `logisphere-local` project uses its own volumes. `docker compose down` stops it and keeps those volumes.

### Azure staging

Use the Azure CLI subscription containing `rg-logisphere-staging`. Set `AZURE_STAGING_SUBSCRIPTION` if your active subscription is different.

```bash
./scripts/azure-staging-resume.sh
./scripts/azure-staging-pause.sh
```

The resume command prints the shared HTTPS URL. Sign in with the staging credentials, then use `demo` / `demo` in Camunda. In Yaak, import the staging collection, select **Azure Staging**, and set `LOGISPHERE_STAGING_PASSWORD` to the team password. The import file contains the staging URLs and request chains. Share the password separately.

The [Caddy configuration](deployment/azure/Caddyfile) routes the workflow and Camunda UI to services listening on the VM's loopback address. The Caddy service keeps the hashed credentials in `/etc/caddy/logisphere-auth.caddy`, and the VM's Compose `.env` sets `CAMUNDA_FORWARD_HEADERS_STRATEGY=framework` so Camunda generates HTTPS redirects. Azure allows public traffic to Caddy on ports `80` and `443`. The SSH rule allows the operator's public IP.

The pause script deallocates the VM and preserves the disk. The shared URL works again when the services boot. For SSH tunnel access, run the resume script with `--tunnel` and clear the **Azure Staging** selection in Yaak to use the local URLs.

## 2. Repository structure

```
Tp_Lilia/
├── README.md
├── compose.yaml                  Services, databases, RabbitMQ, Camunda, and optional Kong
├── Docs/                          Project report and task assignment
├── api-gateway/                   Single entry point for merchants (Kong Gateway, DB-less)
│   ├── README.md                  Design choice, routes, Camunda integration
│   └── kong.yml                   Declarative routes and the order-submission transform
├── camunda/                       Orchestration of the two processes (Camunda 7 Run)
│   ├── README.md                  Run, process steps, event correlation, configuration
│   ├── bpmn/                      Process 1 and Process 2 in BPMN, deployed at startup
│   ├── Dockerfile                 Camunda image built from the official download
│   └── default.yml                Camunda configuration (database, service addresses)
├── contracts/                     Interface definitions of the services
│   ├── README.md                  Conventions, identifiers, status cycle, messages, errors
│   ├── *-service.yaml             OpenAPI description of each service
│   ├── finance-adapter.yaml       Interface expected from the Finance adapter
│   └── livraison-confirmee.json   JSON Schema of the delivery event
├── esb-execution/                 Mediates Camunda and the Logistics domain (Mule)
│   ├── README.md                  Operations, broker consumer, status
│   └── src/main/mule/             Flows: checkStock, reserveItems, scheduleShipment, trackDelivery, confirmDelivery
├── esb-orders-finance/            Mediates Camunda and the Ventes/Finance domain (Mule)
│   ├── README.md                  Operations, broker consumer, status
│   └── src/main/mule/             Flows: validateOrder, updateOrderStatus, getOrder, generateInvoice, recordPayment
└── services/                      Implementation of the five business services
    ├── README.md                  Usage guide: run, endpoints, call order, configuration
    ├── export_contracts.py        Generates the contracts from the code
    ├── demo_flow.py               End-to-end scenario, from order to payment
    ├── common/                    Shared message models, error format and adapter client
    ├── order-service/             Orders (BD Ventes)
    ├── stock-service/             Stock and reservations (BD Logistique)
    ├── shipment-service/          Deliveries and the Livraison confirmée event (BD Logistique)
    ├── invoice-service/           Invoicing through the Finance adapter
    ├── payment-service/           Payments through the Finance adapter
    └── finance-adapter/           Accounting simulation, file adapter and Finance event outbox
```

## 3. Step 1 – Business services and data contracts

### 3.1 Goal

This step implements the five services required by the two processes and defines the data conventions shared by the whole system: message formats, identifiers, status cycle, errors and events. The following steps (orchestration in Camunda, ESB routing, Finance adapter, multi-machine deployment) are built on top of these services and contracts.

### 3.2 `Docs/`

The project report from the previous phase and the division of tasks between team members.

### 3.3 `contracts/`

The formal definition of every exchange with the services. It is language-neutral and can be used directly by Mule, Camunda or any other tool.

| File | Role |
|---|---|
| `README.md` | Single reference for the conventions: identifier formats (`CMD-1`, `LIV-1`, `FAC-1`), order status cycle, endpoints and operation names, message fields, error codes, event and configuration variables |
| `order-service.yaml`, `stock-service.yaml`, `shipment-service.yaml`, `invoice-service.yaml`, `payment-service.yaml` | OpenAPI 3.1 description of each service: endpoints, request and response bodies, validation rules and possible errors. They can be imported into Mule or opened in Swagger UI. |
| `finance-adapter.yaml` | The interface the Finance adapter must expose to InvoiceService and PaymentService |
| `livraison-confirmee.json` | JSON Schema of the *LivraisonConfirmee* event, published on the broker when a delivery is confirmed and consumed by Camunda to start invoicing |

These files are generated from the code by `services/export_contracts.py` (see 3.7), so they always match the implementation.

### 3.4 `services/` – the five services

| Service | Port | Role |
|---|---|---|
| **OrderService** | 8001 | Receives and validates merchant orders, manages their status through the unified cycle (`RECUE` → … → `PAYEE`) and exposes order tracking. |
| **StockService** | 8002 | Checks product availability and reserves the products of an order, all or nothing. |
| **ShipmentService** | 8003 | Plans and tracks deliveries; when a delivery is confirmed, it publishes the *LivraisonConfirmee* event. |
| **InvoiceService** | 8004 | Generates the invoice of a delivered order in the legacy accounting application, through the Finance adapter. |
| **PaymentService** | 8005 | Records a merchant's payment in the legacy accounting application, through the Finance adapter. |

`common/` holds the code shared by all services: the message models (single source of the contracts), the common error format and the Finance adapter client. `finance-adapter/` connects the invoice and payment services to the simulated legacy accounting application. See the [Finance guide](services/finance-adapter/README.md) for the accounting commands.

Each service folder follows the same structure:

| File | Role |
|---|---|
| `<name>_service.py` | The service code: its HTTP endpoints and business rules |
| `requirements.txt` | The Python libraries the service needs |
| `Dockerfile` | Builds the service's container image, so it runs identically on any machine |
| `db.sql` | Creates the tables the service owns, the database user allowed to write them, and initial data (Order, Stock and Shipment only; Invoice and Payment store their data in the accounting application) |

### 3.5 `demo_flow.py`

Runs the complete scenario for one test order: creation, stock reservation, delivery planning and confirmation, invoicing and payment, ending with the order in status `PAYEE`. It plays the orchestrator's role and is used to validate the services and to demonstrate the effect of running the processes.

```bash
cd services
python demo_flow.py            # add --errors to also show rejected requests
```

### 3.6 `compose.yaml`

The root Compose file also manages the five business services, the Finance adapter and its SQLite database, RabbitMQ, and the two business databases initialised from their `db.sql` files. To start only the business services and their dependencies, run from the repository root:

```bash
docker compose up -d --build --wait order-service stock-service shipment-service invoice-service payment-service finance-adapter
```

### 3.7 `export_contracts.py`

**Role.** Generates every file in `contracts/` from the services' code: the six OpenAPI descriptions and the JSON Schema of the *LivraisonConfirmee* event.

**Purpose.** The message models (`common/models.py`) and the endpoints are the single source of truth. Writing the contracts by hand would let them drift from the implementation, for example a field renamed in the code but not in the contract, and the drift would only appear at integration time, in the ESB or in Camunda. Generating them guarantees that what the team integrates against is exactly what the services accept and return.

**How it works.** For each service, the script loads its FastAPI application without starting it: no database, broker or network connection is opened. It then exports the API description generated by FastAPI, keeping only the essentials (summaries, operation names, error responses), and writes it as YAML. The event schema is produced directly from the `LivraisonConfirmee` model.

**Workflow.** The script is a development tool. It is not deployed and plays no part at runtime.

1. A message or endpoint changes, for example a new field is added to `LivraisonConfirmee` in `common/models.py`.
2. The developer regenerates the contracts:
   ```bash
   python services/export_contracts.py
   ```
3. The updated files in `contracts/` are committed together with the code change, so the diff shows exactly what changed in the interface.
4. Teammates pull the repository and update their side: the ESB routes re-import the OpenAPI files, and the Camunda message event reads the new event schema.

### 3.8 Temporary components

Some elements exist only so the services can be tested before the rest of the architecture is in place. Each one must be replaced by the component defined in the task division, built by the responsible team member:

| Temporary element | Replaced by | Responsible |
|---|---|---|
| `demo_flow.py` and manual calls: the steps are chained by hand, playing the orchestrator's role | The two processes modelled in BPMN and executed by Camunda, including the *Livraison confirmée* message event | Chedli (BPMN), Iyed (linking the processes to the services) |
| Direct calls to the services' ports | Calls routed through the API Gateway and the two Mule ESBs | Maher |
| RabbitMQ container in `compose.yaml`, default broker configuration | The broker chosen and configured for the event bus | Maher |
| Single-machine `compose.yaml` | Deployment of the services, ESBs, Camunda, broker and databases on separate machines | Yassine |

## 4. Step 2 – Process orchestration (Camunda)

### 4.1 Goal

This step models the two target processes in BPMN and executes them on a real orchestration server, **Camunda 7.24 Run**. Camunda calls the operations of the services in the order of each process, hands the parcel preparation to the warehouse in Tasklist, and reacts to the business events: *Livraison confirmée* starts invoicing, and the accountant's actions in the existing accounting application complete it. Full guide: [`camunda/README.md`](camunda/README.md).

### 4.2 The two processes

| Process | BPMN key | Started by | Ends with the order in status |
|---|---|---|---|
| Order fulfilment and delivery | `traitement-livraison-commande` | The API Gateway, through Camunda's REST API | `LIVREE` |
| Invoicing and payment | `facturation-paiement` | The `LivraisonConfirmee` message | `PAYEE` |

- **Parallel gateway**: in Process 1, the warehouse prepares the parcel while the delivery is planned; the order is marked `EXPEDIEE` once both are done.
- **Message event**: Process 1 waits for `LivraisonConfirmee`; the same message, correlated with the `commandeId` as business key, starts Process 2.
- **Manual task**: *Préparer le colis* (group `entrepot`), completed in Tasklist.
- **Finance keeps its tools**: in Process 2, Camunda waits for `FactureValidee` and `PaiementEnregistre`, sent when the accountant validates the invoice and enters the payment in the existing accounting application (report, section 4.4).

### 4.3 Running it

See [Run the local demo](#run-the-local-demo) for Camunda in direct mode, or [Running everything, in order](#54-running-everything-in-order) to route Camunda through the Mule ESBs.

Cockpit and Tasklist: http://localhost:8080/camunda (`demo` / `demo`).

### 4.4 Integration with the other components

| Component | What it does with Camunda | Responsible |
|---|---|---|
| API Gateway | Starts Process 1 (`POST /engine-rest/process-definition/key/traitement-livraison-commande/start`) | Maher |
| ESB Exécution | Forwards `LivraisonConfirmee` from the broker to Camunda (`POST /engine-rest/message`) | Maher |
| ESBs | Expose the operations called by the processes; Camunda is pointed at them with `ORDER_URL`, `STOCK_URL`… | Maher |
| Finance adapter | Places the invoices in the accounting application; sends `FactureValidee` and `PaiementEnregistre` to Camunda through ESB Commandes & Finance | Saidi |
| PaymentService | Reports the payments entered in the accounting application | Services owner |
| Deployment | Runs Camunda on its own machine and sets the addresses of the other machines | Yassine |

## 5. Step 3 – Middleware (API Gateway and the two ESBs)

### 5.1 Goal

This step builds the middleware the project statement requires: the single external entry point (API Gateway), and the two ESBs that mediate between Camunda and the five services — including the delivery relay from RabbitMQ and the Finance relay from the accounting adapter. Full guides: [`api-gateway/README.md`](api-gateway/README.md), [`esb-execution/README.md`](esb-execution/README.md), [`esb-orders-finance/README.md`](esb-orders-finance/README.md).

### 5.2 The three components

| Component | Technology | Port | Role |
|---|---|---|---|
| API Gateway | Kong Gateway (Docker, DB-less) | `8000` | Single entry point for merchants; starts Process 1 via Camunda, or reads order status directly from ESB Commandes & Finance |
| ESB Exécution | Mule (Anypoint Studio, Mule Server 4.12.2 EE) | `8081` | Mediates Stock/Shipment operations; also relays the *Livraison confirmée* broker event to Camunda |
| ESB Commandes & Finance | Mule (Anypoint Studio, Mule Server 4.12.2 EE) | `8082` | Mediates Order/Invoice/Payment operations and relays Finance events to Camunda |

### 5.3 Prerequisites

- **Anypoint Studio**, for the two Mule projects (bundles the Mule Server 4.12.2 EE runtime by default).
- **JDK 17** (Temurin recommended) — required by that runtime. Older course material assumes JDK 8–12, which no longer applies to this Studio version.
- **Docker** (already required for `services/` and `camunda/`), for the API Gateway.

### 5.4 Running everything, in order

From the repository root, start the services, Camunda with ESB routing, and Kong:

```bash
ESB_EXECUTION_URL=http://host.docker.internal:8081 \
ESB_ORDERS_FINANCE_URL=http://host.docker.internal:8082 \
FINANCE_EVENT_URL=http://host.docker.internal:8082/finance/events \
docker compose --profile gateway up -d --build --wait
```

In Anypoint Studio, open `esb-execution` and `esb-orders-finance` and launch **both together from one Run Configuration**. Starting them separately can stop the first project because they share one embedded Mule runtime. If you have run the Docker-only scenario on the same broker, see the [scenario guide](camunda/SCENARIO.md#prerequisites) about queued demo events before starting Mule.

```bash
uv run --with httpx==0.29.0 python camunda/run_scenario.py --via-gateway --no-forward --no-finance-events --errors
```

When the scenario prints the invoice number and amount, follow the [accounting steps](services/finance-adapter/README.md#rehearse-the-workflow) in a second terminal. The order reaches `PAYEE` after both Finance events pass through Mule.
