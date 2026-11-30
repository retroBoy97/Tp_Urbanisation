# ArchiMate model (Open Exchange XML)

Owner: Iyed. Final deliverable: one Open Exchange XML with all views (motivation, business, application, data, technology, migration).

| File | Content |
|---|---|
| `LogiSphere_OpenExchange.xml` | Shared model with the unified view, AS-IS and TO-BE application views, report figures, and the Phase D deployment view |
| `LogiSphere_Deployment_Phase_D.png` | Phase D view exported from Archi for review and report inclusion |
| `LogiSphere_Collaboration.png` | Figure 12, Vue de collaboration applicative |
| `LogiSphere_Data_View.png` | Figure 13, Vue de gestion des données cible |
| `LogiSphere_Information_Flows.png` | Figure 14, Vue des flux d’information |

Import in Archi: **File > Import > Open Exchange XML Model**. Export a view as an image: open the view, **File > Export > View As Image…**, PNG, scale 200 %, file name without `:` (Windows refuses it).

## Phase D deployment view

Open **Phase D · Déploiement du POC LogiSphere** in the shared model. The view follows the [full integration path](../Docs/STATUS_processes.md#1-what-works-today), with ports from [Compose](../compose.yaml) and the [middleware guide](../README.md#52-the-three-components).

The proposed layout puts Kong, Camunda, the two Mule applications, and RabbitMQ on separate hosts for each of those four roles. Ventes, Logistique, and Finance each have their own proposed host. Each PostgreSQL container shares a host with its clients. Confirm these placements with the deployment owner before using the diagram as a record of the running system. The [Azure staging setup](../README.md#azure-staging) uses a single VM and a Caddy HTTPS entry point.

The POC uses the in-memory Finance adapter. The accounting application and `BD Finance` belong to the target integration. For the team handoff, save the imported model as an `.archimate` file and share it with Iyed.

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
