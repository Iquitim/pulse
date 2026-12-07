"""Persist delivery attempts before sending to avoid duplicate calendar posts."""

import logging

from sqlalchemy.exc import IntegrityError

from app import database
from app.models.content import EditorialDelivery
from app.social.base import PublishRejected

logger = logging.getLogger(__name__)

AMBIGUOUS = frozenset({"sending", "uncertain"})


def deliveries_for(db, item):
    return db.query(EditorialDelivery).filter_by(item_id=item.id).order_by(EditorialDelivery.id).all()


def legacy_partial(item):
    """Older versions saved only one successful history ID, not every destination."""
    return item.post_history is not None and item.post_history.status == "success"


def _ensure_deliveries(db, item, accounts, content, quality_score):
    deliveries = deliveries_for(db, item)
    if deliveries:
        return deliveries
    for account in accounts:
        db.add(EditorialDelivery(
            item_id=item.id, account_id=account.id, account_created_at=account.created_at,
            state="pending", content=content, quality_score=quality_score,
        ))
    try:
        db.commit()
    except IntegrityError:
        # Another scheduler can only insert the same set for this item once.
        db.rollback()
        if not deliveries_for(db, item):
            raise
    return deliveries_for(db, item)


def _claim(db, delivery_id):
    count = db.query(EditorialDelivery).filter(
        EditorialDelivery.id == delivery_id, EditorialDelivery.state.in_(("pending", "failed")),
    ).update({EditorialDelivery.state: "sending"}, synchronize_session=False)
    db.commit()
    return count == 1


def _attempt(db, item, delivery, tone, media_path, get_client):
    if not _claim(db, delivery.id):
        return
    account = db.query(database.SocialAccount).filter_by(
        id=delivery.account_id, user_id=item.user_id, platform=item.channel, is_connected=True,
        created_at=delivery.account_created_at,
    ).first()
    if account is None:
        delivery.state = "failed"
        db.commit()
        return
    try:
        client = get_client(account.platform, account.encrypted_credentials)
        if item.media_id and not client.supports_media:
            raise PublishRejected("Esta conta não aceita a imagem anexada.")
    except Exception:
        # No call to publish has happened yet.
        delivery.state = "failed"
        db.commit()
        logger.warning("Não foi possível preparar a conta %s para o item %s.", account.id, item.id)
        return

    try:
        if item.media_id:
            result = client.publish_with_media(delivery.content, media_path, item.media.mime_type)
        else:
            result = client.publish(delivery.content)
        if not result.get("uri") and not result.get("cid"):
            raise RuntimeError("O provedor não retornou um identificador da publicação.")
    except PublishRejected:
        delivery.state = "failed"
        db.commit()
        logger.warning("Publicação recusada no item %s, conta %s.", item.id, account.id)
        return
    except Exception:
        # Timeout, unrecognized response, etc. can happen after acceptance.
        delivery.state = "uncertain"
        db.commit()
        logger.warning("Publicação sem confirmação no item %s, conta %s.", item.id, account.id)
        return

    post = database.PostHistory(
        user_id=item.user_id, social_account_id=account.id, media_id=item.media_id,
        status="success", theme=item.theme, tone=tone, content=delivery.content,
        uri=result.get("uri"), cid=result.get("cid"), quality_score=delivery.quality_score,
    )
    db.add(post)
    db.flush()
    item.post_history_id = post.id
    delivery.state = "sent"
    db.commit()
    database.save_post_to_markdown(delivery.content, item.theme, tone, user_id=item.user_id, network=account.platform)
    database.log_activity(db, item.user_id, "post_published", f"Post publicado a partir do calendário. Item {item.id}.")


def publish_calendar_item(db, item, accounts, content, tone, quality_score, media_path, get_client):
    deliveries = _ensure_deliveries(db, item, accounts, content, quality_score)
    for delivery in deliveries:
        if delivery.state in {"pending", "failed"}:
            _attempt(db, item, delivery, tone, media_path, get_client)

    states = [delivery.state for delivery in deliveries_for(db, item)]
    if states and all(state == "sent" for state in states):
        item.status = "publicado"
        item.failure_reason = None
        return
    item.status = "falhou"
    if any(state in AMBIGUOUS for state in states):
        item.failure_reason = (
            "O resultado de pelo menos um envio não foi confirmado. Confira na rede; "
            "o Pulse não vai reenviar para essas contas sem confirmação."
        )
    elif "sent" in states:
        item.failure_reason = "Publicado em parte das contas. Ao reagendar, só as contas restantes serão tentadas."
    else:
        item.failure_reason = "Nenhuma conta confirmou publicação. Verifique a conexão das contas e reagende."
