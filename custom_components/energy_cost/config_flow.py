"""Configuration d'Energy Cost : entrée unique, compteurs, appareils, groupes, options.

L'assistant propose en une étape les index qui ont une statistique de coût
jumelle (`<index>_cost`) ; les appareils et les groupes s'ajoutent ensuite un
par un, comme sous-entrées de l'entrée unique.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import list_statistic_ids
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryData,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    CONF_ABONNEMENT,
    CONF_MEMBRES,
    CONF_NOM,
    CONF_NOM_RESTE,
    CONF_PERIODE,
    CONF_PLAFOND,
    CONF_STAT_COUT,
    CONF_STAT_ENERGIE,
    DOMAIN,
    NOM_RESTE_DEFAUT,
    PERIODES,
    PLAFOND_DEFAUT,
    SOUS_ENTREE_APPAREIL,
    SOUS_ENTREE_COMPTEUR,
    SOUS_ENTREE_GROUPE,
)

TITRE = "Energy Cost"
CONF_COMPTEURS = "compteurs"
SUFFIXE_COUT = "_cost"

# Titre d'une sous-entrée compteur (donnée enregistrée, en français).
LIBELLES = {
    "base": "Base",
    "bleu_hc": "Bleu HC",
    "bleu_hp": "Bleu HP",
    "blanc_hc": "Blanc HC",
    "blanc_hp": "Blanc HP",
    "rouge_hc": "Rouge HC",
    "rouge_hp": "Rouge HP",
}


async def _statistiques(hass: HomeAssistant) -> dict[str, dict]:
    """Statistiques à somme connues du recorder, par identifiant."""
    lignes = await get_instance(hass).async_add_executor_job(
        list_statistic_ids, hass, None, "sum"
    )
    return {ligne["statistic_id"]: ligne for ligne in lignes}


def _est_energie(ligne: dict | None) -> bool:
    return bool(ligne and ligne.get("has_sum") and ligne.get("unit_class") == "energy")


def _est_cout(ligne: dict | None) -> bool:
    """Total monétaire en euros (les `<index>_cost` du tableau Énergie sont en EUR)."""
    unite = (ligne or {}).get("statistics_unit_of_measurement")
    return bool(ligne and ligne.get("has_sum") and unite in ("EUR", "€"))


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


def _stats_utilisees(entry: ConfigEntry, sauf: str | None) -> set[str]:
    """Compteurs déjà pris par un appareil ou un groupe (hors la sous-entrée `sauf`)."""
    return {
        s.data[CONF_STAT_ENERGIE]
        for s in entry.subentries.values()
        if s.subentry_type in (SOUS_ENTREE_APPAREIL, SOUS_ENTREE_GROUPE)
        and s.subentry_id != sauf
        and s.data.get(CONF_STAT_ENERGIE)
    }


def _suggere(cle: str, valeur: Any, obligatoire: bool = True) -> vol.Marker:
    """Champ prérempli avec la valeur actuelle si elle existe."""
    marqueur = vol.Required if obligatoire else vol.Optional
    if valeur is None:
        return marqueur(cle)
    return marqueur(cle, description={"suggested_value": valeur})


class EnergyCostConfigFlow(ConfigFlow, domain=DOMAIN):
    """Assistant : propose les index qui ont un coût, puis leur période."""

    VERSION = 1

    def __init__(self) -> None:
        self._choisis: list[str] = []

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {
            SOUS_ENTREE_COMPTEUR: CompteurSubentryFlow,
            SOUS_ENTREE_APPAREIL: AppareilSubentryFlow,
            SOUS_ENTREE_GROUPE: GroupeSubentryFlow,
        }

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return EnergyCostOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._choisis = user_input.get(CONF_COMPTEURS, [])
            if not self._choisis:
                return self.async_create_entry(title=TITRE, data={})
            return await self.async_step_periodes()

        stats = await _statistiques(self.hass)
        # Index téléinfo (période devinable) en tête et cochés ; les autres
        # statistiques avec un coût (le gaz, par exemple) sont proposées sans être
        # cochées, pour ne pas les ajouter à l'électricité de la maison.
        proposes = sorted(
            (
                sid
                for sid, ligne in stats.items()
                if _est_energie(ligne) and _est_cout(stats.get(f"{sid}{SUFFIXE_COUT}"))
            ),
            key=lambda sid: (_deviner_periode(sid) is None, sid),
        )
        if not proposes:
            return self.async_create_entry(title=TITRE, data={})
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
            sous_entrees = [
                ConfigSubentryData(
                    data={
                        CONF_STAT_ENERGIE: sid,
                        CONF_STAT_COUT: f"{sid}{SUFFIXE_COUT}",
                        CONF_PERIODE: user_input[sid],
                    },
                    subentry_type=SOUS_ENTREE_COMPTEUR,
                    title=LIBELLES[user_input[sid]],
                    unique_id=None,
                )
                for sid in self._choisis
            ]
            return self.async_create_entry(title=TITRE, data={}, subentries=sous_entrees)

        schema: dict[vol.Marker, Any] = {}
        for sid in self._choisis:
            devinee = _deviner_periode(sid)
            cle = vol.Required(sid) if devinee is None else vol.Required(sid, default=devinee)
            schema[cle] = _periode_selector()
        return self.async_show_form(step_id="periodes", data_schema=vol.Schema(schema))


class CompteurSubentryFlow(ConfigSubentryFlow):
    """Ajout ou modification d'un compteur de la maison."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return await self._formulaire("user", user_input, {})

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        sous_entree = self._get_reconfigure_subentry()
        return await self._formulaire(
            "reconfigure", user_input, sous_entree.data, sous_entree.subentry_id
        )

    async def _formulaire(
        self,
        etape: str,
        user_input: dict[str, Any] | None,
        actuel: Mapping[str, Any],
        moi: str | None = None,
    ) -> SubentryFlowResult:
        erreurs: dict[str, str] = {}
        if user_input is not None:
            stats = await _statistiques(self.hass)
            energie = user_input[CONF_STAT_ENERGIE]
            cout = user_input.get(CONF_STAT_COUT) or None
            # Un index déclaré deux fois serait compté deux fois dans la maison.
            deja = {
                s.data.get(CONF_STAT_ENERGIE)
                for s in self._get_entry().subentries.values()
                if s.subentry_type == SOUS_ENTREE_COMPTEUR and s.subentry_id != moi
            }
            if energie in deja:
                erreurs[CONF_STAT_ENERGIE] = "deja_configure"
            elif not _est_energie(stats.get(energie)):
                erreurs[CONF_STAT_ENERGIE] = "pas_energie"
            elif cout is not None and not _est_cout(stats.get(cout)):
                # Un index d'énergie pris pour un coût ferait lire des kWh comme
                # des euros (1 €/kWh) : seul un total en euros est accepté.
                erreurs[CONF_STAT_COUT] = "pas_cout"
            else:
                # Coût laissé vide : on prend la jumelle `<index>_cost` si elle existe.
                jumelle = f"{energie}{SUFFIXE_COUT}"
                if cout is None and _est_cout(stats.get(jumelle)):
                    cout = jumelle
                data = {
                    CONF_STAT_ENERGIE: energie,
                    CONF_STAT_COUT: cout,
                    CONF_PERIODE: user_input[CONF_PERIODE],
                }
                titre = LIBELLES[user_input[CONF_PERIODE]]
                if etape == "reconfigure":
                    return self.async_update_and_abort(
                        self._get_entry(),
                        self._get_reconfigure_subentry(),
                        data=data,
                        title=titre,
                    )
                return self.async_create_entry(title=titre, data=data)
            actuel = user_input

        schema = vol.Schema(
            {
                _suggere(CONF_STAT_ENERGIE, actuel.get(CONF_STAT_ENERGIE)): selector.StatisticSelector(),
                _suggere(CONF_STAT_COUT, actuel.get(CONF_STAT_COUT), False): selector.StatisticSelector(),
                _suggere(CONF_PERIODE, actuel.get(CONF_PERIODE)): _periode_selector(),
            }
        )
        return self.async_show_form(step_id=etape, data_schema=schema, errors=erreurs)


class AppareilSubentryFlow(ConfigSubentryFlow):
    """Ajout ou modification d'un appareil."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return await self._formulaire("user", user_input, {}, None)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        sous_entree = self._get_reconfigure_subentry()
        return await self._formulaire(
            "reconfigure", user_input, sous_entree.data, sous_entree.subentry_id
        )

    async def _formulaire(
        self,
        etape: str,
        user_input: dict[str, Any] | None,
        actuel: Mapping[str, Any],
        moi: str | None,
    ) -> SubentryFlowResult:
        erreurs: dict[str, str] = {}
        if user_input is not None:
            energie = user_input[CONF_STAT_ENERGIE]
            deja = _stats_utilisees(self._get_entry(), moi)
            stats = await _statistiques(self.hass)
            if energie in deja:
                erreurs[CONF_STAT_ENERGIE] = "deja_configure"
            elif not _est_energie(stats.get(energie)):
                erreurs[CONF_STAT_ENERGIE] = "pas_energie"
            else:
                nom = user_input[CONF_NOM].strip()
                data = {CONF_NOM: nom, CONF_STAT_ENERGIE: energie}
                if etape == "reconfigure":
                    return self.async_update_and_abort(
                        self._get_entry(),
                        self._get_reconfigure_subentry(),
                        data=data,
                        title=nom,
                    )
                return self.async_create_entry(title=nom, data=data)
            actuel = user_input

        schema = vol.Schema(
            {
                _suggere(CONF_NOM, actuel.get(CONF_NOM)): selector.TextSelector(),
                _suggere(CONF_STAT_ENERGIE, actuel.get(CONF_STAT_ENERGIE)): selector.StatisticSelector(),
            }
        )
        return self.async_show_form(step_id=etape, data_schema=schema, errors=erreurs)


class GroupeSubentryFlow(ConfigSubentryFlow):
    """Ajout ou modification d'un groupe d'appareils (spec groupes § 4)."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return await self._formulaire("user", user_input, {}, None)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        sous_entree = self._get_reconfigure_subentry()
        return await self._formulaire(
            "reconfigure", user_input, sous_entree.data, sous_entree.subentry_id
        )

    def _membres_libres(self, moi: str | None) -> dict[str, str]:
        """Appareils qui ne sont membres d'aucun autre groupe : identifiant → titre."""
        sous_entrees = self._get_entry().subentries.values()
        pris = {
            m
            for s in sous_entrees
            if s.subentry_type == SOUS_ENTREE_GROUPE and s.subentry_id != moi
            for m in s.data.get(CONF_MEMBRES, [])
        }
        return {
            s.subentry_id: s.title
            for s in sous_entrees
            if s.subentry_type == SOUS_ENTREE_APPAREIL and s.subentry_id not in pris
        }

    async def _formulaire(
        self,
        etape: str,
        user_input: dict[str, Any] | None,
        actuel: Mapping[str, Any],
        moi: str | None,
    ) -> SubentryFlowResult:
        erreurs: dict[str, str] = {}
        libres = self._membres_libres(moi)
        if user_input is not None:
            energie = user_input.get(CONF_STAT_ENERGIE) or None
            membres = list(user_input.get(CONF_MEMBRES, []))
            if energie is not None and energie in _stats_utilisees(self._get_entry(), moi):
                erreurs[CONF_STAT_ENERGIE] = "deja_configure"
            elif energie is not None and not _est_energie(
                (await _statistiques(self.hass)).get(energie)
            ):
                erreurs[CONF_STAT_ENERGIE] = "pas_energie"
            elif not membres:
                erreurs[CONF_MEMBRES] = "aucun_membre"
            elif any(m not in libres for m in membres):
                erreurs[CONF_MEMBRES] = "deja_membre"
            else:
                nom = user_input[CONF_NOM].strip()
                data: dict[str, Any] = {CONF_NOM: nom}
                if energie is not None:
                    data[CONF_STAT_ENERGIE] = energie
                data[CONF_MEMBRES] = membres
                data[CONF_NOM_RESTE] = (
                    user_input.get(CONF_NOM_RESTE) or ""
                ).strip() or NOM_RESTE_DEFAUT
                if etape == "reconfigure":
                    return self.async_update_and_abort(
                        self._get_entry(),
                        self._get_reconfigure_subentry(),
                        data=data,
                        title=nom,
                    )
                return self.async_create_entry(title=nom, data=data)
            actuel = user_input

        schema = vol.Schema(
            {
                _suggere(CONF_NOM, actuel.get(CONF_NOM)): selector.TextSelector(),
                _suggere(
                    CONF_STAT_ENERGIE, actuel.get(CONF_STAT_ENERGIE), False
                ): selector.StatisticSelector(),
                # Un membre supprimé depuis n'a plus de case : on ne le propose pas,
                # sinon le formulaire ne pourrait plus être validé.
                _suggere(
                    CONF_MEMBRES,
                    [m for m in actuel.get(CONF_MEMBRES, []) if m in libres] or None,
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            selector.SelectOptionDict(value=ident, label=titre)
                            for ident, titre in libres.items()
                        ],
                        multiple=True,
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
                _suggere(CONF_NOM_RESTE, actuel.get(CONF_NOM_RESTE), False): selector.TextSelector(),
            }
        )
        return self.async_show_form(step_id=etape, data_schema=schema, errors=erreurs)


class EnergyCostOptionsFlow(OptionsFlow):
    """Abonnement annuel et plafond de saut de compteur."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        erreurs: dict[str, str] = {}
        actuel: Mapping[str, Any] = self.config_entry.options
        if user_input is not None:
            plafond = user_input.get(CONF_PLAFOND, PLAFOND_DEFAUT)
            if plafond <= 0:
                erreurs[CONF_PLAFOND] = "plafond_invalide"
            else:
                options = {CONF_PLAFOND: float(plafond)}
                if user_input.get(CONF_ABONNEMENT) is not None:
                    options[CONF_ABONNEMENT] = float(user_input[CONF_ABONNEMENT])
                return self.async_create_entry(data=options)
            actuel = user_input

        schema = vol.Schema(
            {
                _suggere(CONF_ABONNEMENT, actuel.get(CONF_ABONNEMENT), False): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0,
                        step=0.01,
                        mode=selector.NumberSelectorMode.BOX,
                        unit_of_measurement="€",
                    )
                ),
                vol.Required(
                    CONF_PLAFOND, default=actuel.get(CONF_PLAFOND, PLAFOND_DEFAUT)
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0,
                        step=0.5,
                        mode=selector.NumberSelectorMode.BOX,
                        unit_of_measurement="kWh",
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=erreurs)
