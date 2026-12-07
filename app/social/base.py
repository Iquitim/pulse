from abc import ABC, abstractmethod

from app.social import capabilities


class PublishRejected(Exception):
    """The provider did not accept the post, or publishing never started."""


def rejected_status(status):
    return status in {400, 401, 403, 404, 405, 413, 415, 422, 429}


class BaseSocialNetwork(ABC):
    # Identificador da plataforma (ex.: "bluesky"). Cada driver define o seu.
    platform: str = "unknown"

    @property
    def max_chars(self) -> int:
        """Limite de caracteres da rede (fonte única: capabilities.py)."""
        return capabilities.max_chars(self.platform)

    @property
    def supports_media(self) -> bool:
        """Se a rede aceita publicação com mídia pelo Pulse."""
        return capabilities.supports_media(self.platform)

    @abstractmethod
    def connect(self) -> bool:
        """
        Estabelece a conexão ou sessão com a rede social.
        Retorna True se for bem sucedido, False caso contrário.
        """
        pass

    @abstractmethod
    def publish(self, content: str) -> dict:
        """
        Publica um post na rede social.
        Retorna um dicionário contendo informações da publicação (status, uri, cid, etc).
        Raises an exception on failure.
        """
        pass

    @abstractmethod
    def check_connection(self) -> bool:
        """
        Verifica se a credencial e a sessão atuais estão válidas.
        """
        pass
