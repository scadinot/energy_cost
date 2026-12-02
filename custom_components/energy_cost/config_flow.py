"""Configuration d'Energy Cost : entrée unique et assistant de première installation.

L'assistant propose en une étape les index qui ont une statistique de coût
jumelle (`<index>_cost`) et écrit directement le document de configuration
(version 2) dans les options de l'entrée ; tout le reste se règle ensuite dans
le panneau Energy Cost.
"""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import selector
from homeassistant.util.ulid import ulid_now

from .const import (
    CONF_ID,
    CONF_PERIODE,
    CONF_STAT_COUT,
    CONF_STAT_ENERGIE,
    DOC_COMPTEURS,
    DOMAIN,
    PERIODES,
)
from .document import document_vide
from .regles import SUFFIXE_COUT, est_cout, est_energie, lire_statistiques

TITRE = "Energy Cost"
CONF_COMPTEURS = "compteurs"


def _deviner_periode(statistic_id: str) -> str | None:
    """Période d'après le nom des index de la téléinfo (`…creuses_jours_bleus`)."""
    nom = statistic_id.lower()
    if "base" in nom:
        return "base"
    couleur = next((c for c in ("bleu", "blanc", "rouge") if c in nom), None)
    if couleur is None:
        return None
    if "creuse" in nom or "_hc" in nom:
        return f"{couleur}_hc"
    if "pleine" in nom or "_hp" in nom:
        return f"{couleur}_hp"
    return None


def _periode_selector() -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=list(PERIODES),
            translation_key="periode",
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


class EnergyCostConfigFlow(ConfigFlow, domain=DOMAIN):
    """Assistant : propose les index qui ont un coût, puis leur période."""

    VERSION = 2

    def __init__(self) -> None:
        self._choisis: list[str] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._choisis = user_input.get(CONF_COMPTEURS, [])
            if not self._choisis:
                return self.async_create_entry(title=TITRE, data={}, options=document_vide())
            return await self.async_step_periodes()

        stats = await lire_statistiques(self.hass)
        # Index téléinfo (période devinable) en tête et cochés ; les autres
        # statistiques avec un coût (le gaz, par exemple) sont proposées sans être
        # cochées, pour ne pas les ajouter à l'électricité de la maison.
        proposes = sorted(
            (
                sid
                for sid, ligne in stats.items()
                if est_energie(ligne) and est_cout(stats.get(f"{sid}{SUFFIXE_COUT}"))
            ),
            key=lambda sid: (_deviner_periode(sid) is None, sid),
        )
        if not proposes:
            return self.async_create_entry(title=TITRE, data={}, options=document_vide())
        coches = [sid for sid in proposes if _deviner_periode(sid) is not None]
        schema = vol.Schema(
            {
                vol.Optional(CONF_COMPTEURS, default=coches): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[{"value": sid, "label": sid} for sid in proposes],
                        multiple=True,
                        mode=selector.SelectSelectorMode.LIST,
                    )
                )
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_periodes(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None and CONF_COMPTEURS not in user_input:
            document = document_vide()
            document[DOC_COMPTEURS] = [
                {
                    CONF_ID: ulid_now(),
                    CONF_PERIODE: user_input[sid],
                    CONF_STAT_ENERGIE: sid,
                    CONF_STAT_COUT: f"{sid}{SUFFIXE_COUT}",
                }
                for sid in self._choisis
            ]
            return self.async_create_entry(title=TITRE, data={}, options=document)

        schema: dict[vol.Marker, Any] = {}
        for sid in self._choisis:
            devinee = _deviner_periode(sid)
            cle = vol.Required(sid) if devinee is None else vol.Required(sid, default=devinee)
            schema[cle] = _periode_selector()
        return self.async_show_form(step_id="periodes", data_schema=vol.Schema(schema))
