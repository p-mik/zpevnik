"""Tabové bloky akordového zápisu: nástroje, posuny kotev a geometrie.

Zrcadlo ve frontendu: `frontend/src/akordy/taby.js` — posuny kotev se na obou
stranách testují nad společnou sadou `tests/fixtures/akordy_taby_kotvy.json`.

Umístěný blok žije v `sekce.taby[]` a má `misto`:
  {"typ": "takt", "takt": g}     pod takt s indexem `g` v sekci (jako repetice)
  {"typ": "blok", "po_taktu": g} za řádkem s taktem `g`; -1 = před prvním řádkem
Odložený žije v `zapis.odlozene_taby[]` a `misto` nemá.
"""

import re

# Struny shora dolů, jak se tab píše.
NASTROJE = {
    "b4": ("G", "D", "A", "E"),
    "b5": ("G", "D", "A", "E", "H"),
    "kyt": ("e", "H", "G", "D", "A", "E"),
}
DELENI = (8, 16)
MAX_DELKA = 4
SLOUPCU_NA_TAKT = 8  # `sirka` je v osminách taktu
KROK_SIRKY = 4  # půl taktu
MAX_SIRKA = 32
MAX_TABU = 60
MAX_ZNAKU_POLICKA = 3
MAX_PRAZEC = 24

_POLICKO_RE = re.compile(r"^[0-9xhpbr/\\~().]{0,3}$")
POMLCKA = "–"


def policko_ok(text):
    return bool(_POLICKO_RE.match(text)) and all(
        int(cislo) <= MAX_PRAZEC for cislo in re.findall(r"\d+", text)
    )


def policek_na_dobu(hodnota, deleni):
    return max(1, deleni // hodnota)


def pocet_policek(takt, deleni, delka):
    return delka * takt["dob"] * policek_na_dobu(takt["hodnota"], deleni)


def pouzite_struny(tab):
    """Použité struny a struny mezi nimi; prázdný tab → []."""
    struny = NASTROJE[tab["nastroj"]]
    obsazene = [i for i, s in enumerate(struny) if any(tab["mrizka"][s])]
    if not obsazene:
        return []
    return list(struny[obsazene[0] : obsazene[-1] + 1])


def texty_rady(rada):
    """[(políčko, text, je_pomlčka)] — dvouciferné číslo zabere i následující
    prázdné políčko, tam se pomlčka nekreslí."""
    vysledek = []
    for i, text in enumerate(rada):
        if text:
            vysledek.append((i, text, False))
        elif i == 0 or len(rada[i - 1]) < 2:
            vysledek.append((i, POMLCKA, True))
    return vysledek


# --- posuny kotev ---


def _klic_kotvy(misto):
    return "takt" if misto["typ"] == "takt" else "po_taktu"


def kotva(tab):
    return tab["misto"][_klic_kotvy(tab["misto"])]


def _s_kotvou(tab, g):
    return {**tab, "misto": {**tab["misto"], _klic_kotvy(tab["misto"]): g}}


def odloz(tab):
    return {k: v for k, v in tab.items() if k != "misto"}


def po_vlozeni_taktu(taby, index):
    """Nový takt dostal v sekci index `index`."""
    return [_s_kotvou(t, kotva(t) + 1) if kotva(t) >= index else t for t in taby]


def po_smazani_taktu(taby, index, zbyva_taktu):
    """(zůstávají, odložené). Smazaný kotevní takt nebo prázdná sekce → tab se
    odloží, nikdy nezmizí."""
    zustavaji, odlozene = [], []
    for t in taby:
        g = kotva(t)
        if g == index or zbyva_taktu == 0:
            odlozene.append(odloz(t))
        else:
            zustavaji.append(_s_kotvou(t, g - 1) if g > index else t)
    return zustavaji, odlozene


def rozdel_taby(taby, hranice):
    """(horní, dolní) po rozdělení sekce před taktem `hranice`."""
    horni = [t for t in taby if kotva(t) < hranice]
    dolni = [_s_kotvou(t, kotva(t) - hranice) for t in taby if kotva(t) >= hranice]
    return horni, dolni


def spoj_taby(horni, dolni, taktu_horni):
    """Spojení sekcí. Blok `-1` spodní sekce skončí za posledním taktem horní."""
    return list(horni) + [_s_kotvou(t, kotva(t) + taktu_horni) for t in dolni]


def duplikuj_taby(taby, nove_id):
    return [{**t, "id": nove_id(), "misto": dict(t["misto"])} for t in taby]


# --- geometrie (jen čísla, bez reportlabu) ---


def rozloz_tab(tab, sloty, lokalni_takt, takt, zuzit):
    """Vodorovné rozložení bloku v mřížce řádku.

    `sloty` — takty mřížky zleva: {"od", "do", "kotvy": [x začátku textu každé
    doby], "sirky": [šířky dob]}. `lokalni_takt` — index kotevního taktu v řádku
    (blok mezi řádky 0). `zuzit` — dokument je dělený po 2 taktech: co by
    přeteklo, se zúží na zbytek řádku; jinak se tab posune doleva.

    Vrací {"od_slotu", "do_slotu" (v taktech mřížky), "xs": [x políček],
    "cary": [x začátku každého taktu tabu] (první = čára za jmény strun),
    "inset": odsazení textu od začátku políčka (jen u rovnoměrných),
    "po_dobach": bool, "zuzeny": bool}.
    """
    delka = tab["delka"]
    sirka = tab.get("sirka") or delka * SLOUPCU_NA_TAKT
    taktu = sirka / SLOUPCU_NA_TAKT
    n = len(sloty)
    if zuzit:
        s = min(lokalni_takt, n - 1)
        w = min(taktu, n - s)
    else:
        w = min(taktu, n)
        s = min(lokalni_takt, n - w)
    zuzeny = w < taktu

    pocet = len(tab["mrizka"][NASTROJE[tab["nastroj"]][0]])
    na_takt = pocet // delka
    na_dobu = na_takt // takt["dob"]
    po_dobach = sirka == delka * SLOUPCU_NA_TAKT and not zuzeny

    def x_v(t):
        i = min(int(t), n - 1)
        return sloty[i]["od"] + (t - i) * (sloty[i]["do"] - sloty[i]["od"])

    x0, x1 = x_v(s), x_v(s + w)
    xs = []
    if po_dobach:
        cary = [slot["od"] for slot in sloty[int(s) : int(s) + delka]]
        for slot in sloty[int(s) : int(s) + delka]:
            kotvy = slot["kotvy"]
            if len(kotvy) == takt["dob"]:
                for b, a in enumerate(kotvy):
                    dalsi = kotvy[b + 1] if b + 1 < len(kotvy) else a + slot["sirky"][b]
                    xs.extend(a + i * (dalsi - a) / na_dobu for i in range(na_dobu))
            else:  # takt s vlastním počtem dob: rovnoměrně přes takt
                a = kotvy[0]
                xs.extend(a + i * (slot["do"] - a) / na_takt for i in range(na_takt))
    else:
        cary = [x0 + k * (x1 - x0) / delka for k in range(delka)]
        xs = [x0 + i * (x1 - x0) / pocet for i in range(pocet)]
    return {
        "od_slotu": s,
        "do_slotu": s + w,
        "xs": xs,
        "cary": cary,
        "po_dobach": po_dobach,
        "zuzeny": zuzeny,
    }


def rozvrhni_pruhy(polozky):
    """Rozdělí bloky pod jedním řádkem do pruhů. `polozky` musí mít `od_slotu`,
    `do_slotu`, `popisek_od` (levý okraj jmen strun) a `obsah_do` (pravý okraj
    posledního neprázdného políčka). Nepřekrývající se jdou vedle sebe."""
    pruhy = []
    for p in sorted(polozky, key=lambda p: p["od_slotu"]):
        for pruh in pruhy:
            if all(
                a["do_slotu"] <= p["od_slotu"] and a["obsah_do"] <= p["popisek_od"] for a in pruh
            ):
                pruh.append(p)
                break
        else:
            pruhy.append([p])
    return pruhy
