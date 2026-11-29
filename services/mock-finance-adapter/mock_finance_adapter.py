"""Stand-in for the Finance adapter, for testing until the real one is ready.

Implements the same contract (contracts/finance-adapter.yaml) and keeps data in memory.
"""
from common.models import DemandeFacture, DemandePaiement, FactureGeneree, PaiementEnregistre
from common.service import ApiError, create_app, error_doc

app = create_app("Finance adapter (mock)")
factures: dict[str, FactureGeneree] = {}


@app.post("/factures", status_code=201, operation_id="generateInvoice")
def create_invoice(demande: DemandeFacture) -> FactureGeneree:
    """Create an invoice, or return the existing one if this order was already invoiced.

    Args:
        demande (DemandeFacture): the order ID and the amount

    Returns:
        FactureGeneree: the invoice with its generated number
    """
    for f in factures.values():
        if f.commandeId == demande.commandeId:
            return f
    facture = FactureGeneree(factureId=f"FAC-{len(factures) + 1}", **demande.model_dump())
    factures[facture.factureId] = facture
    return facture


@app.post("/paiements", status_code=201, operation_id="recordPayment", responses={404: error_doc("INTROUVABLE", "Facture FAC-99 inconnue")})
def save_payment(demande: DemandePaiement) -> PaiementEnregistre:
    """Save a payment if it fully settles a known invoice.

    Args:
        demande (DemandePaiement): the order, invoice, payment reference and amount

    Returns:
        PaiementEnregistre: confirmation of the saved payment

    Raises:
        ApiError: 404 INTROUVABLE if the invoice is unknown
        ApiError: 422 DONNEES_INVALIDES if the amount differs from the invoice amount
    """
    facture = factures.get(demande.factureId)
    if facture is None:
        raise ApiError(404, "INTROUVABLE", f"Facture {demande.factureId} inconnue")
    if demande.montant != facture.montant:
        raise ApiError(422, "DONNEES_INVALIDES",
                       f"Montant {demande.montant} différent de la facture ({facture.montant})")
    return PaiementEnregistre(**demande.model_dump())
