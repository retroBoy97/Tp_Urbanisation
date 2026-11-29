# ESB Exécution

Mediates between Camunda and the Logistics domain. Exposes the contracts of:
- **StockService** (`checkStock`, `reserveItems`) — see `contracts/stock-service.yaml`
- **ShipmentService** (`scheduleShipment`, `trackDelivery`, `confirmDelivery`) — see `contracts/shipment-service.yaml`

Also owns the broker side of the *Livraison confirmée* event: reads the `livraison.confirmee` queue (see `contracts/README.md` → *Event: LivraisonConfirmee*) and forwards it to Camunda as a BPMN message event (proposed message name: `LivraisonConfirmee`, correlation key: `commandeId`, to confirm with Chedli).

Never calls ESB Commandes & Finance directly — only Camunda talks to both ESBs.

Status: not yet built. Will be a Mule / Anypoint Studio project (Mule Server 4.4.0), built by hand rather than imported from a spec, since the current Anypoint Studio does not support importing the project's OpenAPI 3.1 contracts.

Responsible: Maher
