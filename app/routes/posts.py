import os
import random
import logging
import json
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from atproto import Client

from app import database
from app import agent
from app import editorial_delivery, errors, paths
from app import security
from app.database import (
    get_db,
    User,
    SocialAccount,
    PostHistory,
    AgentConfig,
    EditorialItem,
    MediaAsset,
    check_daily_post_limit,
)
from app.social import capabilities
from app.social.registry import get_social_network_client
from app.routes.dependencies import get_current_user
from app.routes.schemas import DraftRequest, PostDraftRequest, PostNowRequest

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Postagens e Qualidade"])


@router.get(
    "/api/history",
    summary="Obter Histórico de Postagens",
    description="Retorna os últimos 100 posts gerados e publicados com status, engajamento e métricas de qualidade.",
)
async def get_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    history_entries = (
        db.query(PostHistory)
        .filter(PostHistory.user_id == current_user.id)
        .order_by(PostHistory.timestamp.desc())
        .limit(100)
        .all()
    )

    res = []
    for h in history_entries:
        res.append(
            {
                "id": h.id,
                "timestamp": h.timestamp.isoformat(),
                "status": h.status,
                "theme": h.theme,
                "tone": h.tone,
                "content": h.content,
                "uri": h.uri,
                "cid": h.cid,
                "likes": h.likes,
                "reposts": h.reposts,
                "replies": h.replies,
                "error": h.error_message,
                "quality_score": h.quality_score,
            }
        )
    return res


@router.post("/api/generate-draft")
async def generate_draft(
    req: DraftRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    config_data = db.query(AgentConfig).filter(AgentConfig.user_id == current_user.id).first()

    themes = []
    if config_data and config_data.themes_csv:
        themes = [t.strip() for t in config_data.themes_csv.split(",") if t.strip()]

    theme = req.theme or (random.choice(themes) if themes else "Geral")
    tone = req.tone or (config_data.tone if config_data else "informativo")
    sys_prompt = req.system_prompt or (config_data.system_prompt if config_data else "")

    try:
        draft_channel = (config_data.channel if config_data else None) or "bluesky"
        content = agent.generate_post_content(
            theme,
            tone,
            sys_prompt,
            idea_text=req.idea_text,
            config_data=config_data,
            max_chars=capabilities.max_chars(draft_channel),
        )
    except Exception as e:
        logger.error(f"Erro ao gerar rascunho para usuário {current_user.id}: {e}")
        # SPEC-06: falha de LLM é fluxo esperado — 503 estruturado, nunca 500 nu.
        raise errors.llm_error(e)

    return {"status": "success", "theme": theme, "content": content}


@router.post("/api/post-draft")
async def post_draft(
    req: PostDraftRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if not req.content or len(req.content.strip()) == 0:
        raise errors.empty_content()
    calendar_item = None
    if req.calendar_item_id:
        calendar_item = db.query(EditorialItem).filter_by(id=req.calendar_item_id, user_id=current_user.id).first()
        if not calendar_item:
            raise HTTPException(status_code=404, detail="Item do calendário não encontrado.")
    elif req.draft_id:
        calendar_item = db.query(EditorialItem).filter_by(
            post_history_id=req.draft_id, user_id=current_user.id,
        ).first()
    if calendar_item and (
        calendar_item.status == "publicado" or editorial_delivery.legacy_partial(calendar_item)
        or editorial_delivery.deliveries_for(db, calendar_item)
    ):
        raise HTTPException(status_code=409, detail="Já houve um envio neste item. Revise o histórico do calendário.")

    target_channel = req.channel or (calendar_item.channel if calendar_item else None)
    channel = target_channel or "bluesky"
    char_limit = capabilities.max_chars(channel)
    if len(req.content) > char_limit:
        raise errors.text_too_long(len(req.content), char_limit, capabilities.network_label(channel))

    media_asset = None
    media_path = None
    draft = db.query(PostHistory).filter_by(id=req.draft_id, user_id=current_user.id, status="draft").first() if req.draft_id else None
    media_id = None if req.text_only else (
        req.media_id or (calendar_item.media_id if calendar_item else None) or (draft.media_id if draft else None)
    )
    if media_id:
        media_asset = (
            db.query(MediaAsset)
            .filter(
                MediaAsset.id == media_id,
                MediaAsset.user_id == current_user.id,
            )
            .first()
        )
        if not media_asset:
            raise errors.media_not_found()
        media_path = paths.storage_path(media_asset.storage_path)
        # SPEC-03: mídia numa rede que não a suporta — nunca descartar em
        # silêncio; devolver 409 para o frontend apresentar a escolha.
        if not capabilities.supports_media(channel):
            label = capabilities.network_label(channel)
            raise HTTPException(
                status_code=409,
                detail={
                    "message": f"O {label} não publica imagens pelo Pulse ainda — publique só o texto ou escolha outra rede.",
                    "code": "media_not_supported",
                    "network": label,
                    "action": "publish_text_only",
                },
            )
        if not media_asset.mime_type.startswith("image/"):
            raise HTTPException(status_code=409, detail="O Pulse ainda não publica vídeos. Anexe uma imagem.")
        if not os.path.isfile(media_path):
            raise errors.media_not_found()

    if not check_daily_post_limit(db, current_user.id):
        # SPEC-06: limite diário é fluxo esperado — 400 estruturado.
        raise errors.api_error(
            400,
            errors.CODE_DAILY_LIMIT,
            "Você já atingiu o limite diário de publicações do seu plano.",
            "O próximo post fica agendado para amanhã — ou faça upgrade do plano.",
        )

    social_accounts_query = db.query(SocialAccount).filter(
        SocialAccount.user_id == current_user.id, SocialAccount.is_connected
    )
    if target_channel:
        social_accounts_query = social_accounts_query.filter(SocialAccount.platform == target_channel)
    social_accounts = social_accounts_query.all()

    if not social_accounts:
        raise errors.no_social_account()

    config_data = db.query(AgentConfig).filter(AgentConfig.user_id == current_user.id).first()
    tone = config_data.tone if config_data else "informativo"

    publish_errors = []
    successes = 0
    first_uri = None
    latest_post = None

    for account in social_accounts:
        try:
            client = get_social_network_client(account.platform, account.encrypted_credentials)
            if media_asset:
                if not client.supports_media:
                    raise ValueError("Esta conta não aceita a imagem anexada.")
                resp = client.publish_with_media(req.content, media_path, media_asset.mime_type)
            else:
                resp = client.publish(req.content)
            latest_post = database.log_successful_post(
                db,
                current_user.id,
                req.content,
                req.theme,
                tone,
                uri=resp.get("uri"),
                cid=resp.get("cid"),
                social_account_id=account.id,
                media_id=media_id,
            )
            successes += 1
            if first_uri is None:
                first_uri = resp.get("uri")
        except Exception as e:
            logger.error(f"Erro ao publicar no {account.platform}: {e}")
            publish_errors.append(f"{account.platform}: {str(e)}")
            database.log_failed_post(
                db, current_user.id, f"Falha ao publicar no {account.platform}: {str(e)}", req.theme, tone
            )

    if successes == 0:
        # SPEC-06: falha de publicação é fluxo esperado — o post vira
        # rascunho (nada se perde) e a resposta é estruturada, nunca 500 nu.
        database.log_draft_post(db, current_user.id, req.content, req.theme, tone)
        raise errors.publish_error(capabilities.network_label(channel), publish_errors)

    if calendar_item and latest_post:
        calendar_item.status = "publicado"
        calendar_item.post_history_id = latest_post.id
        db.commit()

    if req.draft_id:
        db.query(PostHistory).filter(PostHistory.id == req.draft_id, PostHistory.user_id == current_user.id).delete()
        db.commit()

    return {
        "status": "partial" if publish_errors else "success", "content": req.content, "theme": req.theme, "uri": first_uri,
        "failed_accounts": len(publish_errors),
    }


@router.post("/api/post-now")
async def post_now(
    req: Optional[PostNowRequest] = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if not check_daily_post_limit(db, current_user.id):
        # SPEC-06: limite diário é fluxo esperado — 400 estruturado.
        raise errors.api_error(
            400,
            errors.CODE_DAILY_LIMIT,
            "Você já atingiu o limite diário de publicações do seu plano.",
            "O próximo post fica agendado para amanhã — ou faça upgrade do plano.",
        )

    config_data = db.query(AgentConfig).filter(AgentConfig.user_id == current_user.id).first()
    themes = []
    if config_data and config_data.themes_csv:
        themes = [t.strip() for t in config_data.themes_csv.split(",") if t.strip()]

    tone = config_data.tone if config_data else "informativo"
    system_prompt = config_data.system_prompt if config_data else ""

    theme = None
    if req and req.theme:
        theme = req.theme

    if not theme or theme == "random":
        if not themes:
            raise errors.no_theme()
        theme = random.choice(themes)

    social_accounts_query = db.query(SocialAccount).filter(
        SocialAccount.user_id == current_user.id, SocialAccount.is_connected
    )
    if req and req.channel:
        social_accounts_query = social_accounts_query.filter(SocialAccount.platform == req.channel)
    social_accounts = social_accounts_query.all()

    if not social_accounts:
        raise errors.no_social_account()

    post_channel = (
        (req.channel if req and req.channel else None) or (config_data.channel if config_data else None) or "bluesky"
    )
    try:
        content = agent.generate_post_content(
            theme,
            tone,
            system_prompt,
            config_data=config_data,
            max_chars=capabilities.max_chars(post_channel),
        )
        logger.info(f"Conteúdo gerado para postagem imediata: '{content}'")

        quality_score = None
        try:
            analysis = agent.analyze_post_quality(content, tone, config_data=config_data)
            quality_score = analysis.get("score_geral")
        except Exception as qa_err:
            logger.error(f"Erro ao avaliar qualidade do post imediato: {qa_err}")

        successes = 0
        publish_errors = []
        for account in social_accounts:
            try:
                client = get_social_network_client(account.platform, account.encrypted_credentials)
                resp = client.publish(content)
                database.log_successful_post(
                    db,
                    current_user.id,
                    content,
                    theme,
                    tone,
                    uri=resp.get("uri"),
                    cid=resp.get("cid"),
                    social_account_id=account.id,
                    quality_score=quality_score,
                )
                successes += 1
            except Exception as inner_err:
                publish_errors.append(f"{account.platform}: {str(inner_err)}")
                database.log_failed_post(
                    db, current_user.id, f"Falha no {account.platform}: {str(inner_err)}", theme, tone
                )

        if successes == 0:
            # SPEC-06: falha de publicação é fluxo esperado — o post vira
            # rascunho (nada se perde) e a resposta é estruturada, nunca 500 nu.
            database.log_draft_post(db, current_user.id, content, theme, tone)
            raise errors.publish_error(capabilities.network_label(post_channel), publish_errors)

        if req and req.calendar_item_id:
            item = (
                db.query(EditorialItem)
                .filter(EditorialItem.id == req.calendar_item_id, EditorialItem.user_id == current_user.id)
                .first()
            )
            if item:
                latest_post = (
                    db.query(PostHistory)
                    .filter(PostHistory.user_id == current_user.id)
                    .order_by(PostHistory.id.desc())
                    .first()
                )
                if latest_post:
                    item.status = "publicado"
                    item.post_history_id = latest_post.id
                    db.commit()

        return {"status": "success", "theme": theme, "content": content}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erro em publicação manual para {current_user.id}: {e}")
        # SPEC-06: falha de geração (LLM) é fluxo esperado — 503
        # estruturado; qualquer outro erro vira 500 estruturado, sem vazar
        # detalhe interno ao usuário.
        if isinstance(e, ValueError):
            raise errors.llm_error(e)
        raise errors.api_error(
            500,
            errors.CODE_INTERNAL,
            "Não foi possível publicar agora. Tente novamente.",
            "Se o problema persistir, verifique as Configurações.",
        )


@router.post("/api/refresh-metrics")
async def refresh_metrics(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = (
        db.query(SocialAccount)
        .filter(
            SocialAccount.user_id == current_user.id, SocialAccount.platform == "bluesky", SocialAccount.is_connected
        )
        .first()
    )

    if not account:
        raise errors.http_error(
            400,
            "no_bluesky_account",
            "Nenhuma conta ativa do Bluesky conectada para sincronizar métricas.",
            "Conecte uma conta do Bluesky em Configurações → Redes sociais.",
        )

    try:
        decrypted_json_str = security.decrypt_value(account.encrypted_credentials)
        credentials = json.loads(decrypted_json_str)
        handle = credentials.get("handle")
        password = credentials.get("password")
    except Exception:
        raise errors.api_error(
            500,
            errors.CODE_INTERNAL,
            "Falha ao decifrar credenciais da conta.",
            "Reconecte a conta do Bluesky em Configurações.",
        )

    try:
        client = Client()
        client.login(handle, password)

        feed = client.get_author_feed(actor=handle, limit=30)

        history_entries = (
            db.query(PostHistory).filter(PostHistory.user_id == current_user.id, PostHistory.status == "success").all()
        )

        history_by_uri = {entry.uri: entry for entry in history_entries if entry.uri}

        updated_count = 0
        new_imported_count = 0

        if feed and feed.feed:
            for post_item in feed.feed:
                post = post_item.post
                uri = post.uri

                likes = post.like_count or 0
                reposts = post.repost_count or 0
                replies = post.reply_count or 0

                entry = history_by_uri.get(uri)
                if not entry:
                    post_text_clean = post.record.text.strip() if post.record.text else ""
                    for h_entry in history_entries:
                        h_content_clean = h_entry.content.strip() if h_entry.content else ""
                        if h_content_clean == post_text_clean and not h_entry.uri:
                            entry = h_entry
                            entry.uri = uri
                            entry.cid = post.cid
                            history_by_uri[uri] = entry
                            break

                if entry:
                    entry.likes = likes
                    entry.reposts = reposts
                    entry.replies = replies
                    updated_count += 1
                else:
                    new_entry = PostHistory(
                        user_id=current_user.id,
                        social_account_id=account.id,
                        timestamp=datetime.fromisoformat(post.record.created_at.replace("Z", "+00:00"))
                        if hasattr(post.record, "created_at")
                        else datetime.utcnow(),
                        status="success",
                        theme="Externo",
                        tone="informativo",
                        content=post.record.text or "",
                        uri=uri,
                        cid=post.cid,
                        likes=likes,
                        reposts=reposts,
                        replies=replies,
                    )
                    db.add(new_entry)
                    new_imported_count += 1

        db.commit()
        msg = f"Métricas atualizadas ({updated_count} atualizados"
        if new_imported_count > 0:
            msg += f", {new_imported_count} posts externos importados"
        msg += ")."

        return {"status": "success", "message": msg}
    except Exception as e:
        logger.error(f"Erro ao sincronizar métricas: {e}")
        raise errors.api_error(
            500,
            errors.CODE_INTERNAL,
            "Não consegui atualizar as métricas agora. Tente novamente.",
            "Se o problema persistir, reconecte a conta do Bluesky em Configurações.",
        )
