"""Le nom d'un modèle d'IA, lisible par tous : « Qwen 3.5 », « 2 milliards de paramètres », plutôt que « Qwen3.5-2B-Q4_K_M.gguf »."""

from __future__ import annotations

import re

# Ce qui suit le nom et la version dans un nom de fichier : usage, date, compression, format.
FIN = re.compile(r"^(?:it|instruct\w*|chat|base|latest|gguf|text|reasoning|thinking|preview|qat|uncensored|\d{4,8}|i?q\d\w*|f16|f32|bf16|fp\d+|[km]|xs|xxs|s|l)$", re.IGNORECASE)
TAILLE = re.compile(r"^(?:(\d+)x)?(e)?(\d+(?:\.\d+)?)([bm])$", re.IGNORECASE)
SIGLES = {"gpt": "GPT", "oss": "OSS", "glm": "GLM", "llava": "LLaVA", "vl": "VL", "r1": "R1", "moe": "MoE", "deepseek": "DeepSeek"}


def parametres(taille: str) -> str:
    """« 2B » → « 2 milliards de paramètres »."""
    m = TAILLE.match(taille.strip())
    if not m or m[2]:  # « E2B » : une taille d'usage, plus petite que la vraie
        return ""
    n, unite = float(m[3]), "milliard" if m[4] in "bB" else "million"
    return f"{f'{m[1]} × ' if m[1] else ''}{f'{n:.1f}'.removesuffix('.0').replace('.', ',')} {unite}{'s' if n >= 2 else ''} de paramètres"


def presenter(modele: str, taille: str = "") -> dict:
    """Nom avec sa version, et nombre de paramètres. `taille` : celle qu'annonce le moteur, plus sûre que le nom du fichier."""
    brut = re.sub(r"\.gguf$", "", modele.replace("\\", "/").split("/")[-1], flags=re.IGNORECASE)
    mots, lue = [], ""
    for m in re.split(r"[-_: ]+", brut):
        if TAILLE.match(m):
            lue = lue or m
        elif FIN.match(m) and mots:
            break
        elif not lue:  # le nom est complet dès que la taille est dite
            mots += re.findall(r"^[a-zA-Z]+(?=\d)|\d+(?:\.\d+)*$", m) if re.fullmatch(r"[a-zA-Z]{2,}\d+(?:\.\d+)*", m) else [m]
    nom = " ".join(SIGLES.get(m.lower(), m.capitalize() if m.islower() else m) for m in mots if m)
    return {"nom": nom or brut, "parametres": parametres(taille) or parametres(lue)}
