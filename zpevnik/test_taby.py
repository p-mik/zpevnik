"""Tabové bloky: validace, posuny kotev a PDF."""

import json
import os
import re
from unittest import mock

from django.test import SimpleTestCase
from reportlab.pdfgen.canvas import Canvas

from . import akordy_taby
from .akordy_pdf import FONT_POPISEK, rozvrzeni, vygeneruj_pdf
from .import_musicxml import parsuj_musicxml
from .models import Pisen
from .serializers import AkordovyZapisSerializer

KOREN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAKT = {"dob": 4, "hodnota": 4}
POMLCKA = akordy_taby.POMLCKA


def tab(id="t1", nastroj="kyt", deleni=8, delka=1, noty=None, misto=None, sirka=None):
    """`noty` = {struna: {index políčka: text}}."""
    pocet = akordy_taby.pocet_policek(TAKT, deleni, delka)
    mrizka = {s: [""] * pocet for s in akordy_taby.NASTROJE[nastroj]}
    for struna, hodnoty in (noty or {}).items():
        for i, text in hodnoty.items():
            mrizka[struna][i] = text
    vysledek = {"id": id, "nastroj": nastroj, "deleni": deleni, "delka": delka, "mrizka": mrizka}
    if misto is not None:
        vysledek["misto"] = misto
    if sirka is not None:
        vysledek["sirka"] = sirka
    return vysledek


def pod_taktem(g):
    return {"typ": "takt", "takt": g}


def blok(g):
    return {"typ": "blok", "po_taktu": g}


def dokument(taby=None, radky=1, taktu=4, akordy=("C", "G", "D", "E"), **dalsi):
    sekce = {
        "nazev": "Sloka",
        "radky": [{"takty": [{"bunky": list(akordy)} for _ in range(taktu)]} for _ in range(radky)],
        "repetice": [],
        "volty": [],
    }
    if taby is not None:
        sekce["taby"] = taby
    return {"schema": 3, "takt": dict(TAKT), "sekce": [sekce], **dalsi}


def over(data):
    serializer = AkordovyZapisSerializer(data=data)
    ok = serializer.is_valid()
    return ok, serializer.validated_data if ok else serializer.errors


def nakresli(data):
    """[(x, y, text, font, velikost)] ze všech drawString/drawRightString
    a výška stránky."""
    zaznam = []
    set_font = Canvas.setFont

    def font(c, jmeno, velikost, *a):
        c._test_font = (jmeno, velikost)
        set_font(c, jmeno, velikost, *a)

    def text(c, x, y, s, *a):
        zaznam.append((x, y, s, *c._test_font))

    with mock.patch.object(Canvas, "setFont", font), mock.patch.object(
        Canvas, "drawString", text
    ), mock.patch.object(Canvas, "drawRightString", text):
        pdf = vygeneruj_pdf(Pisen(nazev="x"), data)
    vyska = float(re.search(rb"/MediaBox \[ 0 0 [\d.]+ ([\d.]+) \]", pdf).group(1))
    return zaznam, vyska


def najdi(zaznam, text):
    return [z for z in zaznam if z[2] == text]


def jeden(zaznam, text):
    [nalez] = najdi(zaznam, text)
    return nalez


class SerializerTabuTests(SimpleTestCase):
    def test_dokument_bez_tabu_beze_zmeny(self):
        data = dokument()
        ok, vysledek = over(data)
        self.assertTrue(ok, vysledek)
        self.assertNotIn("odlozene_taby", vysledek)
        self.assertNotIn("taby", vysledek["sekce"][0])

    def test_prazdne_seznamy_se_zahodi(self):
        ok, vysledek = over(dokument([], odlozene_taby=[]))
        self.assertTrue(ok, vysledek)
        self.assertNotIn("odlozene_taby", vysledek)
        self.assertNotIn("taby", vysledek["sekce"][0])

    def test_platne_taby(self):
        noty = {"A": {0: "12", 1: "h", 3: "x"}}
        data = dokument(
            [
                tab("a", noty=noty, misto=pod_taktem(3), sirka=16),
                tab("b", "b4", 16, 2, misto=blok(-1)),
            ],
            odlozene_taby=[tab("c", "b5")],
        )
        ok, vysledek = over(data)
        self.assertTrue(ok, vysledek)
        ulozene = json.loads(json.dumps(vysledek))
        self.assertEqual(ulozene["sekce"][0]["taby"], data["sekce"][0]["taby"])
        self.assertEqual(ulozene["odlozene_taby"], data["odlozene_taby"])

    def assert_neplatny(self, **kw):
        t = tab(misto=pod_taktem(0))
        t.update(kw)
        self.assertFalse(over(dokument([t]))[0], kw)

    def test_neplatny_tvar(self):
        t = tab()
        self.assert_neplatny(nastroj="ukulele")
        self.assert_neplatny(deleni=12)
        self.assert_neplatny(delka=5)
        self.assert_neplatny(id="")
        self.assert_neplatny(mrizka={s: r for s, r in t["mrizka"].items() if s != "e"})
        self.assert_neplatny(mrizka={s: r[:-1] for s, r in t["mrizka"].items()})
        for spatne in ("25", "q", "1234", "C"):
            self.assert_neplatny(mrizka={**t["mrizka"], "A": [spatne] + [""] * 7})

    def test_rozsah_sirky(self):
        for sirka, plati in ((8, True), (12, True), (32, True), (4, False), (36, False), (10, False)):
            ok, chyby = over(dokument([tab(misto=pod_taktem(0), sirka=sirka)]))
            self.assertEqual(ok, plati, (sirka, chyby))
        self.assertFalse(over(dokument([tab(delka=2, misto=pod_taktem(0), sirka=8)]))[0])

    def test_misto(self):
        for misto, plati in (
            (pod_taktem(3), True),
            (pod_taktem(4), False),
            (pod_taktem(-1), False),
            (blok(-1), True),
            (blok(4), False),
            ({"typ": "takt"}, False),
            (None, False),
        ):
            self.assertEqual(over(dokument([tab(misto=misto)]))[0], plati, misto)

    def test_sekce_bez_radku_nesmi_mit_taby(self):
        self.assertFalse(over(dokument([tab(misto=blok(-1))], radky=0))[0])

    def test_odlozeny_nesmi_mit_misto(self):
        self.assertFalse(over(dokument(odlozene_taby=[tab(misto=pod_taktem(0))]))[0])

    def test_unikatni_id_a_nejvys_60(self):
        self.assertFalse(over(dokument([tab("a", misto=pod_taktem(0))], odlozene_taby=[tab("a")]))[0])
        self.assertTrue(over(dokument(odlozene_taby=[tab(f"t{i}") for i in range(60)]))[0])
        self.assertFalse(over(dokument(odlozene_taby=[tab(f"t{i}") for i in range(61)]))[0])

    def test_osminova_doba_ma_polovinu_policek(self):
        self.assertEqual(akordy_taby.pocet_policek({"dob": 6, "hodnota": 8}, 8, 1), 6)
        self.assertEqual(akordy_taby.pocet_policek({"dob": 6, "hodnota": 8}, 16, 2), 24)
        self.assertEqual(akordy_taby.pocet_policek(TAKT, 16, 1), 16)


class KotvyTabuTests(SimpleTestCase):
    """Stejná sada případů jako frontend/src/akordy/taby.test.js."""

    def setUp(self):
        cesta = os.path.join(KOREN, "tests", "fixtures", "akordy_taby_kotvy.json")
        with open(cesta, encoding="utf-8") as f:
            self.pripady = json.load(f)

    def test_vlozeni(self):
        for p in self.pripady["vlozeni"]:
            self.assertEqual(
                akordy_taby.po_vlozeni_taktu(p["taby"], p["index"]), p["vysledek"], p["nazev"]
            )

    def test_smazani(self):
        for p in self.pripady["smazani"]:
            zustavaji, odlozene = akordy_taby.po_smazani_taktu(p["taby"], p["index"], p["zbyva"])
            self.assertEqual((zustavaji, odlozene), (p["zustavaji"], p["odlozene"]), p["nazev"])

    def test_rozdeleni_a_spojeni(self):
        for p in self.pripady["rozdeleni"]:
            self.assertEqual(
                akordy_taby.rozdel_taby(p["taby"], p["hranice"]),
                (p["horni"], p["dolni"]),
                p["nazev"],
            )
        for p in self.pripady["spojeni"]:
            self.assertEqual(
                akordy_taby.spoj_taby(p["horni"], p["dolni"], p["taktu_horni"]),
                p["vysledek"],
                p["nazev"],
            )

    def test_duplikace(self):
        for p in self.pripady["duplikace"]:
            nova = iter(["n1", "n2"])
            self.assertEqual(
                akordy_taby.duplikuj_taby(p["taby"], lambda: next(nova)), p["vysledek"], p["nazev"]
            )


class PdfTabuTests(SimpleTestCase):
    def test_jen_pouzite_struny_a_mezi_nimi(self):
        zaznam, _ = nakresli(dokument([tab(noty={"A": {0: "5"}, "G": {2: "7"}}, misto=pod_taktem(0))]))
        jmena = [z[2] for z in zaznam if z[2] in ("e", "H", "G", "D", "A", "E") and z[3] == FONT_POPISEK]
        self.assertEqual(jmena, ["G", "D", "A"])

    def test_prazdny_tab_se_nekresli(self):
        zaznam, vyska = nakresli(dokument([tab(misto=pod_taktem(0))]))
        self.assertEqual(najdi(zaznam, POMLCKA), [])
        self.assertEqual(vyska, nakresli(dokument())[1])

    def test_jedna_velikost_pisma(self):
        # Dlouhý akord roztahuje mřížku; velikost tabu to nesmí změnit lokálně.
        data = dokument(
            [
                tab("a", noty={"A": {0: "11", 1: "13"}}, misto=pod_taktem(0)),
                tab("b", deleni=16, noty={"D": {5: "14"}}, misto=pod_taktem(1), sirka=24),
                tab("c", "b4", noty={"E": {0: "21"}}, misto=blok(0)),
            ],
            akordy=("G#maj7sus4/D#m7", "", "", ""),
        )
        zaznam, _ = nakresli(data)
        velikosti = {z[4] for z in zaznam if z[2] in ("11", "13", "14", "21", POMLCKA)}
        self.assertEqual(len(velikosti), 1)
        scale = rozvrzeni(data)["scale"]
        self.assertAlmostEqual(velikosti.pop(), 17.5 * scale * 0.65)

    def test_pomlcky_a_dvouciferne_cislo(self):
        zaznam, _ = nakresli(dokument([tab("a", "b4", noty={"A": {0: "12", 4: "3"}}, misto=pod_taktem(0))]))
        # 8 políček: 2 čísla, políčko za "12" bez pomlčky → 5 pomlček.
        self.assertEqual(len(najdi(zaznam, POMLCKA)), 5)

    def test_nestazeny_tab_sedi_na_zacatky_dob(self):
        # Druhý řádek rozšíří 2. dobu; tab musí sedět pod akordy i tak.
        data = dokument(
            [tab(noty={"A": {0: "1", 2: "2", 4: "3", 6: "4"}}, misto=pod_taktem(0))],
            akordy=("C", "G", "D", "E"),
        )
        data["sekce"][0]["radky"].append({"takty": [{"bunky": ["", "Abmaj7sus4/Gb", "", ""]}]})
        zaznam, _ = nakresli(data)
        for cislo, akord in zip("1234", "CGDE"):
            x_akordu = najdi(zaznam, akord)[0][0]
            self.assertAlmostEqual(jeden(zaznam, cislo)[0], x_akordu, places=4, msg=akord)

    def test_tab_pres_dva_takty_sedi_i_pod_druhym(self):
        data = dokument([tab(delka=2, noty={"A": {0: "1", 8: "2"}}, misto=pod_taktem(1))])
        zaznam, _ = nakresli(data)
        akordy_c = sorted(z[0] for z in najdi(zaznam, "C"))
        self.assertAlmostEqual(jeden(zaznam, "1")[0], akordy_c[1], places=4)
        self.assertAlmostEqual(jeden(zaznam, "2")[0], akordy_c[2], places=4)

    def test_roztazeny_tab_ma_rovnomerna_policka_pres_dva_takty(self):
        data = dokument([tab(noty={"A": {i: str(i) for i in range(1, 8)}}, misto=pod_taktem(0), sirka=16)])
        zaznam, _ = nakresli(data)
        xs = [jeden(zaznam, str(i))[0] for i in range(1, 8)]
        kroky = {round(b - a, 3) for a, b in zip(xs, xs[1:])}
        self.assertEqual(len(kroky), 1)
        druhy_takt = sorted(z[0] for z in najdi(zaznam, "C"))[1]
        self.assertGreater(xs[-1], druhy_takt + 4 * kroky.pop() / 2)

    def test_u_konce_radku_se_posune_doleva(self):
        data = dokument([tab(noty={"A": {0: "1"}}, misto=pod_taktem(3), sirka=16)])
        zaznam, _ = nakresli(data)
        treti_takt = sorted(z[0] for z in najdi(zaznam, "C"))[2]
        self.assertLess(abs(jeden(zaznam, "1")[0] - treti_takt), 12)

    def test_prekryvajici_pod_sebou_ostatni_vedle(self):
        def ys(druhy_takt):
            data = dokument(
                [
                    tab("a", delka=2, noty={"A": {0: "1"}}, misto=pod_taktem(0)),
                    tab("b", noty={"A": {0: "2"}}, misto=pod_taktem(druhy_takt)),
                ]
            )
            zaznam, vyska = nakresli(data)
            return jeden(zaznam, "1")[1], jeden(zaznam, "2")[1], vyska

        y1, y2, vyska_pod_sebou = ys(1)
        self.assertLess(y2, y1)
        y1, y2, vyska_vedle = ys(2)
        self.assertEqual(y1, y2)
        self.assertLess(vyska_vedle, vyska_pod_sebou)

    def test_blok_mezi_radky_a_na_zacatku_sekce(self):
        def ys(po_taktu):
            data = dokument([tab(noty={"A": {0: "7"}}, misto=blok(po_taktu))], radky=2)
            zaznam, _ = nakresli(data)
            return jeden(zaznam, "7"), [z[1] for z in najdi(zaznam, "C")], zaznam

        cislo, y_akordu, zaznam = ys(1)
        prvni, druhy = max(y_akordu), min(y_akordu)
        self.assertTrue(druhy < cislo[1] < prvni)
        # Začíná u prvního taktu mřížky.
        self.assertAlmostEqual(cislo[0], min(z[0] for z in najdi(zaznam, "C")), places=4)

        cislo, y_akordu, zaznam = ys(-1)
        self.assertGreater(cislo[1], max(y_akordu))
        self.assertGreater(jeden(zaznam, "SLOKA")[1], max(y_akordu))

    def test_taby_nemeni_mrizku_ani_scale(self):
        bez = dokument(radky=2)
        s = dokument([tab(noty={"A": {0: "7"}}, misto=pod_taktem(0), sirka=32)], radky=2)
        self.assertEqual(rozvrzeni(s)["scale"], rozvrzeni(bez)["scale"])
        z_bez, vyska_bez = nakresli(bez)
        z_s, vyska_s = nakresli(s)
        self.assertEqual([z[0] for z in najdi(z_bez, "C")], [z[0] for z in najdi(z_s, "C")])
        self.assertGreater(vyska_s, vyska_bez)

    def test_deleni_po_dvou_taktech_zuzi_na_zbytek_radku(self):
        data = dokument(
            [tab(delka=2, noty={"A": {0: "1", 15: "2"}}, misto=pod_taktem(1))],
            pdf_taktu_na_radek=2,
        )
        zaznam, _ = nakresli(data)
        prvni, posledni = jeden(zaznam, "1"), jeden(zaznam, "2")
        self.assertEqual(prvni[1], posledni[1])
        akordy_c = [z for z in najdi(zaznam, "C")]
        takt_2, takt_3 = akordy_c[1], akordy_c[2]
        self.assertGreater(prvni[1], takt_3[1])  # zůstal u prvního (zkráceného) řádku
        sirka_taktu = takt_2[0] - akordy_c[0][0]
        self.assertLess(posledni[0], takt_2[0] + sirka_taktu)


class RegreseBezTabuTests(SimpleTestCase):
    """Rozměr stránky a scale dokumentů bez tabů jako před tabovými bloky."""

    OCEKAVANE = {
        "akordy_ukazka_v3": (0.8294, 1040.815),
        "akordy_ukazka_f2": (0.7903, 551.8067),
        "africa_moises": (1.0, 1783.0),
    }

    def nacti(self, jmeno):
        if jmeno == "africa_moises":
            with open(os.path.join(KOREN, "tests", "fixtures", f"{jmeno}.musicxml"), "rb") as f:
                data = parsuj_musicxml(f)["akordy"]
        else:
            with open(os.path.join(KOREN, "zpevnik", "fixtures", f"{jmeno}.json"), encoding="utf-8") as f:
                data = json.load(f)
        for sekce in data["sekce"]:
            sekce.setdefault("repetice", [])
            sekce.setdefault("volty", [])
        return data

    def test_rozmery_a_scale(self):
        for jmeno, (scale, vyska) in self.OCEKAVANE.items():
            data = self.nacti(jmeno)
            self.assertAlmostEqual(rozvrzeni(data)["scale"], scale, places=4, msg=jmeno)
            self.assertAlmostEqual(nakresli(data)[1], vyska, places=3, msg=jmeno)
