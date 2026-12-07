import logging
from atproto import Client
from app.social.base import BaseSocialNetwork, PublishRejected, rejected_status

logger = logging.getLogger(__name__)


class BlueskyNetwork(BaseSocialNetwork):
    platform = "bluesky"

    def __init__(self, handle: str, password: str):
        self.handle = handle
        self.password = password
        self.client = None

    def connect(self) -> bool:
        if not self.handle or not self.password:
            return False
        try:
            self.client = Client()
            self.client.login(self.handle, self.password)
            return True
        except Exception as e:
            logger.error(f"Erro ao conectar ao Bluesky ({self.handle}): {e}")
            return False

    def check_connection(self) -> bool:
        return self.connect()

    def publish(self, content: str) -> dict:
        # Garante conexão ativa
        if not self.client:
            connected = self.connect()
            if not connected or not self.client:
                raise PublishRejected("Cliente Bluesky não autenticado.")

        try:
            result = self.client.send_post(text=content)
            return {
                "status": "success",
                "uri": getattr(result, "uri", None),
                "cid": getattr(result, "cid", None),
            }
        except Exception as e:
            _raise_if_rejected(e)
            logger.warning("Publicação no Bluesky não confirmada.")
            raise

    def publish_with_media(self, content: str, media_path: str, mime_type: str = "image/png") -> dict:
        if not self.client:
            connected = self.connect()
            if not connected or not self.client:
                raise PublishRejected("Cliente Bluesky não autenticado.")

        try:
            with open(media_path, "rb") as f:
                media_bytes = f.read()
            upload = self.client.upload_blob(media_bytes)
            from atproto import models

            embed = models.AppBskyEmbedImages.Main(images=[models.AppBskyEmbedImages.Image(alt="", image=upload.blob)])
        except Exception:
            raise PublishRejected("Não foi possível preparar o anexo do Bluesky.") from None

        try:
            result = self.client.send_post(text=content, embed=embed)
        except Exception as exc:
            _raise_if_rejected(exc)
            raise
        return {"status": "success", "uri": getattr(result, "uri", None), "cid": getattr(result, "cid", None)}


def _raise_if_rejected(exc):
    response = getattr(exc, "response", None)
    if rejected_status(getattr(response, "status_code", None)):
        raise PublishRejected("O Bluesky recusou a publicação.") from None
