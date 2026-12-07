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
# kousků. Za lomítkem může být:
#  - čistý kořen (C/E, Am/G, Ab/C) → BAS (kreslí se zmenšený jako index),
#  - celý akord s kvalitou (G#m7/D#m7, C/Am7) → DRUHÝ AKORD v téže době
#    (oba plnou velikostí, mezi nimi "/").
# Koncový ! = stopka (týká se celé buňky). Koncová šipka ↑/↓ (stopka / nechat
# znít) je součást akordu, kreslí se černě za ním. Stejný vzor je ve frontendu.
_KOREN = r"[A-H](?:#|b|is|es)?"
_KVALITA = r"(?:maj|mi|m|-|dim|°|ø|\+|aug|sus2|sus4|sus|add|13|11|9|7|6|5|4|2|b5|#5|b9|#9|#11|b13)*"
_AKORD = rf"{_KOREN}{_KVALITA}"
AKORD_RE = re.compile(rf"^({_AKORD})(?:/({_AKORD}))?(!)?([↑↓])?$")
KOREN_RE = re.compile(rf"^{_KOREN}$")


# --- riff (F2) ---
# Hraná věc, která není akord: jen číslice a hrací značky a aspoň jedna
# číslice nebo / \ ~. Prefix `=` riff vynutí (a nekreslí se).
_RIFF_ZNAKY_RE = re.compile(r"^[0-9/\\~\-_.() ]+$")
_RIFF_JADRO_RE = re.compile(r"[0-9/\\~]")


def normalizuj_pod(pod, takty):
    """Tab pod řádkem je seznam linek `{struna, takty}`, kde každý takt je
    seznam dob (stejně dlouhý jako jeho `bunky`). Starší tvary se převedou:
    string na místě taktu (F2b) i seznam stringů po taktech (F2, jedna linka
    bez struny) → celý text do PRVNÍ doby, ostatní prázdné. Nic → prázdný
    seznam. Neznámé tvary vrací beze změny, ať je odmítne validace.
    `takty` = takty řádku (kvůli počtu dob). Stejné jako `normalizujRadek`
    ve frontendu."""
    if not pod:
        return []
    if not isinstance(pod, list):
        return pod
    if all(isinstance(p, str) for p in pod):
        pod = [{"struna": "", "takty": list(pod)}]

    def doby(i, text):
        takt = takty[i] if isinstance(takty, list) and i < len(takty) else None
        bunky = takt.get("bunky") if isinstance(takt, dict) else None
        pocet = len(bunky) if isinstance(bunky, list) and bunky else 1
        return [text] + [""] * (pocet - 1)

    return [
        {**linka, "takty": [doby(i, t) if isinstance(t, str) else t for i, t in enumerate(linka["takty"])]}
        if isinstance(linka, dict) and isinstance(linka.get("takty"), list)
        else linka
        for linka in pod
    ]


def pod_ma_text(linky):
    return any(any(doby) for linka in linky for doby in linka["takty"])


def rozloz_bunku(text):
    """Rozbor obsahu buňky. Vrací slovník:
    - druh: "prazdne" | "akord" | "akordy" | "riff" | "text"
    - akord (str|None): (první) akord — kořen + kvalita bez basu a stopky
    - bas (str|None): čistý kořen za lomítkem (C/E)
    - akord2 (str|None): druhý akord za lomítkem, má-li kvalitu (C/Am7)
    - stopka (bool)
    - sipka (str|None): koncová "↑" / "↓" za akordem
    - text (str): u druhu "text" a "riff" text k vykreslení (bez uvozovek / `=`)

    - akordy (list): jen u druhu "akordy" — rozbory jednotlivých akordů

    Pořadí rozhodování: uvozovky → `=` → akord → víc akordů oddělených
    mezerami → riff podle znaků → text. Slepená písmena (`EE`) se nedělí.
    """
    text = text or ""
    ostatni = {"akord": None, "bas": None, "akord2": None, "stopka": False, "sipka": None}
    if text == "":
        return {"druh": "prazdne", **ostatni, "text": ""}
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return {"druh": "text", **ostatni, "text": text[1:-1]}
    if len(text) > 1 and text[0] == "=":
        return {"druh": "riff", **ostatni, "text": text[1:]}
    m = AKORD_RE.match(text)
    if not m:
        casti = text.split()
        if len(casti) > 1 and all(AKORD_RE.match(c) for c in casti):
            return {
                "druh": "akordy",
                **ostatni,
                "akordy": [rozloz_bunku(c) for c in casti],
                "text": " ".join(casti),
            }
        if _RIFF_ZNAKY_RE.match(text) and _RIFF_JADRO_RE.search(text):
            return {"druh": "riff", **ostatni, "text": text}
        return {"druh": "text", **ostatni, "text": text}
    za_lomitkem = m.group(2)
    je_bas = za_lomitkem is not None and KOREN_RE.match(za_lomitkem) is not None
    return {
        "druh": "akord",
        "akord": m.group(1),
        "bas": za_lomitkem if je_bas else None,
        "akord2": za_lomitkem if za_lomitkem is not None and not je_bas else None,
        "stopka": m.group(3) is not None,
        "sipka": m.group(4),
        "text": text,
    }
