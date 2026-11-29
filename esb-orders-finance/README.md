# ESB Commandes & Finance

Mediates between Camunda and the Ventes/Finance domain. Exposes the contracts of:
- **OrderService** (`validateOrder`, `updateOrderStatus`) — see `contracts/order-service.yaml`
- **InvoiceService** (`generateInvoice`) — see `contracts/invoice-service.yaml`
- **PaymentService** (`recordPayment`) — see `contracts/payment-service.yaml`

Never calls ESB Exécution directly — only Camunda talks to both ESBs.

Status: not yet built. Will be a Mule / Anypoint Studio project (Mule Server 4.4.0), built by hand rather than imported from a spec, since the current Anypoint Studio does not support importing the project's OpenAPI 3.1 contracts.

Responsible: Maher
