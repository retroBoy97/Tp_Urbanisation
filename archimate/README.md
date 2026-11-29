# ArchiMate model (Open Exchange XML)

Owner: Iyed. Final deliverable: one Open Exchange XML with all views (motivation, business, application, data, technology, migration).

| File | Content |
|---|---|
| `LogiSphere_OpenExchange.xml` | Current model, **v3.2**: unified view (drivers, goals, outcomes, principles), application views AS-IS and TO-BE |

Import in Archi: **File > Import > Open Exchange XML Model**. Export a view as an image: open the view, **File > Export > View As Image…**, PNG, scale 200 %, file name without `:` (Windows refuses it).

## Changes in v3 (Part 3)

- Unified view: the 5 sub-goals are Outcomes (Outcome realizes Goal is valid in ArchiMate 3.2; Goal realizes Goal was not).
- TO-BE view (Fig. 6), teacher's notes:
  1. Gateway routes by operation: start an order → Camunda (Process 1); status lookup → Contrat OrderService (`getOrder`), no workflow.
  2. Keep vs build: kept applications in white (business rules stay there), built components in the default colour; legend.
  3. Common data model = exchange format; each data object has an Access (write) link from its master application (CRM → Client, Commande; Application chauffeurs → Livraison; Outil de paie → Chauffeur; Logiciel de comptabilité → Facture).
  4. Dedicated event bus: Bus d'événements (RabbitMQ) and the event Livraison confirmée. ShipmentService publishes, ESB Exécution consumes and forwards to Camunda; the event ends Process 1's wait and starts Process 2. Event path in red.
  5. No ESB-to-ESB relay, no direct P1 → P2 link; Finance events go from the Finance adapter to Camunda.

## Rules for teammates' views

- Start from this file; reuse elements from the model tree instead of creating new ones with the same name.
- Names: OrderService, StockService, ShipmentService, InvoiceService, PaymentService, ESB Exécution, ESB Commandes & Finance, Bus d'événements (RabbitMQ), Livraison confirmée, Camunda (serveur de workflow), API Gateway, CRM, WMS (ancien système de gestion d'entrepôt), Application chauffeurs, Logiciel de comptabilité et facturation (ancien), Outil de paie et de présence (ancien).
- Physical databases (bd_ventes, bd_logistique tables, BD Finance, bd_camunda) belong to the data view and the technology view (Phase D), not to the TO-BE application view.
- Run **Tools > Validate Model** before sending your `.archimate` file to Iyed.
