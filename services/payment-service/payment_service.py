"""PaymentService: records payments in the legacy accounting application, through the Finance adapter."""
from common.adapter import call_adapter
from common.models import DemandePaiement, PaiementEnregistre
from common.service import create_app, error_doc

app = create_app("PaymentService")


@app.post("/paiements", status_code=201, operation_id="recordPayment",
          responses={404: error_doc("INTROUVABLE", "Facture FAC-99 inconnue"),
                     502: error_doc("ADAPTATEUR_INDISPONIBLE", "Adaptateur Finance injoignable")})
def record_payment(demande: DemandePaiement) -> PaiementEnregistre:
    """Record a merchant's payment for an invoice.

    Args:
        demande (DemandePaiement): the order, invoice, payment reference and amount

    Returns:
        PaiementEnregistre: confirmation that the payment was saved

    Raises:
        ApiError: 404 INTROUVABLE if the invoice is unknown to the accounting application
        ApiError: 422 DONNEES_INVALIDES if the amount does not settle the invoice
        ApiError: 502 ADAPTATEUR_INDISPONIBLE if the Finance adapter cannot be reached
    """
    return call_adapter("/paiements", demande, PaiementEnregistre)
