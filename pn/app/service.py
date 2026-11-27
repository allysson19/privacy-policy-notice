"""Regras de negócio do aviso de política de privacidade."""
from __future__ import annotations

from .db import AcceptanceRepository, SettingsRepository, UserRepository


class ValidationError(Exception):
    """Dados inválidos enviados pelo cliente."""


class NotAuthenticated(Exception):
    """Operação exige usuário logado."""


class PrivacyNoticeService:
    def __init__(self, users: UserRepository, settings: SettingsRepository,
                 acceptances: AcceptanceRepository):
        self.users = users
        self.settings = settings
        self.acceptances = acceptances

    # --- configurações (painel admin) -------------------------------------
    def get_settings(self) -> dict:
        s = self.settings.get_all()
        return {
            "enabled": s["enabled"] == "1",
            "version": s["version"],
            "title": s["title"],
            "content": s["content"],
        }

    def update_settings(self, data: dict) -> dict:
        version = str(data.get("version", "")).strip()
        title = str(data.get("title", "")).strip()
        content = str(data.get("content", "")).strip()
        if not version or len(version) > 64:
            raise ValidationError("A versão é obrigatória (máx. 64 caracteres).")
        if not title:
            raise ValidationError("O título é obrigatório.")
        if not content:
            raise ValidationError("O texto dos termos é obrigatório.")
        self.settings.set_many({
            "enabled": "1" if data.get("enabled") else "0",
            "version": version,
            "title": title,
            "content": content,
        })
        return self.get_settings()

    # --- fluxo do usuário --------------------------------------------------
    def login(self, user_id) -> int:
        if not isinstance(user_id, int) or not self.users.exists(user_id):
            raise ValidationError("Usuário inválido.")
        return user_id

    def has_accepted(self, user_id: int) -> bool:
        return self.acceptances.has(user_id, self.get_settings()["version"])

    def notice_for(self, user_id: int) -> dict:
        """Decide se o modal deve ser exibido para o usuário."""
        cfg = self.get_settings()
        if not cfg["enabled"] or self.acceptances.has(user_id, cfg["version"]):
            return {"show": False}
        return {"show": True, "version": cfg["version"],
                "title": cfg["title"], "content": cfg["content"]}

    def accept(self, user_id: int) -> None:
        if not self.users.exists(user_id):
            raise NotAuthenticated()
        self.acceptances.add(user_id, self.get_settings()["version"])

    # --- grid de usuários (painel admin) ----------------------------------
    def users_status(self) -> list[dict]:
        accepted = self.acceptances.accepted_map(self.get_settings()["version"])
        return [
            {**u, "accepted": u["id"] in accepted, "accepted_at": accepted.get(u["id"])}
            for u in self.users.all()
        ]
