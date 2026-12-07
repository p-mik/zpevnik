"""Generuje PDF akordového zápisu, schéma 2 a 3 (viz
PC_zpevnik_akordovy_zapis_upravy.md, PC_zpevnik_akordy_v3_f1.md a
navazující opravy). Schéma 3 = schéma 2 + nepovinný `sekce[].typ`, podle
kterého se akordy barví (viz akordy_typy.py).

reportlab, NE weasyprint — ten by potřeboval systémové knihovny navíc v
Docker image. Fonty jsou přibalené v repu (zpevnik/fonts/, viz LICENSE.md
tam), žádné systémové — jinak by vzhled záležel na tom, co je zrovna
nainstalované na serveru. Celý dokument je v JetBrains Mono (Bold = akordy a
popisky, Regular = hlavička, Italic = neakordový text v buňce).

Kreslí se přímo přes nízkoúrovňové Canvas API (ne platypus/flowables) —
mřížka akordů s ručním umisťováním potřebuje přesnou kontrolu pozic.

ŘÁDEK = ŘÁDEK, s jedinou výjimkou. Jak je řádek napsaný v editoru, tak vyjde
v PDF — ledaže by při 4 taktech na řádek vyšel scale dokumentu pod
`MIN_SCALE_PRO_4_TAKTY`. Pak se CELÝ dokument (ať je mřížka v písni jednotná)
sází po 2 taktech: každý řádek se rozdělí po dvou, lichý zbytek je kratší
řádek. Jen v PDF — zápis ani editor se nemění (viz `rozvrzeni`).
Automat jde přebít polem `pdf_taktu_na_radek` (4 = nikdy nedělit, 2 = vždy).

ZAROVNÁNÍ DO MŘÍŽKY: šířka doby se neurčuje uvnitř taktu, ale pro každou
POZICI doby v řádku (0-based, napříč VŠEMI takty toho řádku) — je to max
potřebné šířky na téhle pozici ve všech řádcích, co na ni sahají (viz
`_sirky_pozic`). Taktové čáry jsou tak ve stejné svislici napříč CELÝM
DOKUMENTEM (mřížka je SPOLEČNÁ pro VŠECHNY řádky dokumentu, ne jen pro
jednu stránku — viz `vygeneruj_pdf`): takt na pozici (0..3) má všude
stejnou šířku. Kratší řádek prostě skončí dřív, pozice si šířku drží dál
pro ostatní řádky, co na ni sahají. Prázdná doba se nikdy nerozšiřuje
(jen nese tečku); obsazená se rozšíří, jen když by se do základní šířky
nevešel její akord (žádné lokální zmenšování písma, žádné přetékání do
sousední doby).

Stránka je A4 NA VÝŠKU — na pódiu je iPad na výšku a PDF na šířku se na něm
zmenšilo na šířku displeje, takže akordy vycházely malé. Dřív se na landscape
přešlo proto, že sdílená mřížka u husté písně srážela scale; tomu teď brání
mimo jiné to, že dlouhý text v jinak prázdném taktu mřížku neroztahuje.

TEXT PŘES CELÝ TAKT: buňka, která není akord (riff, `=…`, pokyn), a je v taktu
jediná neprázdná, nepřispívá do šířek pozic. Vejde se do šířky celého taktu
(jinak zmenší písmo, nakonec ořízne `…`) a tečky za ní v tom taktu se
nekreslí. Akordy a takty s víc obsazenými buňkami se chovají beze změny.

BEZ STRÁNKOVÁNÍ — dokument je VŽDY jedna souvislá stránka: šířka zůstává
pevná (A4 na výšku), ale VÝŠKA stránky se dopočítá podle obsahu (součet
výšek všech řádků/mezer, viz `_vyska_obsahu`), než se vůbec založí
Canvas. Scale se počítá jen ze ŠÍŘKY (`_najdi_scale`) — výška do něj
nijak nevstupuje, je to až důsledek. Dřívější stránkování podle výšky
(`_rozvrhni_stranky`) i s ním související hlídání osamoceného nadpisu
sekce na konci stránky (`_seskup_pro_zalomeni`) odpadají úplně — není
kam by se dalo zalomit.

SEKCE BEZ ŘÁDKŮ (`radky: []`, jen nadpis — typicky rozdělením editoru,
kdy se smaže úplně poslední takt) se v `_radky_s_metadaty` zploští na
položku typu "nadpis" místo "radek": kreslí se jen jméno sekce, žádná
mřížka. S `krat`/`poznamka` je to odkazovaná sekce (`2x` barvou typu a
šedá poznámka); po sobě jdoucí sekce bez řádků se sází hustě.

TAB POD ŘÁDKEM (`radky[].pod`): linky drobného šedého textu pod takty (shora
v pořadí dat), po dobách, ve svislici s akordem té doby (levý okraj jako
akord); `struna` v gutteru těsně před první taktovou čarou. Všechen tab má
JEDNU velikost písma. Šířky taktů neovlivňuje — delší text přeteče do
následujících prázdných dob téhož taktu, na konci taktu nebo před neprázdnou
dobou se ořízne s `…`.

TABOVÉ BLOKY (`sekce.taby[]`, geometrie v akordy_taby): `misto.typ` "takt" se
kreslí pod řádkem s kotevním taktem (pod `pod`), "blok" jako vlastní pruh mezi
řádky. Nestažený tab dělí políčka po dobách taktů nad sebou (levý okraj jako
akord), roztažený je dělí rovnoměrně. Stejná velikost písma jako `pod`, nic se
nezmenšuje a šířky mřížky tab neovlivňuje. Dokument bez tabů vychází beze změny.
"""

import io
import os

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .akordy_taby import kotva, pouzite_struny, rozloz_tab, rozvrhni_pruhy, texty_rady
from .akordy_typy import BARVA_INK, BARVA_SEDA as HEX_SEDA, normalizuj_pod, pod_ma_text
from .akordy_typy import barva_typu, efektivni_typ, rozloz_bunku

FONTS_DIR = os.path.join(os.path.dirname(__file__), "fonts")

FONT_AKORD = "JetBrainsMono-Bold"
FONT_POPISEK = "JetBrainsMono-Regular"
FONT_POPISEK_TUCNE = "JetBrainsMono-Bold"
FONT_NEAKORD = "JetBrainsMono-Italic"

_fonty_zaregistrovany = False


def _zaregistruj_fonty():
    global _fonty_zaregistrovany
    if _fonty_zaregistrovany:
        return
    for jmeno in (FONT_AKORD, FONT_POPISEK, FONT_NEAKORD):
        pdfmetrics.registerFont(TTFont(jmeno, os.path.join(FONTS_DIR, f"{jmeno}.ttf")))
    _fonty_zaregistrovany = True


# --- rozměry (body, A4 na výšku = 595 x 842) — svislé rozměry (výšky
# řádků, velikosti písma apod.) kalibrované na referenční
# africa_chord_chart.pdf (portrét), viz commit historie. VÝŠKA stránky se (na rozdíl od šířky)
# NEUKLÁDÁ jako konstanta — dokument je jedna souvislá stránka, jejíž
# výška se dopočítá z obsahu (viz `_vyska_obsahu`, `vygeneruj_pdf`). ---
SIRKA_STRANKY, _VYSKA_A4 = A4
OKRAJ = 30
SIRKA_GUTTERU = 70  # levý sloupec se sekcí
POCET_TAKTU_NA_RADEK = 4  # cíl: 4 takty VÝCHOZÍHO taktu na řádek
POCET_TAKTU_PRI_DELENI = 2  # hustá píseň, viz `rozvrzeni`
MIN_SCALE_PRO_4_TAKTY = 0.7  # pod tímhle scale se dělí na 2 takty
VYSKA_HLAVICKY = 95  # od horního OKRAJE po y, kde začíná obsah (viz kresli_hlavicku)

VYSKA_RADKU = 28  # výška řádku PŘI scale=1
MEZERA_RADKU_STEJNA_SEKCE = 4  # mezi dvěma řádky TÉŽE sekce
MEZERA_MEZI_SEKCEMI = 18  # mezi poslední řádkou jedné sekce a první další — ZNATELNĚ víc než
# MEZERA_RADKU_STEJNA_SEKCE, ať jsou sekce opticky oddělené (zvlášť důležité u sekce bez
# řádků, viz "nadpis" v _radky_s_metadaty — tam kromě samotného nadpisu nic jiného
# hranici sekce nenaznačuje, žádná mřížka)
MEZERA_PRO_BADGE = 11  # NAVÍC před řádkem, který má aspoň jeden takt s vlastním taktem
MEZERA_PRO_POD = 14  # NAVÍC pod řádkem s `pod` — první linka
POD_VYSKA_LINKY = 1.15  # násobek velikosti písma tabu, každá další linka
POD_ODSTUP_STRUNY = 4  # struna končí tolik před první taktovou čarou
POD_POMER_VELIKOSTI = 0.65  # násobek velikosti akordu
POD_BASELINE_OFFSET = 10.5  # pod spodní hranou řádku
POD_ODSAZENI = 3  # od taktové čáry
# --- tabové bloky ---
TAB_MEZERA_PRUHU = 5  # mezi dvěma pruhy tabů pod jedním řádkem
TAB_MEZERA_BLOKU = 6  # navíc kolem bloku mezi řádky
TAB_ODSAZENI_TEXTU = 5  # roztažený tab: text od čáry taktu
TAB_BARVA_CARY = "#C4C3BB"
KRAT_ODSAZENI = 8  # `2x` odkazované sekce od místa první taktové čáry
CHORD_BASELINE_OFFSET = 19  # od horního okraje řádkového pásu
SEKCE_BASELINE_OFFSET = 18
BADGE_NAD_RADKEM_OFFSET = 3  # badge sedí NAD y_radku (v mezeře navíc), ne v pásu samotném

VELIKOST_TITULKU = 26  # hlavička se scale NEŠKÁLUJE (viz _velikosti_hlavicky)
VELIKOST_INTERPRETA = 13
MEZERA_NAZEV_INTERPRET = 10
MEZERA_HLAVICKA_TAKT = 16  # nejmenší mezera mezi interpretem a tempem/taktem
VELIKOST_SEKCE = 11
VELIKOST_AKORDU = 17.5
VELIKOST_REPETICE_N = 16
VELIKOST_BADGE_TAKTU = 7
VELIKOST_VOLTA_CISLO = 8

# --- volta (bod 5 PC_zpevnik_akordy_ovladani.md) — hranatá závorka nad
# takty, kreslená ve STEJNÉ rezervované mezeře nad řádkem jako badge
# vlastního taktu (MEZERA_PRO_BADGE — "zvětši mezeru jako u označení
# vlastního taktu", viz zadání), jen v jejím HORNÍM pásmu, ať se
# nepotkává s badge textem (ten sedí blíž k y_radku, BADGE_NAD_RADKEM_OFFSET) ---
VOLTA_CARA_NAD_RADKEM_OFFSET = 9  # vodorovná čára závorky nad y_radku
VYSKA_VOLTA_NOHY = 6  # délka svislé "nohy" na koncích závorky
TLOUSTKA_VOLTY = 1.2
# "Žádná spodní hranice velikosti písma" — tohle NENÍ čitelnostní minimum,
# jen technická pojistka proti nulové/záporné velikosti.
TECHNICKY_MIN_VELIKOST = 1
TECHNICKY_MIN_SCALE = 0.02

TLOUSTKA_CARY = 0.8
TLOUSTKA_REPETICE = 2.2
TLOUSTKA_PRAVITKA = 1.2

BARVA_SEDA = (0.3, 0.3, 0.3)  # jen hlavička (interpret, takt/tempo)
BARVA_CERNA = (0, 0, 0)  # jen hlavička (název, pravítko)
# Tělo dokumentu: šedá = názvy sekcí, taktové čáry, repetice, volty, tečky
# prázdných dob, neakordový text (musí sedět s --akordy-seda ve frontendu).
BARVA_TELA_SEDA = HexColor(HEX_SEDA)

# Bas v akordu `X/Y`: zmenšený a posunutý dolů jako index.
BAS_POMER_VELIKOSTI = 0.6
BAS_POSUN_DOLU = 0.2  # násobek velikosti akordu
STOPKA_POLOMER = 1.5  # při VELIKOST_AKORDU, jinak úměrně
STOPKA_POD_BASELINE = 0.3  # násobek velikosti akordu

REZERVA_MEZI_AKORDY = 5  # mezera připočtená k šířce textu při rozšiřování doby

# --- rezervovaný prostor pro značky repetice (bod 1 PC_zpevnik_akordy_ovladani.md:
# značka konce/začátku repetice nesmí přepsat sousední akord) — stejný princip
# jako REZERVA_MEZI_AKORDY/_sirka_doby, jen navíc VŽDY na SDÍLENÉ pozici doby
# (viz _mezery_znacek_repetice), aby taktové čáry zůstaly v jedné svislici i
# u řádků bez vlastní repetice na dané pozici ---
SIRKA_ZNACKY_ZACATEK_REPETICE = 14  # čára + 2 tečky '|:' PŘED prvním taktem repetice
ODSTUP_ZNACKY_KONCE_OD_CARY = 8  # mezera mezi čárou ':|' a textem '×N'
# Tečky ':|' sahají 6,1 b DOVNITŘ poslední doby repetice (neškálují se) — tolik
# místa musí zbýt mezi koncem textu v té době a čárou.
ODSTUP_TEXTU_OD_KONCE_REPETICE = 7.5
ODSTUP_ZA_ZNACKOU_KONCE = 6  # mezera ZA '×N', než začne obsah dalšího taktu

def _efektivni_takt(takt_v_radku, takt_vychozi):
    return takt_v_radku.get("takt") or takt_vychozi


def _velikost_pro_text(text, font, dostupna_sirka, zakladni_velikost, min_velikost):
    """Zmenšuje TEXT LABELU (sekce, badge — ne akordy, viz zadání bod 5:
    lokální zmenšování akordů je zrušené), dokud se nevejde do dostupné
    šířky. Použito pro název sekce v gutteru: krátké (INTRO, SLOKA) se
    nezmenší vůbec, dlouhé nebo volně psané ano — gutter má pevnou šířku."""
    velikost = zakladni_velikost
    while velikost > min_velikost and pdfmetrics.stringWidth(text, font, velikost) > dostupna_sirka:
        velikost -= 0.5
    return max(velikost, min_velikost)


def _sirka_bunky(text, velikost):
    """Šířka obsahu buňky TAK, JAK SE SKUTEČNĚ KRESLÍ (bas zmenšený,
    neakordový text kurzívou, stopka `!` se nekreslí) — mřížka z ní počítá
    šířku doby, takže se nic nesmí měřit jinak, než se pak vykreslí."""
    r = rozloz_bunku(text)
    if r["druh"] == "prazdne":
        return 0.0
    if r["druh"] == "text":
        return pdfmetrics.stringWidth(r["text"], FONT_NEAKORD, velikost)
    if r["druh"] == "riff":
        return pdfmetrics.stringWidth(r["text"], FONT_AKORD, velikost)
    if r["druh"] == "akordy":
        mezera = pdfmetrics.stringWidth(" ", FONT_AKORD, velikost)
        return sum(_sirka_akordu(a, velikost) for a in r["akordy"]) + mezera * (len(r["akordy"]) - 1)
    return _sirka_akordu(r, velikost)


def _sirka_akordu(r, velikost, se_sipkou=True):
    sirka = pdfmetrics.stringWidth(r["akord"], FONT_AKORD, velikost)
    if r["bas"]:
        sirka += pdfmetrics.stringWidth("/" + r["bas"], FONT_AKORD, velikost * BAS_POMER_VELIKOSTI)
    elif r["akord2"]:
        # Dva akordy v jedné době (G#m7/D#m7): oba plnou velikostí.
        sirka += pdfmetrics.stringWidth("/" + r["akord2"], FONT_AKORD, velikost)
    if se_sipkou and r.get("sipka"):
        sirka += pdfmetrics.stringWidth(r["sipka"], FONT_AKORD, velikost)
    return sirka


def _kresli_bunku(c, text, x_stred, y_baseline, velikost, barva_akordu):
    """Akord barvou typu sekce (Bold), bas (čistý kořen za lomítkem) jako
    zmenšený index, druhý akord za lomítkem plnou velikostí, stopka jako
    tečka pod akordem; neakordový text šedou kurzívou. Prázdná buňka se
    kreslí jinde (tečka)."""
    r = rozloz_bunku(text)
    if r["druh"] == "prazdne":
        return
    if r["druh"] == "text":
        c.setFont(FONT_NEAKORD, velikost)
        c.setFillColor(BARVA_TELA_SEDA)
        c.drawCentredString(x_stred, y_baseline, r["text"])
        return
    if r["druh"] == "riff":
        c.setFont(FONT_AKORD, velikost)
        c.setFillColor(HexColor(barva_typu("jine")))
        c.drawCentredString(x_stred, y_baseline, r["text"])
        return
    c.setFillColor(barva_akordu)
    x = x_stred - _sirka_bunky(text, velikost) / 2
    mezera = pdfmetrics.stringWidth(" ", FONT_AKORD, velikost)
    for akord in r.get("akordy") or [r]:
        _kresli_akord(c, akord, x, y_baseline, velikost, barva_akordu)
        x += _sirka_akordu(akord, velikost) + mezera


def _kresli_akord(c, r, x_start, y_baseline, velikost, barva_akordu):
    c.setFont(FONT_AKORD, velikost)
    sirka_hlavni = pdfmetrics.stringWidth(r["akord"], FONT_AKORD, velikost)
    c.drawString(x_start, y_baseline, r["akord"])
    if r["akord2"]:
        # Druhý akord stejnou velikostí a barvou, mezi nimi "/".
        c.drawString(x_start + sirka_hlavni, y_baseline, "/" + r["akord2"])
    elif r["bas"]:
        c.setFont(FONT_AKORD, velikost * BAS_POMER_VELIKOSTI)
        c.drawString(
            x_start + sirka_hlavni,
            y_baseline - velikost * BAS_POSUN_DOLU,
            "/" + r["bas"],
        )
    sirka_bez_sipky = _sirka_akordu(r, velikost, se_sipkou=False)
    if r.get("sipka"):
        # Šipka (stopka / nechat znít) černě, ne barvou sekce.
        c.setFont(FONT_AKORD, velikost)
        c.setFillColor(HexColor(BARVA_INK))
        c.drawString(x_start + sirka_bez_sipky, y_baseline, r["sipka"])
        c.setFillColor(barva_akordu)
    if r["stopka"]:
        c.circle(
            x_start + sirka_bez_sipky / 2,
            y_baseline - velikost * STOPKA_POD_BASELINE,
            max(STOPKA_POLOMER * velikost / VELIKOST_AKORDU, 0.4),
            stroke=0,
            fill=1,
        )


def _sirka_doby(text, sirka_doby_zakladni, velikost_akordu):
    """Šířka JEDNÉ doby POTŘEBNÁ pro tenhle text — základní, pokud je
    prázdný nebo se do ní akord vejde, jinak přesně tak široká, aby akord
    i s rezervou sedl celý (akord nesmí zasahovat do sousední doby, žádné
    přetékání). Tohle je jen "kolik by tahle jedna buňka potřebovala" —
    výslednou šířku POZICE (v rámci stránky) počítá `_sirky_pozic`."""
    if not text:
        return sirka_doby_zakladni
    potrebna = _sirka_bunky(text, velikost_akordu) + REZERVA_MEZI_AKORDY
    return max(sirka_doby_zakladni, potrebna)


def _orez_tab(text, dostupna_sirka, velikost):
    """Text tabu v pevné velikosti; co se nevejde, nahradí `…`."""
    if pdfmetrics.stringWidth(text, FONT_POPISEK, velikost) <= dostupna_sirka:
        return text
    while text and pdfmetrics.stringWidth(text + "…", FONT_POPISEK, velikost) > dostupna_sirka:
        text = text[:-1]
    return text + "…"


def _rozloz_tab(doby, leve_okraje, konec, velikost, mezera):
    """[(x, text)] jednoho taktu tabu: `doby` texty, `leve_okraje` x každé doby,
    `konec` pravá mez taktu, `mezera` odstup před následující neprázdnou dobou."""
    vysledek = []
    for i, text in enumerate(doby):
        if not text:
            continue
        dalsi = next((j for j in range(i + 1, len(doby)) if doby[j]), None)
        mez = konec if dalsi is None else leve_okraje[dalsi] - mezera
        vysledek.append((leve_okraje[i], _orez_tab(text, mez - leve_okraje[i], velikost)))
    return vysledek


def _text_pod(text, dostupna_sirka, zakladni_velikost, font=FONT_POPISEK):
    """(text, velikost) do pevné šířky (text přes celý takt):
    zmenší písmo, a když nestačí ani nejmenší, ořízne s `…`. Šířku taktu NIKDY
    neovlivňuje."""
    velikost = _velikost_pro_text(
        text, font, dostupna_sirka, zakladni_velikost, TECHNICKY_MIN_VELIKOST
    )
    if pdfmetrics.stringWidth(text, font, velikost) <= dostupna_sirka:
        return text, velikost
    while text and pdfmetrics.stringWidth(text + "…", font, velikost) > dostupna_sirka:
        text = text[:-1]
    return text + "…", velikost


def _doba_pres_takt(bunky):
    """Index buňky, jejíž text smí zabrat celý takt (jediná neprázdná v taktu
    a není to akord), jinak None."""
    obsazene = [i for i, text in enumerate(bunky) if text]
    if len(obsazene) != 1 or rozloz_bunku(bunky[obsazene[0]])["druh"] not in ("riff", "text"):
        return None
    return obsazene[0]


def _flat_bunky_pro_mrizku(radek):
    """Jako `_flat_bunky`, ale text přes celý takt je prázdný — do šířek pozic
    nepřispívá."""
    bunky = []
    for t in radek["takty"]:
        i = _doba_pres_takt(t["bunky"])
        bunky.extend("" if j == i else text for j, text in enumerate(t["bunky"]))
    return bunky


def _kresli_text_pres_takt(c, text, stred_doby, levy, pravy, y_baseline, velikost):
    """Text drží na středu své doby, jen se posune/zmenší tak, aby se vešel mezi
    `levy` a `pravy` okraj taktu. Vrací (x_od, x_do) nakresleného textu."""
    r = rozloz_bunku(text)
    riff = r["druh"] == "riff"
    font = FONT_AKORD if riff else FONT_NEAKORD
    kreslit, velikost = _text_pod(r["text"], pravy - levy, velikost, font)
    sirka = pdfmetrics.stringWidth(kreslit, font, velikost)
    stred = min(max(stred_doby, levy + sirka / 2), pravy - sirka / 2)
    c.setFont(font, velikost)
    c.setFillColor(HexColor(barva_typu("jine")) if riff else BARVA_TELA_SEDA)
    c.drawCentredString(stred, y_baseline, kreslit)
    return stred - sirka / 2, stred + sirka / 2


def _velikosti_hlavicky(nazev, interpret, dostupna_sirka):
    """(velikost názvu, velikost interpreta). Plné velikosti, dokud se oboje
    vejde; delší se zmenší ve stejném poměru. Mezera mezi nimi se nemění."""
    sirka = pdfmetrics.stringWidth(nazev, FONT_POPISEK_TUCNE, VELIKOST_TITULKU)
    mezera = 0
    if interpret:
        sirka += pdfmetrics.stringWidth(interpret, FONT_POPISEK, VELIKOST_INTERPRETA)
        mezera = MEZERA_NAZEV_INTERPRET
    pomer = min(1.0, (dostupna_sirka - mezera) / sirka) if sirka else 1.0
    return VELIKOST_TITULKU * pomer, VELIKOST_INTERPRETA * pomer


def _linky_pod(polozka):
    """Linky tabu k vykreslení; [] když v `pod` není vůbec žádný text."""
    if polozka["typ"] != "radek":
        return []
    linky = normalizuj_pod(polozka["radek"].get("pod"), polozka["radek"]["takty"])
    if not (any(linka.get("struna") for linka in linky) or pod_ma_text(linky)):
        return []
    return linky


def _velikost_pod(velikost_akordu):
    return max(velikost_akordu * POD_POMER_VELIKOSTI, TECHNICKY_MIN_VELIKOST)


def _vyska_pod(polozka, scale):
    """Místo, které tab pod řádkem zabere navíc."""
    pocet = len(_linky_pod(polozka))
    if not pocet:
        return 0.0
    vyska_linky = _velikost_pod(VELIKOST_AKORDU * scale) * POD_VYSKA_LINKY
    return MEZERA_PRO_POD * scale + (pocet - 1) * vyska_linky


def _stred_doby(x_doba, sirka, p_abs, mezery):
    vlevo, vpravo = mezery[0].get(p_abs, 0.0), mezery[1].get(p_abs, 0.0)
    return x_doba + vlevo + (sirka - vlevo - vpravo) / 2


def _levy_okraj_doby(akord, stred, velikost_akordu):
    """Kde začíná text pod akordem: jako akord té doby (je na střed), bez
    akordu tam, kde by začínal jednopísmenný."""
    je_akord = rozloz_bunku(akord)["druh"] in ("akord", "akordy")
    return stred - _sirka_bunky(akord if je_akord else "C", velikost_akordu) / 2


def _sloty_mrizky(radek, pocet_taktu, mrizka):
    """Takty mřížky pro tabové bloky: nejdřív takty řádku, za nimi do
    `pocet_taktu` prázdné takty výchozí délky (kratší řádek, blok)."""
    sirky = mrizka["sirky_pozic"]
    takty = [t["bunky"] for t in radek["takty"]] if radek else []
    doplnit = [[""] * mrizka["dob"] for _ in range(pocet_taktu - len(takty))]
    sloty, x, p = [], mrizka["x0"], 0
    for i, bunky in enumerate(takty + doplnit):
        od, kotvy, sirky_dob = x, [], []
        for akord in bunky:
            sirka = sirky[p] if p < len(sirky) else mrizka["sirka_doby"]
            stred = _stred_doby(x, sirka, p, mrizka["mezery"])
            kotvy.append(_levy_okraj_doby(akord, stred, mrizka["velikost_akordu"]))
            sirky_dob.append(sirka)
            x += sirka
            p += 1
        # Prázdné takty, které by vyjely ze stránky, do mřížky nepatří.
        if i >= len(takty) and x > mrizka["x_max"] + 0.5:
            break
        sloty.append({"od": od, "do": x, "kotvy": kotvy, "sirky": sirky_dob})
    return sloty


def _poloz_tab(tab, sloty, lokalni_takt, mrizka):
    """Geometrie jednoho bloku + jména strun; None = prázdný tab."""
    struny = pouzite_struny(tab)
    if not struny:
        return None
    scale = mrizka["scale"]
    r = rozloz_tab(tab, sloty, lokalni_takt, mrizka["takt"], mrizka["zuzit"])
    if not r["po_dobach"]:
        r["xs"] = [x + TAB_ODSAZENI_TEXTU * scale for x in r["xs"]]
    # Jména strun před čárou na začátku tabu (= hranice taktu).
    popisek_do = r["cary"][0] - POD_ODSTUP_STRUNY * scale
    znak = mrizka["sirka_znaku"]
    konce = [
        r["xs"][i] + len(text) * znak for s in struny for i, text in enumerate(tab["mrizka"][s]) if text
    ]
    return {
        **r,
        "tab": tab,
        "struny": struny,
        "popisek_do": popisek_do,
        "popisek_od": popisek_do - znak,
        "obsah_do": max(konce),
    }


def _taby_polozek(polozky, mrizka):
    """Pro každou položku "radek": bloky před ní, pruhy tabů pod ní a bloky za
    ní. Klíč je index položky, jen když tam nějaký tab je."""
    vysledek = {}
    for i, polozka in enumerate(polozky):
        if polozka["typ"] != "radek" or not polozka["sekce"].get("taby"):
            continue
        radek, od_g, do_g = polozka["radek"], polozka["od_g"], polozka["do_g"]
        taktu = max(mrizka["taktu_na_radek"], len(radek["takty"]))
        sloty_radku = _sloty_mrizky(radek, taktu, mrizka)
        sloty_bloku = _sloty_mrizky(None, mrizka["taktu_na_radek"], mrizka)
        pod_taktem, pred, za = [], [], []
        for tab in polozka["sekce"]["taby"]:
            g = kotva(tab)
            if tab["misto"]["typ"] == "takt":
                if od_g <= g < do_g:
                    pod_taktem.append(_poloz_tab(tab, sloty_radku, g - od_g, mrizka))
            elif g == -1 and polozka["je_prvni_v_sekci"]:
                pred.append(_poloz_tab(tab, sloty_bloku, 0, mrizka))
            elif od_g <= g < do_g:
                za.append(_poloz_tab(tab, sloty_bloku, 0, mrizka))
        pruhy = rozvrhni_pruhy([p for p in pod_taktem if p])
        pred, za = [p for p in pred if p], [p for p in za if p]
        if pruhy or pred or za:
            vysledek[i] = {"pruhy": pruhy, "pred": pred, "za": za}
    return vysledek


def _vyska_linky_tabu(scale):
    return _velikost_pod(VELIKOST_AKORDU * scale) * POD_VYSKA_LINKY


def _vyska_bloku(blok, scale):
    return (
        MEZERA_PRO_POD * scale
        + (len(blok["struny"]) - 1) * _vyska_linky_tabu(scale)
        + TAB_MEZERA_BLOKU * scale
    )


def _vyska_pruhu(pruhy, scale):
    """Místo pod řádkem pro pruhy tabů."""
    if not pruhy:
        return 0.0
    linek = sum(max(len(p["struny"]) for p in pruh) for pruh in pruhy)
    return (
        MEZERA_PRO_POD * scale
        + (linek - 1) * _vyska_linky_tabu(scale)
        + (len(pruhy) - 1) * TAB_MEZERA_PRUHU * scale
    )


def _vyska_tabu(taby, scale):
    if not taby:
        return 0.0
    return _vyska_pruhu(taby["pruhy"], scale) + sum(
        _vyska_bloku(b, scale) for b in taby["pred"] + taby["za"]
    )


def _kresli_tab(c, polozeny, y_prvni, mrizka, zakryte_od=()):
    """Jeden blok; `y_prvni` = účaří horní struny. `zakryte_od` — x, kde začínají
    jména strun sousedů vpravo: pomlčky, které by pod nimi ležely, se vynechají."""
    scale = mrizka["scale"]
    velikost = _velikost_pod(mrizka["velikost_akordu"])
    vyska_linky = _vyska_linky_tabu(scale)
    tab, xs = polozeny["tab"], polozeny["xs"]

    c.setStrokeColor(HexColor(TAB_BARVA_CARY))
    c.setLineWidth(TLOUSTKA_CARY * 0.7)
    horni = y_prvni + velikost * 0.75
    dolni = y_prvni - (len(polozeny["struny"]) - 1) * vyska_linky - velikost * 0.15
    # Čára za jmény strun a taktové čáry na hranicích taktů (ne podle políček,
    # ať lícují s čarami akordů nad tabem).
    for x in polozeny["cary"]:
        c.line(x, dolni, x, horni)

    c.setFont(FONT_POPISEK, velikost)
    for i_struna, struna in enumerate(polozeny["struny"]):
        y = y_prvni - i_struna * vyska_linky
        c.setFillColor(BARVA_TELA_SEDA)
        c.drawRightString(polozeny["popisek_do"], y, struna)
        for i, text, pomlcka in texty_rady(tab["mrizka"][struna]):
            if pomlcka and any(
                xs[i] < od < xs[i] + 2 * mrizka["sirka_znaku"] or od <= xs[i] < od + mrizka["sirka_znaku"]
                for od in zakryte_od
            ):
                continue
            c.setFillColor(BARVA_TELA_SEDA if pomlcka else HexColor(BARVA_INK))
            c.drawString(xs[i], y, text)


def _kresli_pruhy(c, pruhy, y_dno, mrizka):
    """Pruhy tabů pod řádkem; `y_dno` = spodní hrana toho, co je nad nimi."""
    scale = mrizka["scale"]
    y = y_dno - POD_BASELINE_OFFSET * scale
    for pruh in pruhy:
        for i, polozeny in enumerate(pruh):
            _kresli_tab(c, polozeny, y, mrizka, [p["popisek_od"] for p in pruh[i + 1 :]])
        y -= max(len(p["struny"]) for p in pruh) * _vyska_linky_tabu(scale) + TAB_MEZERA_PRUHU * scale


def _kresli_bloky(c, bloky, y_horni, mrizka):
    """Bloky mezi řádky od `y_horni` dolů; vrací y pod posledním."""
    scale = mrizka["scale"]
    for blok in bloky:
        _kresli_tab(c, blok, y_horni - (POD_BASELINE_OFFSET + TAB_MEZERA_BLOKU / 2) * scale, mrizka)
        y_horni -= _vyska_bloku(blok, scale)
    return y_horni


def _mezera_za(polozky, i):
    """Mezera (při scale=1) za položkou `i`. Dvě po sobě jdoucí sekce bez
    řádků se sází hustě."""
    polozka = polozky[i]
    dalsi = polozky[i + 1] if i + 1 < len(polozky) else None
    husta = polozka["typ"] == "nadpis" and dalsi is not None and dalsi["typ"] == "nadpis"
    if husta or not polozka["je_posledni_v_sekci"]:
        return MEZERA_RADKU_STEJNA_SEKCE
    return MEZERA_MEZI_SEKCEMI


def _flat_bunky(radek):
    """Zploštěný seznam buněk celého řádku napříč VŠEMI jeho takty — to je
    "pozice doby v řádku" z modulového docstringu, na kterou navazuje
    zarovnání do mřížky (stejná pozice = stejná šířka ve všech řádcích,
    co na ni sahají)."""
    bunky = []
    for t in radek["takty"]:
        bunky.extend(t["bunky"])
    return bunky


def _pozice_zacatku_taktu(radek, index_taktu):
    """Flat pozice (index do _flat_bunky) první doby daného taktu v řádku."""
    return sum(len(t["bunky"]) for t in radek["takty"][:index_taktu])


def _sirky_pozic(radky, sirka_doby_zakladni, velikost_akordu):
    """Šířka KAŽDÉ POZICE doby v řádku — max potřebné šířky na téhle
    pozici mezi `radky` (viz modulový docstring — volající předává jen
    řádky JEDNÉ STRÁNKY, ne celý dokument). Vrací list délky nejdelšího
    řádku (v dobách); kratší řádky při vykreslování prostě použijí jen
    svůj prefix."""
    max_pozic = max((len(_flat_bunky(r)) for r in radky), default=0)
    sirky = [sirka_doby_zakladni] * max_pozic
    for radek in radky:
        for p, text in enumerate(_flat_bunky_pro_mrizku(radek)):
            sirky[p] = max(sirky[p], _sirka_doby(text, sirka_doby_zakladni, velikost_akordu))
    return sirky


def _mezery_znacek_repetice(polozky_radek, velikost_repetice_n):
    """Pro KAŽDOU pozici doby (flat index, stejné indexování jako
    `_sirky_pozic`/`_flat_bunky`) spočítá rezervovanou šířku VLEVO
    (začátek repetice, `|:` PŘED prvním taktem) a VPRAVO (konec
    repetice, `:|` + `×N` ZA posledním taktem) — viz zadání bod 1.
    `polozky_radek` jsou položky typu "radek" (viz `_radky_s_metadaty`)
    CELÉHO dokumentu (mřížka je sdílená pro celý dokument, ne po
    stránkách, viz modul docstring) — i řádek BEZ vlastní repetice na
    dané pozici dostane stejně širokou buňku, jinak by taktové čáry
    nebyly v jedné svislici.

    Repetice, co ZAČÍNÁ a KONČÍ na STEJNÉ pozici, nastat nemůže —
    repetice v jedné sekci se nesmí překrývat (viz `validate` v
    serializers.py), takže sousední repetice se vždycky liší aspoň o
    jeden takt a jejich pozice se nikdy nepotkají ve stejném indexu."""
    vlevo = {}
    vpravo = {}
    for polozka in polozky_radek:
        radek = polozka["radek"]
        sekce = polozka["sekce"]
        od_g, do_g = polozka["od_g"], polozka["do_g"]
        for rep in sekce.get("repetice", []):
            if od_g <= rep["od_taktu"] < do_g:
                takt_lok = rep["od_taktu"] - od_g
                p = _pozice_zacatku_taktu(radek, takt_lok)
                vlevo[p] = max(vlevo.get(p, 0.0), SIRKA_ZNACKY_ZACATEK_REPETICE)
            if od_g <= rep["do_taktu"] < do_g:
                takt_lok = rep["do_taktu"] - od_g
                p = _pozice_zacatku_taktu(radek, takt_lok) + len(radek["takty"][takt_lok]["bunky"]) - 1
                text = f"×{rep['krat']}"
                potreba = (
                    ODSTUP_ZNACKY_KONCE_OD_CARY
                    + pdfmetrics.stringWidth(text, FONT_POPISEK_TUCNE, velikost_repetice_n)
                    + ODSTUP_ZA_ZNACKOU_KONCE
                )
                vpravo[p] = max(vpravo.get(p, 0.0), potreba)
    return vlevo, vpravo


def _rozsir_pro_tecky_konce(sirky_pozic, polozky_radek, velikost_akordu):
    """Rozšíří poslední dobu repetice, jen když by její text zasahoval do
    teček ':|'. Text je v době vycentrovaný, takže odstup musí být na obou
    stranách. Prázdné a krátké buňky se nemění."""
    vysledek = list(sirky_pozic)
    for polozka in polozky_radek:
        radek = polozka["radek"]
        od_g, do_g = polozka["od_g"], polozka["do_g"]
        bunky = _flat_bunky_pro_mrizku(radek)
        for rep in polozka["sekce"].get("repetice", []):
            if not od_g <= rep["do_taktu"] < do_g:
                continue
            takt_lok = rep["do_taktu"] - od_g
            p = _pozice_zacatku_taktu(radek, takt_lok) + len(radek["takty"][takt_lok]["bunky"]) - 1
            if bunky[p]:
                potreba = _sirka_bunky(bunky[p], velikost_akordu) + 2 * ODSTUP_TEXTU_OD_KONCE_REPETICE
                vysledek[p] = max(vysledek[p], potreba)
    return vysledek


def _rozsir_sirky_pro_znacky(sirky_pozic, mezery_vlevo, mezery_vpravo):
    """Nová kopie `sirky_pozic` s přičtenými rezervami z
    `_mezery_znacek_repetice` — `sirky_pozic` samotné (výstup
    `_sirky_pozic`) zůstává nedotčené, ať se nemusí přepočítávat."""
    vysledek = list(sirky_pozic)
    for p, sirka in mezery_vlevo.items():
        if p < len(vysledek):
            vysledek[p] += sirka
    for p, sirka in mezery_vpravo.items():
        if p < len(vysledek):
            vysledek[p] += sirka
    return vysledek


def _najdi_scale(polozky_radek, sirka_obsahu, dob_vychozi, taktu_na_radek=POCET_TAKTU_NA_RADEK):
    """Iterativně najde největší `scale` (<=1), při kterém se nejširší
    řádek MEZI `polozky_radek` (počítaný přes sdílené šířky pozic, viz
    _sirky_pozic, ROZŠÍŘENÉ o rezervy pro značky repetice, viz
    _mezery_znacek_repetice) vejde do šířky stránky. Rozšíření dob
    závisí na velikosti písma, ta na scale — proto iterace, ne jeden
    výpočet. `polozky_radek` jsou položky typu "radek" (viz
    _radky_s_metadaty) — repetice indexují takty přes `sekce`/`od_g`/
    `do_g`, ne přes holý seznam řádků.

    Nejširší řádek = řádek s NEJVÍC pozicemi: šířky pozic (chordové i
    rezervy značek) jsou max/součet přes `polozky_radek`, takže součet
    za víc pozic je vždycky >= součet za míň pozic (všechny členy jsou
    kladné) — stačí sečíst CELÉ pole, není potřeba porovnávat řádek po
    řádku."""
    if not polozky_radek:
        return 1.0

    radky = [p["radek"] for p in polozky_radek]
    zakladni_sirka_doby_pri_1 = sirka_obsahu / (taktu_na_radek * dob_vychozi)
    scale = 1.0
    for _ in range(40):
        sirka_doby_zakladni = zakladni_sirka_doby_pri_1 * scale
        velikost_akordu = max(VELIKOST_AKORDU * scale, TECHNICKY_MIN_VELIKOST)
        velikost_repetice_n = max(VELIKOST_REPETICE_N * scale, TECHNICKY_MIN_VELIKOST)
        sirky_pozic = _sirky_pozic(radky, sirka_doby_zakladni, velikost_akordu)
        sirky_pozic = _rozsir_pro_tecky_konce(sirky_pozic, polozky_radek, velikost_akordu)
        mezery_vlevo, mezery_vpravo = _mezery_znacek_repetice(polozky_radek, velikost_repetice_n)
        sirky_pozic = _rozsir_sirky_pro_znacky(sirky_pozic, mezery_vlevo, mezery_vpravo)
        nejsirsi = sum(sirky_pozic)
        if nejsirsi <= sirka_obsahu + 0.01:
            break
        scale = max(scale * (sirka_obsahu / nejsirsi), TECHNICKY_MIN_SCALE)
    return scale


def _radky_s_metadaty(vsechny_sekce):
    """Zploští VŠECHNY řádky dokumentu (napříč sekcemi) do jednoho seznamu
    polozek s metadaty potřebnými pro vykreslení a stránkování — pořadí
    je zachované, takže řádky jedné sekce zůstávají pohromadě.

    Sekce BEZ řádků (`radky: []`, viz schéma) dostane jednu položku typu
    "nadpis" místo běžných položek typu "radek" — nese jen `sekce`, žádný
    `radek`/`od_g`/`do_g` (není co kreslit do mřížky ani co by repetice
    mohla indexovat). Je triviálně "první i poslední řádek" své sekce,
    takže dostane mezeru před i po jako normální osamocený řádek sekce."""
    polozky = []
    for sekce in vsechny_sekce:
        if not sekce["radky"]:
            polozky.append(
                {
                    "typ": "nadpis",
                    "sekce": sekce,
                    "je_prvni_v_sekci": True,
                    "je_posledni_v_sekci": True,
                }
            )
            continue
        globalni_takt_idx = 0
        pocet_radku_sekce = len(sekce["radky"])
        for i_radek, radek in enumerate(sekce["radky"]):
            pocet_taktu = len(radek["takty"])
            polozky.append(
                {
                    "typ": "radek",
                    "radek": radek,
                    "sekce": sekce,
                    "je_prvni_v_sekci": i_radek == 0,
                    "je_posledni_v_sekci": i_radek == pocet_radku_sekce - 1,
                    "od_g": globalni_takt_idx,
                    "do_g": globalni_takt_idx + pocet_taktu,
                }
            )
            globalni_takt_idx += pocet_taktu
    return polozky


def _ma_badge(radek):
    return any(t.get("takt") for t in radek["takty"])


def _volty_v_radku(sekce, od_g, do_g):
    """Volty sekce, které ZASAHUJÍ do rozsahu taktů [od_g, do_g) tohoto
    řádku — může jich být v jednom řádku i víc. Stejný způsob ořezání
    jako u repetice ve vygeneruj_pdf (seg_od/seg_do), jen tady stačí
    vědět JESTLI řádek zasahují, ne přesný rozsah (ten si spočte
    volající, co barvu/x-pozice skutečně kreslí)."""
    vysledek = []
    for volta in sekce.get("volty", []):
        seg_od = max(volta["od_taktu"], od_g)
        seg_do = min(volta["do_taktu"], do_g - 1)
        if seg_od <= seg_do:
            vysledek.append(volta)
    return vysledek


def _ma_navic_nad_radkem(polozka):
    """Potřebuje řádek REZERVOVANOU MEZERU navíc nad sebou (MEZERA_PRO_BADGE) —
    buď kvůli badge vlastního taktu, nebo kvůli hranaté závorce volty
    (zadání: "nad řádky s voltou zvětši mezeru, jako u označení
    vlastního taktu" — VĚDOMĚ stejný mechanismus, ne dva samostatné)."""
    if polozka["typ"] != "radek":
        return False
    radek = polozka["radek"]
    return _ma_badge(radek) or bool(_volty_v_radku(polozka["sekce"], polozka["od_g"], polozka["do_g"]))


def _vyska_obsahu(polozky, scale, taby=None):
    """Součet výšek VŠECH položek dokumentu (+ mezer mezi nimi + rezervy
    pro badge/voltu) PŘI daném `scale` — dokument je jedna souvislá
    stránka (viz modul docstring), takže tohle je přímo výška obsahu,
    podle které se dopočítá výška Canvasu. Mezera SE PŘIDÁVÁ jen MEZI
    položkami, ne za úplně poslední — za ní už nic nenásleduje, není co
    oddělovat (spodní okraj stránky řeší volající zvlášť). Položka typu
    "nadpis" (sekce bez řádků, viz _radky_s_metadaty) nemá badge/voltu a
    bere stejnou výšku jako běžný řádek — jen se do ní nekreslí mřížka,
    viz vygeneruj_pdf."""
    vyska_radku = VYSKA_RADKU * scale
    mezera_pro_badge = MEZERA_PRO_BADGE * scale
    celkem = 0.0
    posledni_index = len(polozky) - 1
    for i, polozka in enumerate(polozky):
        if _ma_navic_nad_radkem(polozka):
            celkem += mezera_pro_badge
        celkem += vyska_radku
        celkem += _vyska_pod(polozka, scale)
        celkem += _vyska_tabu((taby or {}).get(i), scale)
        if i < posledni_index:
            celkem += _mezera_za(polozky, i) * scale
    return celkem


def _rozdel_polozky(polozky, po_taktech):
    """Každou položku "radek" rozseká po `po_taktech` taktech. Takty si nesou
    svoje přepisy, `od_g`/`do_g` dál indexují takty sekce (repetice a volty se
    tak ořežou stejně jako u ručně zalomeného řádku), linky tabu se rozdělí
    spolu s takty."""
    vysledek = []
    for polozka in polozky:
        if polozka["typ"] != "radek":
            vysledek.append(polozka)
            continue
        takty = polozka["radek"]["takty"]
        linky = normalizuj_pod(polozka["radek"].get("pod"), takty)
        ma_text = pod_ma_text(linky)
        for od in range(0, len(takty), po_taktech):
            radek = {"takty": takty[od : od + po_taktech]}
            cast = [{**linka, "takty": linka["takty"][od : od + po_taktech]} for linka in linky]
            # Část bez jediného čísla by nesla jen osamělá jména strun.
            if pod_ma_text(cast) or (od == 0 and not ma_text and linky):
                radek["pod"] = cast
            od_g = polozka["od_g"] + od
            vysledek.append(
                {
                    **polozka,
                    "radek": radek,
                    "je_prvni_v_sekci": polozka["je_prvni_v_sekci"] and od == 0,
                    "je_posledni_v_sekci": polozka["je_posledni_v_sekci"]
                    and od + po_taktech >= len(takty),
                    "od_g": od_g,
                    "do_g": od_g + len(radek["takty"]),
                }
            )
    return vysledek


def rozvrzeni(akordy):
    """Jak se zápis vysází: `polozky`, `scale`, `taktu_na_radek`,
    `scale_4_takty` (kolik by vyšlo bez dělení) a `rucne` (počet taktů na řádek
    určil `pdf_taktu_na_radek`, ne automat)."""
    _zaregistruj_fonty()
    dob = akordy["takt"]["dob"]
    sirka_obsahu = SIRKA_STRANKY - 2 * OKRAJ - SIRKA_GUTTERU
    polozky = _radky_s_metadaty(akordy["sekce"])

    def scale_pro(polozky_dokumentu, taktu):
        radky = [p for p in polozky_dokumentu if p["typ"] == "radek"]
        return _najdi_scale(radky, sirka_obsahu, dob, taktu)

    taktu = POCET_TAKTU_NA_RADEK
    scale = scale_4_takty = scale_pro(polozky, taktu)
    volba = akordy.get("pdf_taktu_na_radek")
    delit = (
        volba == POCET_TAKTU_PRI_DELENI
        if volba
        else scale_4_takty < MIN_SCALE_PRO_4_TAKTY
    )
    if delit:
        taktu = POCET_TAKTU_PRI_DELENI
        polozky = _rozdel_polozky(polozky, taktu)
        scale = scale_pro(polozky, taktu)
    return {
        "polozky": polozky,
        "scale": scale,
        "scale_4_takty": scale_4_takty,
        "taktu_na_radek": taktu,
        "rucne": bool(volba),
    }


def vygeneruj_pdf(pisen, akordy):
    """`pisen` — instance Pisen (název, interpret). `akordy` — JSON prošlý
    přes AkordovyZapisSerializer (schéma 2 nebo 3). Vrací bytes hotového PDF."""
    _zaregistruj_fonty()

    takt_vychozi = akordy["takt"]
    dob_vychozi = takt_vychozi["dob"]
    hodnota_vychozi = takt_vychozi["hodnota"]
    tempo = akordy.get("tempo")

    sirka_obsahu = SIRKA_STRANKY - 2 * OKRAJ - SIRKA_GUTTERU
    x0 = OKRAJ + SIRKA_GUTTERU

    plan = rozvrzeni(akordy)
    polozky, scale = plan["polozky"], plan["scale"]

    # Výška stránky je funkcí OBSAHU (žádné stránkování, viz modul
    # docstring) — musí se spočítat PŘED založením Canvasu (pagesize se u
    # reportlab nedá změnit po vytvoření). Scale (ze šířky, viz
    # _najdi_scale) na výšku nijak nezávisí — počítá se tu jen proto, že
    # `_vyska_obsahu` ho potřebuje (větší scale = vyšší řádky).
    # Mřížka (scale i šířky pozic) je SPOLEČNÁ pro CELÝ dokument.
    # Položky typu "nadpis" (sekce bez řádků) do mřížky nepřispívají.
    polozky_radek = [p for p in polozky if p["typ"] == "radek"]
    sirka_doby_zakladni = (sirka_obsahu / (plan["taktu_na_radek"] * dob_vychozi)) * scale
    velikost_akordu = max(VELIKOST_AKORDU * scale, TECHNICKY_MIN_VELIKOST)
    velikost_repetice_n = max(VELIKOST_REPETICE_N * scale, TECHNICKY_MIN_VELIKOST)
    sirky_pozic = _sirky_pozic(
        [p["radek"] for p in polozky_radek], sirka_doby_zakladni, velikost_akordu
    )
    sirky_pozic = _rozsir_pro_tecky_konce(sirky_pozic, polozky_radek, velikost_akordu)
    mezery_vlevo, mezery_vpravo = _mezery_znacek_repetice(polozky_radek, velikost_repetice_n)
    sirky_pozic = _rozsir_sirky_pro_znacky(sirky_pozic, mezery_vlevo, mezery_vpravo)

    mrizka = {
        "x0": x0,
        "x_max": x0 + sirka_obsahu,
        "scale": scale,
        "takt": takt_vychozi,
        "dob": dob_vychozi,
        "taktu_na_radek": plan["taktu_na_radek"],
        "zuzit": plan["taktu_na_radek"] == POCET_TAKTU_PRI_DELENI,
        "sirky_pozic": sirky_pozic,
        "sirka_doby": sirka_doby_zakladni,
        "mezery": (mezery_vlevo, mezery_vpravo),
        "velikost_akordu": velikost_akordu,
        "sirka_znaku": pdfmetrics.stringWidth("0", FONT_POPISEK, _velikost_pod(velikost_akordu)),
    }
    taby = _taby_polozek(polozky, mrizka)

    if not polozky:
        vyska_stranky = _VYSKA_A4
    else:
        vyska_stranky = 2 * OKRAJ + VYSKA_HLAVICKY + _vyska_obsahu(polozky, scale, taby)

    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=(SIRKA_STRANKY, vyska_stranky))

    def kresli_hlavicku():
        # Hlavička se scale NEŠKÁLUJE; zmenší se jen název s interpretem,
        # když by narazily do tempa/taktu vpravo.
        y_baseline = vyska_stranky - OKRAJ - 28
        text_taktu = f"{dob_vychozi}/{hodnota_vychozi}"
        if tempo:
            # JetBrains Mono nemá ♩ (U+2669) — proto text místo značky.
            text_taktu = f"{tempo} BPM   ·   {text_taktu}"
        nazev = pisen.nazev.upper()
        velikost_nazvu, velikost_interpreta = _velikosti_hlavicky(
            nazev,
            pisen.interpret,
            SIRKA_STRANKY
            - 2 * OKRAJ
            - pdfmetrics.stringWidth(text_taktu, FONT_POPISEK, VELIKOST_INTERPRETA)
            - MEZERA_HLAVICKA_TAKT,
        )
        c.setFont(FONT_POPISEK_TUCNE, velikost_nazvu)
        c.setFillColorRGB(*BARVA_CERNA)
        c.drawString(OKRAJ, y_baseline, nazev)
        if pisen.interpret:
            x_interpret = OKRAJ + pdfmetrics.stringWidth(nazev, FONT_POPISEK_TUCNE, velikost_nazvu)
            c.setFont(FONT_POPISEK, velikost_interpreta)
            c.setFillColorRGB(*BARVA_SEDA)
            c.drawString(x_interpret + MEZERA_NAZEV_INTERPRET, y_baseline, pisen.interpret)

        c.setFont(FONT_POPISEK, VELIKOST_INTERPRETA)
        c.setFillColorRGB(*BARVA_SEDA)
        c.drawRightString(SIRKA_STRANKY - OKRAJ, y_baseline, text_taktu)

        y_pravitko = y_baseline - 12
        c.setStrokeColorRGB(*BARVA_CERNA)
        c.setLineWidth(TLOUSTKA_PRAVITKA)
        c.line(OKRAJ, y_pravitko, SIRKA_STRANKY - OKRAJ, y_pravitko)
        return vyska_stranky - OKRAJ - VYSKA_HLAVICKY

    if not polozky:
        kresli_hlavicku()
        c.showPage()
        c.save()
        return buffer.getvalue()

    velikost_sekce = max(VELIKOST_SEKCE * scale, TECHNICKY_MIN_VELIKOST)
    velikost_badge = max(VELIKOST_BADGE_TAKTU * scale, TECHNICKY_MIN_VELIKOST)
    velikost_volta_cislo = max(VELIKOST_VOLTA_CISLO * scale, TECHNICKY_MIN_VELIKOST)
    vyska_radku = VYSKA_RADKU * scale
    mezera_pro_badge = MEZERA_PRO_BADGE * scale
    chord_offset = CHORD_BASELINE_OFFSET * scale
    sekce_offset = SEKCE_BASELINE_OFFSET * scale
    badge_nad_radkem = BADGE_NAD_RADKEM_OFFSET * scale
    volta_cara_offset = VOLTA_CARA_NAD_RADKEM_OFFSET * scale
    volta_noha = VYSKA_VOLTA_NOHY * scale

    y = kresli_hlavicku()

    for i_polozka, polozka in enumerate(polozky):
        sekce = polozka["sekce"]

        if polozka["typ"] == "nadpis":
            # Sekce bez řádků: jen nadpis na vlastním řádku, stejný
            # styl jako nadpis normální sekce (viz níž) — žádná
            # mřížka, žádné takty, žádné repetice (schéma repetice na
            # sekci bez taktů nepřipouští).
            y_radku = y
            if sekce.get("nazev"):
                nazev_velky = sekce["nazev"].upper()
                velikost_nazvu = _velikost_pro_text(
                    nazev_velky,
                    FONT_POPISEK_TUCNE,
                    SIRKA_GUTTERU - 6,
                    velikost_sekce,
                    TECHNICKY_MIN_VELIKOST,
                )
                c.setFont(FONT_POPISEK_TUCNE, velikost_nazvu)
                c.setFillColor(BARVA_TELA_SEDA)
                c.drawString(OKRAJ, y_radku - sekce_offset, nazev_velky)

            x_odkaz = x0 + KRAT_ODSAZENI * scale
            y_baseline = y_radku - chord_offset
            if sekce.get("krat"):
                text_krat = f"{sekce['krat']}x"
                c.setFont(FONT_AKORD, velikost_akordu)
                c.setFillColor(HexColor(barva_typu(efektivni_typ(sekce))))
                c.drawString(x_odkaz, y_baseline, text_krat)
                x_odkaz += pdfmetrics.stringWidth(text_krat + " ", FONT_AKORD, velikost_akordu)
            if sekce.get("poznamka"):
                c.setFont(FONT_NEAKORD, velikost_akordu)
                c.setFillColor(BARVA_TELA_SEDA)
                c.drawString(x_odkaz, y_baseline, sekce["poznamka"])

            y -= vyska_radku + _mezera_za(polozky, i_polozka) * scale
            continue

        radek = polozka["radek"]
        od_g, do_g = polozka["od_g"], polozka["do_g"]
        volty_radku = _volty_v_radku(sekce, od_g, do_g)
        taby_radku = taby.get(i_polozka)

        # Bloky na začátku sekce: název sekce patří k nim, ne až k řádku pod.
        nazev_u_bloku = bool(taby_radku and taby_radku["pred"])
        if nazev_u_bloku:
            if sekce.get("nazev"):
                nazev_velky = sekce["nazev"].upper()
                c.setFont(
                    FONT_POPISEK_TUCNE,
                    _velikost_pro_text(
                        nazev_velky,
                        FONT_POPISEK_TUCNE,
                        SIRKA_GUTTERU - 16,
                        velikost_sekce,
                        TECHNICKY_MIN_VELIKOST,
                    ),
                )
                c.setFillColor(BARVA_TELA_SEDA)
                c.drawString(
                    OKRAJ, y - (POD_BASELINE_OFFSET + TAB_MEZERA_BLOKU / 2) * scale, nazev_velky
                )
            y = _kresli_bloky(c, taby_radku["pred"], y, mrizka)

        navic_pred_radkem = mezera_pro_badge if (_ma_badge(radek) or volty_radku) else 0
        y -= navic_pred_radkem
        y_radku = y

        if polozka["je_prvni_v_sekci"] and sekce.get("nazev") and not nazev_u_bloku:
            nazev_velky = sekce["nazev"].upper()
            velikost_nazvu = _velikost_pro_text(
                nazev_velky,
                FONT_POPISEK_TUCNE,
                SIRKA_GUTTERU - 6,
                velikost_sekce,
                TECHNICKY_MIN_VELIKOST,
            )
            c.setFont(FONT_POPISEK_TUCNE, velikost_nazvu)
            c.setFillColor(BARVA_TELA_SEDA)
            c.drawString(OKRAJ, y_radku - sekce_offset, nazev_velky)

        # --- takty a buňky ---
        barva_akordu = HexColor(barva_typu(efektivni_typ(sekce)))
        c.setStrokeColor(BARVA_TELA_SEDA)
        c.setLineWidth(TLOUSTKA_CARY)
        x = x0
        c.line(x, y_radku - vyska_radku, x, y_radku)
        pozice = 0
        for takt_v_radku in radek["takty"]:
            efektivni = _efektivni_takt(takt_v_radku, takt_vychozi)
            bunky = takt_v_radku["bunky"]
            sirky_dob = sirky_pozic[pozice : pozice + len(bunky)]
            sirka_taktu = sum(sirky_dob)

            if takt_v_radku.get("takt"):
                c.setFont(FONT_POPISEK, velikost_badge)
                c.setFillColor(BARVA_TELA_SEDA)
                c.drawString(
                    x + 2,
                    y_radku + badge_nad_radkem,
                    f"{efektivni['dob']}/{efektivni['hodnota']}",
                )

            # Text přes celý takt se kreslí jako první, ať se ví, které tečky
            # by zakryl.
            i_pres = _doba_pres_takt(bunky)
            rozsah_textu = None
            if i_pres is not None:
                posledni = pozice + len(bunky) - 1
                konci_repetice = any(
                    od_g <= rep["do_taktu"] < do_g
                    and _pozice_zacatku_taktu(radek, rep["do_taktu"] - od_g)
                    + len(radek["takty"][rep["do_taktu"] - od_g]["bunky"])
                    - 1
                    == posledni
                    for rep in sekce.get("repetice", [])
                )
                odstup = REZERVA_MEZI_AKORDY / 2
                levy = x + mezery_vlevo.get(pozice, 0.0) + odstup
                pravy = (
                    x
                    + sirka_taktu
                    - mezery_vpravo.get(posledni, 0.0)
                    - (ODSTUP_TEXTU_OD_KONCE_REPETICE if konci_repetice else odstup)
                )
                p_text = pozice + i_pres
                stred_doby = (
                    x
                    + sum(sirky_dob[:i_pres])
                    + mezery_vlevo.get(p_text, 0.0)
                    + (sirky_dob[i_pres] - mezery_vlevo.get(p_text, 0.0) - mezery_vpravo.get(p_text, 0.0))
                    / 2
                )
                rozsah_textu = _kresli_text_pres_takt(
                    c,
                    bunky[i_pres],
                    stred_doby,
                    levy,
                    pravy,
                    y_radku - chord_offset,
                    velikost_akordu,
                )

            x_doba = x
            for i_doba, (text, sirka_teto_doby) in enumerate(zip(bunky, sirky_dob)):
                # Pozice s rezervou pro značku repetice (viz
                # _mezery_znacek_repetice) nesmí akord/tečku centrovat
                # do CELÉ (rozšířené) šířky — to by posunulo obsah
                # do prostoru značky. Centruje se jen v PŮVODNÍ
                # ("přirozené") šířce, rezerva zůstává čistá na svojí
                # straně (vlevo pro začátek repetice, vpravo pro konec).
                p_abs = pozice + i_doba
                posun_vlevo = mezery_vlevo.get(p_abs, 0.0)
                posun_vpravo = mezery_vpravo.get(p_abs, 0.0)
                prirozena_sirka = sirka_teto_doby - posun_vlevo - posun_vpravo
                x_stred = x_doba + posun_vlevo + prirozena_sirka / 2
                zakryta = i_pres is not None and (
                    i_doba > i_pres or rozsah_textu[0] - 3 < x_stred < rozsah_textu[1] + 3
                )
                if i_doba == i_pres:
                    pass  # už nakresleno
                elif text:
                    _kresli_bunku(
                        c, text, x_stred, y_radku - chord_offset, velikost_akordu, barva_akordu
                    )
                elif not zakryta:
                    # Tečka vždy, kromě taktu s textem přes celý takt.
                    # Díky rozšiřování dob (bod 5) do ní teď nemá jak
                    # zasáhnout přetékající akord odjinud.
                    c.setFillColor(BARVA_TELA_SEDA)
                    c.circle(
                        x_stred,
                        y_radku - chord_offset + velikost_akordu * 0.32,
                        max(1.6 * scale, 0.6),
                        stroke=0,
                        fill=1,
                    )
                x_doba += sirka_teto_doby

            x += sirka_taktu
            pozice += len(bunky)
            c.line(x, y_radku - vyska_radku, x, y_radku)

        # --- repetice sekce, které zasahují do TOHOTO řádku ---
        for rep in sekce.get("repetice", []):
            seg_od = max(rep["od_taktu"], od_g)
            seg_do = min(rep["do_taktu"], do_g - 1)
            if seg_od > seg_do:
                continue
            kresli_konec = rep["do_taktu"] < do_g
            mezera_konce = 0.0
            if kresli_konec:
                do_v_radku = seg_do - od_g
                p_konec = (
                    _pozice_zacatku_taktu(radek, do_v_radku)
                    + len(radek["takty"][do_v_radku]["bunky"])
                    - 1
                )
                mezera_konce = mezery_vpravo.get(p_konec, 0.0)
            _kresli_repetici(
                c,
                x0=x0,
                y_radku=y_radku,
                vyska_radku=vyska_radku,
                sirky_pozic=sirky_pozic,
                radek=radek,
                od_v_radku=seg_od - od_g,
                do_v_radku=seg_do - od_g,
                kresli_zacatek=rep["od_taktu"] >= od_g,
                kresli_konec=kresli_konec,
                krat=rep["krat"],
                velikost_repetice_n=velikost_repetice_n,
                chord_offset=chord_offset,
                mezera_konce=mezera_konce,
            )

        # --- volty, které zasahují do TOHOTO řádku ---
        for volta in volty_radku:
            seg_od = max(volta["od_taktu"], od_g)
            seg_do = min(volta["do_taktu"], do_g - 1)
            volta_od_v_radku = seg_od - od_g
            volta_do_v_radku = seg_do - od_g
            # Volta smí (stejně jako repetice) přes víc řádků JEDNÉ
            # sekce — kresli_zacatek/kresli_konec (stejný vzor jako u
            # _kresli_repetici) řeší, jestli SKUTEČNÝ začátek/konec
            # volty padne zrovna do TOHOTO řádku, nebo jestli je to
            # jen pokračování/předěl přes zalomení řádku (tam se noha
            # závorky nekreslí, jen vodorovná čára pokračuje dál).
            kresli_zacatek = volta["od_taktu"] >= od_g
            kresli_konec = volta["do_taktu"] < do_g
            # Volta se může na svém začátku/konci potkat se sdílenou
            # pozicí, co má REZERVU pro značku repetice (viz
            # _mezery_znacek_repetice) — když volta končí přesně tam,
            # kde končí i repetice (běžný případ, viz zadání), musí
            # závorka skončit PŘED rezervou pro '×N', ne za ní (jinak
            # by vyjela až za konec repetice/přes okraj stránky).
            # Platí to jen tam, kde se skutečně kreslí odpovídající
            # konec — na pokračovací řádek by se rezerva odjinud
            # nesouvisejícím způsobem promítla do vodorovné čáry.
            posun_zacatku = 0.0
            if kresli_zacatek:
                p_zacatek_volty = _pozice_zacatku_taktu(radek, volta_od_v_radku)
                posun_zacatku = mezery_vlevo.get(p_zacatek_volty, 0.0)
            posun_konce = 0.0
            if kresli_konec:
                p_konec_volty = (
                    _pozice_zacatku_taktu(radek, volta_do_v_radku)
                    + len(radek["takty"][volta_do_v_radku]["bunky"])
                    - 1
                )
                posun_konce = mezery_vpravo.get(p_konec_volty, 0.0)
            _kresli_voltu(
                c,
                x0=x0,
                y_radku=y_radku,
                sirky_pozic=sirky_pozic,
                radek=radek,
                od_v_radku=volta_od_v_radku,
                do_v_radku=volta_do_v_radku,
                kresli_zacatek=kresli_zacatek,
                kresli_konec=kresli_konec,
                posun_zacatku=posun_zacatku,
                posun_konce=posun_konce,
                cislo=volta["cislo"],
                velikost_cisla=velikost_volta_cislo,
                volta_cara_offset=volta_cara_offset,
                volta_noha=volta_noha,
            )

        # --- tab pod řádkem ---
        velikost_tabu = _velikost_pod(velikost_akordu)
        for i_linka, linka in enumerate(_linky_pod(polozka)):
            y_linky = (
                y_radku
                - vyska_radku
                - POD_BASELINE_OFFSET * scale
                - i_linka * velikost_tabu * POD_VYSKA_LINKY
            )
            c.setFillColor(BARVA_TELA_SEDA)
            if linka.get("struna"):
                c.setFont(FONT_POPISEK, velikost_tabu)
                c.drawRightString(x0 - POD_ODSTUP_STRUNY * scale, y_linky, linka["struna"])
            x_takt = x0
            pozice_pod = 0
            for takt_v_radku, doby in zip(radek["takty"], linka["takty"]):
                bunky = takt_v_radku["bunky"]
                sirky_dob = sirky_pozic[pozice_pod : pozice_pod + len(bunky)]
                leve_okraje = []
                x_doba = x_takt
                for i_doba, (akord, sirka) in enumerate(zip(bunky, sirky_dob)):
                    stred = _stred_doby(x_doba, sirka, pozice_pod + i_doba, mrizka["mezery"])
                    leve_okraje.append(_levy_okraj_doby(akord, stred, velikost_akordu))
                    x_doba += sirka
                c.setFont(FONT_POPISEK, velikost_tabu)
                for x_text, text in _rozloz_tab(
                    doby,
                    leve_okraje,
                    x_takt + sum(sirky_dob) - POD_ODSAZENI * scale,
                    velikost_tabu,
                    POD_ODSAZENI * scale,
                ):
                    c.drawString(x_text, y_linky, text)
                x_takt += sum(sirky_dob)
                pozice_pod += len(bunky)
        y -= _vyska_pod(polozka, scale)

        # --- tabové bloky pod takty a za řádkem ---
        if taby_radku:
            _kresli_pruhy(c, taby_radku["pruhy"], y - vyska_radku, mrizka)
            y -= _vyska_pruhu(taby_radku["pruhy"], scale)
            y_za = _kresli_bloky(c, taby_radku["za"], y - vyska_radku, mrizka)
            y = y_za + vyska_radku

        y -= vyska_radku + _mezera_za(polozky, i_polozka) * scale

    c.showPage()
    c.save()
    return buffer.getvalue()


def _x_pozice_taktu(radek, sirky_pozic, index_taktu):
    """X offset (od začátku řádku) taktu na daném indexu — sečte SDÍLENÉ
    šířky pozic (viz _sirky_pozic) všech předchozích taktů TOHOTO řádku."""
    pozice_zacatku = _pozice_zacatku_taktu(radek, index_taktu)
    return sum(sirky_pozic[:pozice_zacatku])


def _kresli_repetici(
    c,
    x0,
    y_radku,
    vyska_radku,
    sirky_pozic,
    radek,
    od_v_radku,
    do_v_radku,
    kresli_zacatek,
    kresli_konec,
    krat,
    velikost_repetice_n,
    chord_offset,
    mezera_konce,
):
    """Tlustá čára + dvě tečky na začátku a konci rozsahu, ×N vpravo od
    konce. Rozsah je už OŘÍZNUTÝ na tenhle řádek (viz volající).

    Začátek (`x_zacatek`) se kreslí přesně na hranici taktu — rezerva
    pro `|:` (SIRKA_ZNACKY_ZACATEK_REPETICE) žije UVNITŘ šířky prvního
    taktu repetice (viz _mezery_znacek_repetice), takže samotná čára a
    tečky (na fixním `+4.5` odstupu) do ní spadnou samy, aniž by se
    tahle funkce musela starat o posun — akord/tečku v té buňce posouvá
    z cesty hlavní kreslicí smyčka (viz vygeneruj_pdf).

    Konec je JINAK: `×N` text má proměnlivou šířku (`krat` 2-16), a
    "svoje" místo je REZERVOVANÉ ZA hranicí posledního taktu repetice
    (`mezera_konce`, viz _mezery_znacek_repetice) — proto se `x_konec`
    (kam se kreslí čára/tečky/text) odsune o `mezera_konce` DOVNITŘ
    (doleva) od skutečné (rozšířené) hranice taktu, aby text skončil
    přesně na ní, ne za ní."""
    x_zacatek = x0 + _x_pozice_taktu(radek, sirky_pozic, od_v_radku)
    x_konec_hranice = x0 + _x_pozice_taktu(radek, sirky_pozic, do_v_radku + 1)
    x_konec = x_konec_hranice - mezera_konce
    y_tecka_horni = y_radku - vyska_radku * 0.35
    y_tecka_dolni = y_radku - vyska_radku * 0.65

    c.setStrokeColor(BARVA_TELA_SEDA)
    c.setLineWidth(TLOUSTKA_REPETICE)
    c.setFillColor(BARVA_TELA_SEDA)

    if kresli_zacatek:
        c.line(x_zacatek, y_radku - vyska_radku, x_zacatek, y_radku)
        c.circle(x_zacatek + 4.5, y_tecka_horni, 1.6, stroke=0, fill=1)
        c.circle(x_zacatek + 4.5, y_tecka_dolni, 1.6, stroke=0, fill=1)

    if kresli_konec:
        c.line(x_konec, y_radku - vyska_radku, x_konec, y_radku)
        c.circle(x_konec - 4.5, y_tecka_horni, 1.6, stroke=0, fill=1)
        c.circle(x_konec - 4.5, y_tecka_dolni, 1.6, stroke=0, fill=1)
        c.setFont(FONT_POPISEK_TUCNE, velikost_repetice_n)
        c.drawString(x_konec + ODSTUP_ZNACKY_KONCE_OD_CARY, y_radku - chord_offset, f"×{krat}")


def _kresli_voltu(
    c,
    x0,
    y_radku,
    sirky_pozic,
    radek,
    od_v_radku,
    do_v_radku,
    kresli_zacatek,
    kresli_konec,
    posun_zacatku,
    posun_konce,
    cislo,
    velikost_cisla,
    volta_cara_offset,
    volta_noha,
):
    """Hranatá závorka nad takty volty — vodorovná čára v rezervované
    mezeře nad řádkem (viz _ma_navic_nad_radkem), svislá "noha" VLEVO
    jen když SKUTEČNÝ začátek volty padne do tohoto řádku, VPRAVO jen
    tehdy A NAVÍC jen když volta NENÍ číslo 1. Zadání: "otevřená vpravo
    u volty 1, zavřená u poslední" — u dvojice prima/secunda je "volta
    1" a "poslední volta" vždycky přesně tahle dvě čísla (1 a 2), takže
    pravidlo zobecňujeme na STANDARDNÍ notační konvenci pro 3./4. konec:
    číslo 1 je vždycky otevřené (spoléhá na sousední konec repetice),
    KAŽDÉ DALŠÍ číslo (2, 3, 4) je uzavřené ze všech stran — ne jen to
    nejvyšší. Rozsah je už OŘÍZNUTÝ na tenhle řádek (viz volající) —
    `kresli_zacatek`/`kresli_konec` (stejný vzor jako _kresli_repetici)
    řeší volty PŘES VÍC ŘÁDKŮ jedné sekce (schéma to dovoluje stejně
    jako u repetice): na řádku, kde volta jen POKRAČUJE (nezačíná ani
    nekončí tam), se kreslí jen vodorovná čára, bez nohy a bez čísla.

    `posun_zacatku`/`posun_konce` (viz volající, jen když se odpovídající
    konec skutečně kreslí) odsunou závorku DOVNITŘ, když se potká se
    sdílenou pozicí, co má rezervu pro značku repetice
    (_mezery_znacek_repetice) — jinak by závorka končila/začínala AŽ ZA
    touhle rezervou, ne na hranici taktu."""
    x_zacatek = x0 + _x_pozice_taktu(radek, sirky_pozic, od_v_radku) + posun_zacatku
    x_konec = x0 + _x_pozice_taktu(radek, sirky_pozic, do_v_radku + 1) - posun_konce
    y_cara = y_radku + volta_cara_offset
    y_noha_dolu = y_cara - volta_noha

    c.setStrokeColor(BARVA_TELA_SEDA)
    c.setLineWidth(TLOUSTKA_VOLTY)
    if kresli_zacatek:
        c.line(x_zacatek, y_noha_dolu, x_zacatek, y_cara)
    c.line(x_zacatek, y_cara, x_konec, y_cara)
    if kresli_konec and cislo != 1:
        c.line(x_konec, y_noha_dolu, x_konec, y_cara)

    if kresli_zacatek:
        c.setFont(FONT_POPISEK_TUCNE, velikost_cisla)
        c.setFillColor(BARVA_TELA_SEDA)
        c.drawString(x_zacatek + 2, y_cara + 1, f"{cislo}.")
