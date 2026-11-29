"""InvoiceService: generates invoices in the legacy accounting application, through the Finance adapter."""
from common.adapter import call_adapter
from common.models import DemandeFacture, Erreur, FactureGeneree
from common.service import create_app

app = create_app("InvoiceService")


@app.post("/factures", status_code=201, operation_id="generateInvoice",
          responses={502: {"model": Erreur}})
def generate_invoice(demande: DemandeFacture) -> FactureGeneree:
    """Create the invoice of a delivered order.

    Args:
        demande (DemandeFacture): the order ID and the amount to invoice

    Returns:
        FactureGeneree: the invoice number given by the accounting application

    Raises:
        ApiError: 502 ADAPTATEUR_INDISPONIBLE if the Finance adapter cannot be reached
    """
    return call_adapter("/factures", demande, FactureGeneree)
