"""Erreurs normalisées du service (contrat : `{"error": {"code", "message"}}`)."""


class AiError(Exception):
    """Erreur applicative : code stable lu par le Core, message en français pour l'utilisateur."""

    def __init__(
        self, status: int, code: str, message: str, retry_after: int | None = None
    ) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.retry_after = status, code, message, retry_after

    def body(self) -> dict[str, object]:
        return {"error": {"code": self.code, "message": self.message}}


def model_unavailable(message: str = "Le modèle local n'est pas joignable.") -> AiError:
    return AiError(503, "model_unavailable", message)
