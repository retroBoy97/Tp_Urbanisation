# Legacy accounting and Finance adapter

The adapter on port 8090 implements [the existing Finance contract](../../contracts/finance-adapter.yaml) for InvoiceService and PaymentService. It sends each operation to a separate accounting process through a JSON exchange file. The accounting process owns the invoices, payments, and event outbox in SQLite. Compose stores the database in the `finance-data` volume.

## Rehearse the workflow

1. Start the local stack with `docker compose up -d --build --wait`.
2. Run `uv run --with httpx==0.29.0 python camunda/run_scenario.py --no-finance-events`.
3. When the script displays the invoice number and amount, use a second terminal. Substitute those values for the example below.

```bash
docker compose exec finance-adapter python legacy_accounting.py list
docker compose exec finance-adapter python legacy_accounting.py validate FAC-1
docker compose exec finance-adapter python legacy_accounting.py pay FAC-1 VIR-001 215.30
```

The accounting app records the validation and payment and writes their events in the same database transactions. The adapter sends them in order per order number and retries unsuccessful deliveries. The order should advance through `FACTUREE` to `PAYEE`. A duplicate invoice request returns the original invoice. A repeated payment with the same reference returns the existing confirmation.

Local Compose configures `FINANCE_EVENT_URL` to the direct Camunda message endpoint. For the integrated deployment, set `FINANCE_EVENT_URL=http://host.docker.internal:8082/finance/events` and follow the [middleware startup guide](../../README.md#54-running-everything-in-order). Both use Camunda's message request with the order number as `businessKey`. The `FINANCE_ORDER_URL` lookup lets the adapter confirm an earlier delivery when Camunda rejects a retry after the order already advanced.
