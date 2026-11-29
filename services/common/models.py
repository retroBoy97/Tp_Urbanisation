"""Shared message models. Specification: contracts/README.md"""
from datetime import datetime
from enum import Enum
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field

ClientId = Annotated[str, Field(pattern=r"^SHOP-\d+$", examples=["SHOP-12"])]
CommandeId = Annotated[str, Field(pattern=r"^CMD-\d+$", examples=["CMD-824"])]
LivraisonId = Annotated[str, Field(pattern=r"^LIV-\d+$", examples=["LIV-412"])]
FactureId = Annotated[str, Field(pattern=r"^FAC-\d+$", examples=["FAC-031"])]
Sku = Annotated[str, Field(pattern=r"^SKU-[A-Z0-9-]+$", examples=["SKU-ECOUTEURS"])]
Montant = Annotated[float, Field(gt=0, examples=[59.90])]


def sans_doublons(articles: list) -> list:
    """Reject a product list where the same SKU appears twice.

    Args:
        articles (list): the products of a message

    Returns:
        list: the same list, unchanged

    Raises:
        ValueError: if a SKU appears more than once
    """
    skus = [a.sku for a in articles]
    if len(skus) != len(set(skus)):
        raise ValueError("un même article apparaît deux fois")
    return articles


class Statut(str, Enum):
    """
    The life cycle of an order, from reception to payment.
    An order can only move forward one step at a time.
    """
    RECUE = "RECUE"
    VALIDEE = "VALIDEE"
    RESERVEE = "RESERVEE"
    PREPAREE = "PREPAREE"
    EXPEDIEE = "EXPEDIEE"
    LIVREE = "LIVREE"
    FACTUREE = "FACTUREE"
    PAYEE = "PAYEE"

    def suivant(self) -> "Statut | None":
        """Give the status that comes right after this one.

        Returns:
            Statut | None: the next status, or None if this is the last one (PAYEE)
        """
        cycle = list(Statut)
        i = cycle.index(self)
        return cycle[i + 1] if i + 1 < len(cycle) else None


class StatutLivraison(str, Enum):
    """
    State of a delivery: planned, then delivered.
    Kept separate from the order's own status.
    """
    PLANIFIEE = "PLANIFIEE"
    LIVREE = "LIVREE"


# --- Order lines ---
class ArticleQuantite(BaseModel):
    """
    A product and a quantity, without price.
    This is all the warehouse cares about.
    """
    sku: Sku
    quantite: int = Field(gt=0)


class Article(ArticleQuantite):
    """
    One line of an order: a product and quantity, plus its unit price.
    The price is needed later to compute the invoice.
    """
    prixUnitaire: Montant


# --- OrderService ---
class CreationCommande(BaseModel):
    """
    What a merchant sends to place a new order.
    """
    clientId: ClientId
    adresse: str = Field(min_length=1)
    articles: Annotated[list[Article], Field(min_length=1), AfterValidator(sans_doublons)]


class Commande(CreationCommande):
    """
    An order as stored by OrderService: the original request
    plus its ID, total amount, current status and last update.
    """
    commandeId: CommandeId
    montantTotal: Montant
    statut: Statut = Field(examples=["VALIDEE"])
    majLe: datetime


class ChangementStatut(BaseModel):
    """
    Request to move an order to its next status.
    """
    statut: Statut


# --- StockService ---
class ResultatVerification(BaseModel):
    """
    Answer to a stock check: available or not,
    and which products are missing.
    """
    disponible: bool
    manquants: list[Sku]


class ReservationStock(BaseModel):
    """
    The products of an order, sent to the warehouse.
    Used both to check availability and to set the products aside.
    """
    commandeId: CommandeId
    articles: Annotated[list[ArticleQuantite], Field(min_length=1), AfterValidator(sans_doublons)]


# --- ShipmentService ---
class PlanificationExpedition(BaseModel):
    """
    Asks to plan the delivery of an order to an address.
    """
    commandeId: CommandeId
    adresse: str = Field(min_length=1)


class Livraison(PlanificationExpedition):
    """
    A delivery as tracked by ShipmentService:
    when it is planned and, once done, when it was delivered.
    """
    livraisonId: LivraisonId
    statut: StatutLivraison
    datePrevue: datetime
    dateLivraison: datetime | None = None


class LivraisonConfirmee(BaseModel):
    """
    Event published when a package is delivered.
    Camunda listens for it to start invoicing.
    """
    type: Literal["LivraisonConfirmee"] = "LivraisonConfirmee"
    commandeId: CommandeId
    livraisonId: LivraisonId
    dateLivraison: datetime


# --- InvoiceService / PaymentService / Finance adapter ---
class DemandeFacture(BaseModel):
    """
    Asks to invoice a delivered order for a given amount.
    """
    commandeId: CommandeId
    montant: Montant


class FactureGeneree(DemandeFacture):
    """
    Confirms the invoice was created in the accounting system,
    with the invoice number it was given.
    """
    type: Literal["FactureGeneree"] = "FactureGeneree"
    factureId: FactureId


class DemandePaiement(BaseModel):
    """
    Records a payment received from a merchant for an invoice.
    """
    commandeId: CommandeId
    factureId: FactureId
    referencePaiement: str = Field(min_length=1, examples=["VIR-2026-0042"])
    montant: Montant


class PaiementEnregistre(DemandePaiement):
    """
    Confirms the payment was saved in the accounting system.
    """
    type: Literal["PaiementEnregistre"] = "PaiementEnregistre"


# --- Errors ---
class Erreur(BaseModel):
    """
    The single error format returned by every service:
    a code machines can test, and a message people can read.
    """
    erreur: Literal["INTROUVABLE", "STOCK_INSUFFISANT", "TRANSITION_INVALIDE",
                    "DONNEES_INVALIDES", "ADAPTATEUR_INDISPONIBLE", "BROKER_INDISPONIBLE",
                    "BASE_INDISPONIBLE"]
    message: str
