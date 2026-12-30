"""Factures électroniques Factur-X : les données exactes sont dans le PDF, rien à deviner."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from .regles import CHAMPS, Champ, lire_montant

AVOIRS = {"381", "261", "262", "396"}


def lire(xml: str) -> dict[str, Champ] | None:
    if re.search(r"<!DOCTYPE|<!ENTITY", xml, re.I):
        return None  # aucune facture légitime n'en contient
    try:
        racine = ET.fromstring(xml)
    except ET.ParseError:
        return None
    for e in racine.iter():
        e.tag = e.tag.rsplit("}", 1)[-1]

    def t(chemin: str) -> str | None:
        v = racine.findtext(f".//{chemin}")
        return v.strip() if v and v.strip() else None

    def d(chemin: str) -> str | None:
        v = t(chemin)
        return f"{v[:4]}-{v[4:6]}-{v[6:8]}" if v and re.fullmatch(r"20\d{6}", v) else None

    somme = "SpecifiedTradeSettlementHeaderMonetarySummation/"
    valeurs = {
        "type": "avoir" if t("ExchangedDocument/TypeCode") in AVOIRS else "facture",
        "date_document": d("ExchangedDocument/IssueDateTime/DateTimeString"),
        "emetteur": t("SellerTradeParty/Name"),
        "numero": t("ExchangedDocument/ID"),
        "date_echeance": d("SpecifiedTradePaymentTerms/DueDateDateTime/DateTimeString"),
        "total_ht": lire_montant(t(somme + "TaxBasisTotalAmount")),
        "tva": lire_montant(t(somme + "TaxTotalAmount")),
        "total_ttc": lire_montant(t(somme + "GrandTotalAmount")),
        "net_a_payer": lire_montant(t(somme + "DuePayableAmount")),
    }
    if not valeurs["numero"] or valeurs["total_ttc"] is None:
        return None
    return {c: Champ(valeurs.get(c), 1.0 if valeurs.get(c) is not None else 0.0) for c in CHAMPS}
