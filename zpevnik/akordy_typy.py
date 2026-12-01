"""Typy sekcí akordového zápisu, paleta a rozbor buňky (schéma 3, fáze F1).

Zrcadlo ve frontendu: `frontend/src/akordy/akordyTypy.js` — odvození typu
z názvu i regex akordu MUSÍ dávat stejné výsledky (obě strany se testují nad
společnou sadou případů `tests/fixtures/akordy_typy_pripady.json`).
"""

import re
import unicodedata

TYPY_SEKCE = ["intro", "sloka", "pre", "ref", "mezi", "solo", "spec", "outro", "jine"]

# Prefixy PRVNÍHO slova názvu sekce (po normalizaci) → typ. Při shodě víc
# prefixů vyhrává nejdelší, takže pořadí v tabulce nehraje roli.
PREFIXY_TYPU = {
    "intro": ("intro", "uvod"),
    "sloka": ("sl", "sloka", "verse"),
    "pre": ("pre", "predref"),
    "ref": ("ref", "refren", "chorus"),
    "mezi": ("mezi", "mez", "tap", "spoj", "instr", "riff", "interlude"),
    "solo": ("solo",),
    "spec": ("spec", "special", "bridge"),
    "outro": ("out", "outro", "konec", "coda"),
}

# Paleta — MUSÍ sedět s CSS tokeny `--akordy-*` v frontend/src/tokens.css.
PALETA_AKORDU = {
    "sloka": "#2E3A8C",
    "pre": "#8E3FA3",
    "ref": "#D7262B",
    "intro": "#1B7A4B",
    "mezi": "#1B7A4B",
    "solo": "#1B7A4B",
    "outro": "#1B7A4B",
    "spec": "#D9571A",
    "jine": "#181611",
}
BARVA_SEDA = "#86867F"
BARVA_INK = "#181611"


def _normalizuj(text):
    rozlozeno = unicodedata.normalize("NFD", text or "")
    bez_diakritiky = "".join(z for z in rozlozeno if not unicodedata.combining(z))
    return bez_diakritiky.lower().strip()


def odvod_typ_sekce(nazev):
    slova = _normalizuj(nazev).split()
    if not slova:
        return "jine"
    prvni = slova[0]
    nejlepsi, delka = "jine", 0
    for typ, prefixy in PREFIXY_TYPU.items():
        for prefix in prefixy:
            if prvni.startswith(prefix) and len(prefix) > delka:
                nejlepsi, delka = typ, len(prefix)
    return nejlepsi


def efektivni_typ(sekce):
    """Výslovně nastavený `typ`, jinak odvozený z názvu (odvozená hodnota se
    NIKDY neukládá — změna názvu tak mění barvu, dokud typ nikdo nezvolí)."""
    return sekce.get("typ") or odvod_typ_sekce(sekce.get("nazev", ""))


def barva_typu(typ):
    return PALETA_AKORDU.get(typ, PALETA_AKORDU["jine"])


# --- akord ---
# Kořen: A-H + volitelně #/b/is/es. Kvalita: libovolná kombinace povolených
# kousků. Bas: /kořen. Koncový ! = stopka. Stejný vzor je ve frontendu.
_KOREN = r"[A-H](?:#|b|is|es)?"
_KVALITA = r"(?:maj|mi|m|-|dim|°|ø|\+|aug|sus2|sus4|sus|add|13|11|9|7|6|5|4|2|b5|#5|b9|#9|#11|b13)*"
AKORD_RE = re.compile(rf"^({_KOREN}{_KVALITA})(?:/({_KOREN}))?(!)?$")


def rozloz_bunku(text):
    """Rozbor obsahu buňky. Vrací slovník:
    - druh: "prazdne" | "akord" | "text"
    - akord (str|None): kořen + kvalita bez basu a stopky
    - bas (str|None)
    - stopka (bool)
    - text (str): u druhu "text" text k vykreslení (bez uvozovek)
    """
    text = text or ""
    if text == "":
        return {"druh": "prazdne", "akord": None, "bas": None, "stopka": False, "text": ""}
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        vnitrek = text[1:-1]
        return {"druh": "text", "akord": None, "bas": None, "stopka": False, "text": vnitrek}
    m = AKORD_RE.match(text)
    if not m:
        return {"druh": "text", "akord": None, "bas": None, "stopka": False, "text": text}
    return {
        "druh": "akord",
        "akord": m.group(1),
        "bas": m.group(2),
        "stopka": m.group(3) is not None,
        "text": text,
    }
