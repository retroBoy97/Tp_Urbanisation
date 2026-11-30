# Services – Usage guide

How to run, call, configure and deploy the five business services. For the role of each service, see the [project README](../README.md); for message fields, identifiers and error codes, see [`contracts/README.md`](../contracts/README.md).

## Requirements

- **Docker** with the Compose plugin
  - Windows / macOS: Docker Desktop
  - Linux: Docker Engine, then allow your user to run it (once, followed by a reboot):
    ```bash
    sudo usermod -aG docker $USER
    ```
- Check the installation:
  ```bash
  docker run --rm hello-world
  ```

## Run

Run Compose commands from the repository root.

| Action | Command |
|---|---|
| Start the Docker-only stack, including Camunda | `docker compose up -d --build --wait` |
| Start one service (and its database) | `docker compose up -d stock-service` |
| Status of the containers | `docker compose ps` |
| Follow the logs | `docker compose logs -f order-service shipment-service` |
| Stop | `docker compose down` |
| Reset service data and Camunda history | `docker compose --profile gateway down -v`, then rerun the startup command |

On first start, the databases are created from the `db.sql` files with their initial data: merchants `SHOP-12` and `SHOP-7`, and five products in stock (`SKU-ECRAN-27` is out of stock).

## End-to-end scenario

`demo_flow.py` runs one order through both processes, from creation to `PAYEE`, and prints each step. It needs Python 3.12 with `httpx` and `pika` (`pip install httpx==0.29.0 pika==1.5.0`).

```bash
python demo_flow.py            # nominal scenario
python demo_flow.py --errors   # also shows rejected requests (unknown merchant, out of stock, skipped status, unknown order)
```

Service addresses default to `localhost` and can be changed with `ORDER_URL`, `STOCK_URL`, `SHIPMENT_URL`, `INVOICE_URL`, `PAYMENT_URL` and `RABBITMQ_URL`. The script exits with code `0` if every step succeeded and `1` otherwise.

## Endpoints

Each service exposes an interactive documentation page (Swagger UI) where every operation can be tested from the browser.

| Service | Port | Documentation | Operations |
|---|---|---|---|
| OrderService | 8001 | http://localhost:8001/docs | validateOrder, updateOrderStatus, getOrder |
| StockService | 8002 | http://localhost:8002/docs | checkStock, reserveItems |
| ShipmentService | 8003 | http://localhost:8003/docs | scheduleShipment, trackDelivery, confirmDelivery |
| InvoiceService | 8004 | http://localhost:8004/docs | generateInvoice |
| PaymentService | 8005 | http://localhost:8005/docs | recordPayment |
| Finance adapter | 8090 | http://localhost:8090/docs | generateInvoice, recordPayment |
| RabbitMQ | 5672 / 15672 | http://localhost:15672 (`guest` / `guest`) | Broker / management dashboard |

Every service also answers `GET /health` with `{"status": "ok"}`.

## Process call order

The services never call each other: the orchestrator chains them. After each business step, it moves the order to the next status with `updateOrderStatus` (`PATCH /commandes/{commandeId}/statut`).

**Process 1 – Order fulfilment and delivery**

| # | Call | Service | Then set status |
|---|---|---|---|
| 1 | `validateOrder` `POST /commandes` | Order | *(returned as `VALIDEE`)* |
| 2 | `checkStock` `POST /stock/verification` | Stock | – |
| 3 | `reserveItems` `POST /stock/reservations` | Stock | `RESERVEE` |
| 4 | Parcel prepared by the warehouse (manual task) | – | `PREPAREE` |
| 5 | `scheduleShipment` `POST /livraisons` | Shipment | `EXPEDIEE` |
| 6 | `confirmDelivery` `POST /livraisons/{livraisonId}/confirmation`, called when the driver delivers | Shipment | – |
| 7 | **Event** `LivraisonConfirmee` received on the broker | – | `LIVREE` |

**Process 2 – Invoicing and payment** (started by the `LivraisonConfirmee` event)

| # | Call | Service | Then set status |
|---|---|---|---|
| 1 | `generateInvoice` `POST /factures` with the order's `montantTotal` | Invoice | `FACTUREE` |
| 2 | Payment received from the merchant | – | – |
| 3 | `recordPayment` `POST /paiements` with the `factureId` returned in step 1 | Payment | `PAYEE` |

Notes:
- `getOrder` (`GET /commandes/{commandeId}`) returns the current status at any time; it is the tracking operation exposed to merchants.
- `reserveItems`, `scheduleShipment` and `confirmDelivery` can be retried safely: a repeated call returns the existing result without side effects.
- A `409 TRANSITION_INVALIDE` means a status was skipped; statuses must follow the cycle in order.

## Event and broker

When a delivery is confirmed, ShipmentService publishes the `LivraisonConfirmee` event:

| Property | Value |
|---|---|
| Exchange | `logisphere.events` (topic, durable) |
| Routing key | `livraison.confirmee` |
| Queue | `livraison.confirmee` (durable; created by ShipmentService, keeps messages until they are consumed) |
| Payload | `{"type": "LivraisonConfirmee", "commandeId": "CMD-1", "livraisonId": "LIV-1", "dateLivraison": "..."}` |
| Schema | [`contracts/livraison-confirmee.json`](../contracts/livraison-confirmee.json) |

ESB Exécution reads the `livraison.confirmee` queue, correlates each message with its process instance using `commandeId`, and forwards it to Camunda as a message event. Waiting messages can be inspected in the RabbitMQ dashboard (**Queues** → `livraison.confirmee` → **Get messages**). If the broker is unreachable, `confirmDelivery` returns `502 BROKER_INDISPONIBLE`, the delivery stays `PLANIFIEE`, and the call can be retried.

## Configuration

Services are configured through environment variables set in the root `compose.yaml`:

| Variable | Services | Default value in `compose.yaml` |
|---|---|---|
| `DATABASE_URL` | Order | `postgresql://order_user:order_pwd@pg-ventes:5432/bd_ventes` |
| | Stock | `postgresql://stock_user:stock_pwd@pg-logistique:5432/bd_logistique` |
| | Shipment | `postgresql://shipment_user:shipment_pwd@pg-logistique:5432/bd_logistique` |
| `RABBITMQ_URL` | Shipment | `amqp://guest:guest@rabbitmq:5672/` |
| `FINANCE_ADAPTER_URL` | Invoice, Payment | `http://finance-adapter:8090` |

**Deploying on several machines.** Each machine starts only its own services with `docker compose up -d <service>…`, and the variables that point to another machine are set to that machine's address (for example its Tailscale name). Each database runs on the same machine as the services that use it, so only the services' ports and the broker port need to be reachable from other machines. Example for a machine running ShipmentService while the broker runs elsewhere:

```yaml
RABBITMQ_URL: amqp://guest:guest@broker-machine:5672/
```

**Finance adapter.** Compose connects InvoiceService and PaymentService to the file-based adapter. See the [Finance guide](finance-adapter/README.md) for the database, accounting commands, and event routing. Set `FINANCE_ADAPTER_URL` on both services if the adapter runs on another machine.

## Databases

| Container | Database | Tables | Written by | Database user |
|---|---|---|---|---|
| `pg-ventes` | `bd_ventes` | `clients`, `commandes`, `lignes_commande` | OrderService | `order_user` / `order_pwd` |
| `pg-logistique` | `bd_logistique` | `stock`, `reservations` | StockService | `stock_user` / `stock_pwd` |
| | | `tournees` | ShipmentService | `shipment_user` / `shipment_pwd` |

Each service's database user can only write its own tables. The passwords are for demonstration only.

To inspect the data:

```bash
docker compose exec pg-ventes psql -U order_user -d bd_ventes -c "SELECT * FROM commandes;"
docker compose exec pg-logistique psql -U admin -d bd_logistique -c "SELECT * FROM stock;"
```

## Running a service without Docker

For debugging or modifying a service locally, with Python 3.12:

```bash
cd services
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r order-service/requirements.txt
export PYTHONPATH=.                                     # makes the shared common/ package importable
export DATABASE_URL=postgresql://order_user:order_pwd@localhost:5432/bd_ventes
uvicorn --app-dir order-service order_service:app --port 8001 --reload
```

The service needs a reachable PostgreSQL database initialised with its `db.sql`. InvoiceService and PaymentService reach the accounting database through the Finance adapter.
