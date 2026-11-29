"""ShipmentService: plans, tracks and confirms deliveries. Owns the tournees table of BD Logistique."""
import os

import pika
from psycopg.rows import namedtuple_row
from psycopg_pool import ConnectionPool

from common.models import Erreur, Livraison, LivraisonConfirmee, PlanificationExpedition
from common.service import ApiError, create_app

app = create_app("ShipmentService")
pool = ConnectionPool(os.environ["DATABASE_URL"], kwargs={"row_factory": namedtuple_row})
RABBITMQ_URL = os.environ.get("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
EXCHANGE, ROUTING_KEY = "logisphere.events", "livraison.confirmee"

NOT_FOUND = {404: {"model": Erreur}}
COLUMNS = "livraison_id, commande_id, adresse, statut, date_prevue, date_livraison"


def to_livraison(row) -> Livraison:
    """Build a Livraison message from a tournees row.

    Args:
        row (Row): a row selected with COLUMNS

    Returns:
        Livraison: the delivery as described in the contract
    """
    return Livraison(livraisonId=row.livraison_id, commandeId=row.commande_id, adresse=row.adresse,
                     statut=row.statut, datePrevue=row.date_prevue, dateLivraison=row.date_livraison)


def publish(event: LivraisonConfirmee) -> None:
    """Publish an event on RabbitMQ and wait for the broker to confirm it.

    The durable queue "livraison.confirmee" keeps events until a consumer (Camunda) reads them.

    Args:
        event (LivraisonConfirmee): the event to publish

    Raises:
        ApiError: 502 BROKER_INDISPONIBLE if RabbitMQ is unreachable or refuses the message
    """
    try:
        with pika.BlockingConnection(pika.URLParameters(RABBITMQ_URL)) as conn:
            ch = conn.channel()
            ch.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
            ch.queue_declare(ROUTING_KEY, durable=True)
            ch.queue_bind(ROUTING_KEY, EXCHANGE, routing_key=ROUTING_KEY)
            ch.confirm_delivery()
            ch.basic_publish(EXCHANGE, ROUTING_KEY, event.model_dump_json(), mandatory=True,
                             properties=pika.BasicProperties(content_type="application/json", delivery_mode=2))
    except (pika.exceptions.AMQPError, OSError) as e:
        raise ApiError(502, "BROKER_INDISPONIBLE", f"RabbitMQ indisponible : {e!r}")


@app.post("/livraisons", status_code=201, operation_id="scheduleShipment")
def schedule_shipment(demande: PlanificationExpedition) -> Livraison:
    """Plan the delivery of an order for the next day.

    Calling it again for an already planned order returns the existing delivery.

    Args:
        demande (PlanificationExpedition): the order ID and delivery address

    Returns:
        Livraison: the planned delivery with its generated ID
    """
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO tournees (commande_id, adresse, date_prevue) "
            "VALUES (%s, %s, now() + interval '1 day') ON CONFLICT (commande_id) DO NOTHING",
            (demande.commandeId, demande.adresse),
        )
        row = conn.execute(f"SELECT {COLUMNS} FROM tournees WHERE commande_id = %s",
                           (demande.commandeId,)).fetchone()
    return to_livraison(row)


@app.get("/livraisons/{livraison_id}", operation_id="trackDelivery", responses=NOT_FOUND)
def track_delivery(livraison_id: str) -> Livraison:
    """Return a delivery and its current state.

    Args:
        livraison_id (str): delivery ID, e.g. "LIV-1"

    Returns:
        Livraison: the delivery

    Raises:
        ApiError: 404 INTROUVABLE if the delivery does not exist
    """
    with pool.connection() as conn:
        row = conn.execute(f"SELECT {COLUMNS} FROM tournees WHERE livraison_id = %s",
                           (livraison_id,)).fetchone()
    if row is None:
        raise ApiError(404, "INTROUVABLE", f"Livraison {livraison_id} inconnue")
    return to_livraison(row)


@app.post("/livraisons/{livraison_id}/confirmation", operation_id="confirmDelivery",
          responses={**NOT_FOUND, 502: {"model": Erreur}})
def confirm_delivery(livraison_id: str) -> LivraisonConfirmee:
    """Mark a delivery as delivered and publish the LivraisonConfirmee event.

    The event is published before the change is saved: if RabbitMQ is down, nothing is saved
    and the call can simply be retried. Confirming an already delivered package publishes nothing.

    Args:
        livraison_id (str): delivery ID, e.g. "LIV-1"

    Returns:
        LivraisonConfirmee: the event that was published

    Raises:
        ApiError: 404 INTROUVABLE if the delivery does not exist
        ApiError: 502 BROKER_INDISPONIBLE if the event could not be published
    """
    with pool.connection() as conn:
        row = conn.execute(f"SELECT {COLUMNS} FROM tournees WHERE livraison_id = %s FOR UPDATE",
                           (livraison_id,)).fetchone()
        if row is None:
            raise ApiError(404, "INTROUVABLE", f"Livraison {livraison_id} inconnue")
        if row.statut == "LIVREE":
            return LivraisonConfirmee(commandeId=row.commande_id, livraisonId=livraison_id,
                                      dateLivraison=row.date_livraison)
        date = conn.execute(
            "UPDATE tournees SET statut = 'LIVREE', date_livraison = now() "
            "WHERE livraison_id = %s RETURNING date_livraison",
            (livraison_id,),
        ).fetchone().date_livraison
        event = LivraisonConfirmee(commandeId=row.commande_id, livraisonId=livraison_id, dateLivraison=date)
        publish(event)
    return event
