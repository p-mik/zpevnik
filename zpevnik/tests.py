import io
import json
import os
import re
import shutil
import tempfile
from io import StringIO
from urllib.parse import unquote

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from pypdf import PdfReader, PdfWriter
from rest_framework import status
from rest_framework.test import APIClient

from .apps import zkontroluj_servirovani_souboru
from .models import (
    Anotace,
    Pisen,
    PolozkaSetlistu,
    PolozkaZpevniku,
    Setlist,
    Slozka,
    VerzePisne,
    Zpevnik,
)
from .serializers import AkordovyZapisSerializer

# Minimální, ale platné PDF (rozhodují úvodní magic bytes "%PDF-").
PDF_OBSAH = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n%%EOF\n"


def pdf_upload(nazev="noty.pdf", obsah=PDF_OBSAH):
    return SimpleUploadedFile(nazev, obsah, content_type="application/pdf")


def vicestrankove_pdf_bytes(pocet_stran):
    """Skutečně platné PDF (na rozdíl od PDF_OBSAH výše) — potřebuje ho pypdf
    umět reálně otevřít a rozřezat, ne jen projít kontrolou magic bytes."""
    writer = PdfWriter()
    for _ in range(pocet_stran):
        writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class ZpevnikTokenViditelnostTests(TestCase):
    """Token je sdílitelný odkaz — čitelný jen pro admina, ne pro každého člena."""

    def setUp(self):
        self.client = APIClient()
        self.zpevnik = Zpevnik.objects.create(nazev="Interní zpěvník")
        self.zpevnik.vygeneruj_verejny_token()
        self.clen = User.objects.create_user("clen_token", password="heslo123")
        self.admin = User.objects.create_user(
            "admin_token", password="heslo123", is_staff=True
        )

    def test_clen_nevidi_token(self):
        self.client.force_authenticate(self.clen)
        response = self.client.get(f"/api/zpevniky/{self.zpevnik.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["verejny_token"])

    def test_admin_vidi_token(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(f"/api/zpevniky/{self.zpevnik.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["verejny_token"], self.zpevnik.verejny_token)

    def test_clen_nevidi_token_ani_v_seznamu(self):
        self.client.force_authenticate(self.clen)
        response = self.client.get("/api/zpevniky/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        tokeny = [z["verejny_token"] for z in response.data["results"]]
        self.assertTrue(all(t is None for t in tokeny))


class VerejnyZpevnikTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.pisen = Pisen.objects.create(nazev="Testovací píseň")
        self.cizi_pisen = Pisen.objects.create(nazev="Jiná píseň")

        self.zpevnik = Zpevnik.objects.create(nazev="Testovací zpěvník")
        PolozkaZpevniku.objects.create(zpevnik=self.zpevnik, pisen=self.pisen, kod=1)
        self.zpevnik.vygeneruj_verejny_token()

        self.jiny_zpevnik = Zpevnik.objects.create(nazev="Jiný zpěvník")
        PolozkaZpevniku.objects.create(zpevnik=self.jiny_zpevnik, pisen=self.cizi_pisen, kod=2)
        self.jiny_zpevnik.vygeneruj_verejny_token()

        self.clen = User.objects.create_user("clen_verejny", password="heslo123")
        VerzePisne.objects.create(
            pisen=self.pisen, stav=VerzePisne.STAV_PERSONAL, vlastnik=self.clen
        )
        self.confirmed = VerzePisne.objects.create(
            pisen=self.pisen, stav=VerzePisne.STAV_CONFIRMED
        )

    def test_verejny_zpevnik_vraci_jen_svoje_pisne(self):
        url = reverse("verejny-zpevnik", args=[self.zpevnik.verejny_token])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["nazev"], "Testovací zpěvník")
        kody = [p["kod"] for p in response.data["pisne"]]
        self.assertEqual(kody, [1])
        self.assertNotIn(2, kody)

    def test_verejny_zpevnik_neprozrazuje_personal_verzi_ani_vlastniky(self):
        url = reverse("verejny-zpevnik", args=[self.zpevnik.verejny_token])
        response = self.client.get(url)
        pisen_data = response.data["pisne"][0]
        # confirmed verze musí vyhrát, ne cizí personal
        self.assertEqual(pisen_data["aktivni_verze"]["typ_obsahu"], "pdf")
        self.assertNotIn("vlastnik", pisen_data["aktivni_verze"])
        self.assertNotIn("stav", pisen_data["aktivni_verze"])

    def test_odpoved_neobsahuje_id_ani_jine_zpevniky(self):
        url = reverse("verejny-zpevnik", args=[self.zpevnik.verejny_token])
        response = self.client.get(url)
        self.assertNotIn("id", response.data)
        self.assertNotIn("verejny_token", response.data)
        text = str(response.data)
        self.assertNotIn("Jiný zpěvník", text)

    def test_neplatny_token_vraci_404(self):
        url = reverse("verejny-zpevnik", args=["neexistujici-token"])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_zpevnik_bez_tokenu_je_nedostupny(self):
        Zpevnik.objects.create(nazev="Bez odkazu")
        url = reverse("verejny-zpevnik", args=["cokoliv"])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class NeprihlasenyPristupTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        Pisen.objects.create(nazev="Skrytá píseň")

    def test_seznam_pisni_vyzaduje_prihlaseni(self):
        response = self.client.get("/api/pisne/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_ostatni_endpointy_vyzaduji_prihlaseni(self):
        chranene = [
            "/api/verze-pisni/",
            "/api/slozky/",
            "/api/zpevniky/",
            "/api/setlisty/",
            "/api/polozky-setlistu/",
        ]
        for url in chranene:
            response = self.client.get(url)
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, url)

    def test_me_bez_prihlaseni(self):
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["authenticated"])


class ClenEditaceCiziPersonalVerzeTests(TestCase):
    def setUp(self):
        self.pisen = Pisen.objects.create(nazev="Sdílená píseň")
        self.alice = User.objects.create_user("alice", password="heslo123")
        self.bob = User.objects.create_user("bob", password="heslo123")
        self.verze = VerzePisne.objects.create(
            pisen=self.pisen, stav=VerzePisne.STAV_PERSONAL, vlastnik=self.alice
        )
        self.client = APIClient()

    def test_clen_nemuze_editovat_cizi_personal_verzi(self):
        self.client.force_authenticate(self.bob)
        url = f"/api/verze-pisni/{self.verze.id}/"
        response = self.client.patch(url, {"stav": "confirmed"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_clen_nemuze_smazat_cizi_personal_verzi(self):
        self.client.force_authenticate(self.bob)
        url = f"/api/verze-pisni/{self.verze.id}/"
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(VerzePisne.objects.filter(id=self.verze.id).exists())

    def test_vlastnik_muze_editovat_svoji_personal_verzi(self):
        self.client.force_authenticate(self.alice)
        url = f"/api/verze-pisni/{self.verze.id}/"
        response = self.client.patch(url, {"typ_obsahu": "pdf"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_clen_vytvori_verzi_vzdy_jako_vlastni_personal(self):
        self.client.force_authenticate(self.bob)
        response = self.client.post(
            "/api/verze-pisni/",
            {"pisen": self.pisen.id, "stav": "confirmed"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        nova = VerzePisne.objects.get(id=response.data["id"])
        self.assertEqual(nova.stav, VerzePisne.STAV_PERSONAL)
        self.assertEqual(nova.vlastnik_id, self.bob.id)


class AktivniVerzeLogikaTests(TestCase):
    def setUp(self):
        self.pisen = Pisen.objects.create(nazev="Logika verzí")
        self.uzivatel = User.objects.create_user("clen2", password="heslo123")
        self.jiny = User.objects.create_user("clen3", password="heslo123")

    def test_bez_verze_vraci_none(self):
        self.assertIsNone(self.pisen.aktivni_verze(user=self.uzivatel))

    def test_vrati_nejnovejsi_pri_absenci_personal_a_confirmed(self):
        VerzePisne.objects.create(pisen=self.pisen, stav=VerzePisne.STAV_DRAFT)
        nova = VerzePisne.objects.create(pisen=self.pisen, stav=VerzePisne.STAV_DOWNLOAD)
        vysledek = self.pisen.aktivni_verze(user=self.uzivatel)
        self.assertEqual(vysledek, nova)

    def test_confirmed_ma_prednost_pred_cimkoliv_jinym(self):
        VerzePisne.objects.create(pisen=self.pisen, stav=VerzePisne.STAV_DOWNLOAD)
        potvrzena = VerzePisne.objects.create(pisen=self.pisen, stav=VerzePisne.STAV_CONFIRMED)
        vysledek = self.pisen.aktivni_verze(user=self.uzivatel)
        self.assertEqual(vysledek, potvrzena)

    def test_personal_ma_nejvyssi_prioritu(self):
        VerzePisne.objects.create(pisen=self.pisen, stav=VerzePisne.STAV_CONFIRMED)
        moje = VerzePisne.objects.create(
            pisen=self.pisen, stav=VerzePisne.STAV_PERSONAL, vlastnik=self.uzivatel
        )
        vysledek = self.pisen.aktivni_verze(user=self.uzivatel)
        self.assertEqual(vysledek, moje)

    def test_cizi_personal_verzi_nevidi(self):
        VerzePisne.objects.create(
            pisen=self.pisen, stav=VerzePisne.STAV_PERSONAL, vlastnik=self.jiny
        )
        vysledek = self.pisen.aktivni_verze(user=self.uzivatel)
        self.assertIsNone(vysledek)

    def test_anonymni_uzivatel_nikdy_nedostane_personal(self):
        VerzePisne.objects.create(
            pisen=self.pisen, stav=VerzePisne.STAV_PERSONAL, vlastnik=self.uzivatel
        )
        vysledek = self.pisen.aktivni_verze(user=None)
        self.assertIsNone(vysledek)


class CsrfEnforcementTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            "staff1", password="heslo123", is_staff=True
        )

    def test_post_bez_csrf_tokenu_selze(self):
        client = Client(enforce_csrf_checks=True)
        client.login(username="staff1", password="heslo123")
        response = client.post(
            "/api/pisne/",
            data={"nazev": "Bez CSRF"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_post_s_platnym_csrf_tokenem_projde(self):
        client = Client(enforce_csrf_checks=True)
        client.login(username="staff1", password="heslo123")
        client.get("/api/auth/me/")  # nastaví csrftoken cookie (ensure_csrf_cookie)
        csrftoken = client.cookies["csrftoken"].value
        response = client.post(
            "/api/pisne/",
            data={"nazev": "S CSRF"},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrftoken,
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)


def zavri_soubor(response):
    """Dočte streamovanou odpověď, soubor pak zavře testovací klient sám.
    Ruční `response.close()` zavře i DB spojení a na Postgresu shodí další testy."""
    if response.streaming:
        b"".join(response.streaming_content)


class SouboroveTestyZaklad(TestCase):
    """Společný základ — každý test si nese vlastní dočasné MEDIA_ROOT."""

    def setUp(self):
        self.media = tempfile.mkdtemp(prefix="zpevnik-test-")
        prepinac = override_settings(MEDIA_ROOT=self.media, X_ACCEL_REDIRECT=True)
        prepinac.enable()
        self.addCleanup(prepinac.disable)
        self.addCleanup(shutil.rmtree, self.media, True)

        self.client = APIClient()
        self.admin = User.objects.create_user(
            "admin_soubor", password="heslo123", is_staff=True
        )
        self.alice = User.objects.create_user("alice_soubor", password="heslo123")
        self.bob = User.objects.create_user("bob_soubor", password="heslo123")

    def nahraj(self, pisen, stav, vlastnik=None, nazev="noty.pdf"):
        """Vytvoří verzi se souborem přímo přes model (obchází API)."""
        verze = VerzePisne.objects.create(pisen=pisen, stav=stav, vlastnik=vlastnik)
        verze.soubor.save(nazev, pdf_upload(nazev), save=True)
        return verze


class UploadPdfTests(SouboroveTestyZaklad):
    def setUp(self):
        super().setUp()
        self.pisen = Pisen.objects.create(nazev="Píseň s notami")

    def test_admin_nahraje_pdf(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/verze-pisni/",
            {"pisen": self.pisen.id, "stav": "confirmed", "soubor": pdf_upload()},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        verze = VerzePisne.objects.get(id=response.data["id"])
        self.assertTrue(verze.soubor)
        self.assertEqual(verze.stav, VerzePisne.STAV_CONFIRMED)
        self.assertEqual(verze.puvodni_nazev_souboru, "noty.pdf")

    def test_clen_nahraje_jen_vlastni_personal(self):
        self.client.force_authenticate(self.bob)
        response = self.client.post(
            "/api/verze-pisni/",
            {"pisen": self.pisen.id, "stav": "confirmed", "soubor": pdf_upload()},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        verze = VerzePisne.objects.get(id=response.data["id"])
        # Člen si nemůže vynutit confirmed — server dosadí personal + sebe.
        self.assertEqual(verze.stav, VerzePisne.STAV_PERSONAL)
        self.assertEqual(verze.vlastnik_id, self.bob.id)

    def test_admin_nahraje_osobni_verzi_a_dostane_ji_do_vlastnictvi(self):
        """Osobní verze bez vlastníka by byla nedostupná i svému autorovi —
        Pisen.aktivni_verze() páruje osobní verze právě přes vlastníka, a
        `vlastnik` je v serializeru read-only, takže ho musí dosadit server."""
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/verze-pisni/",
            {"pisen": self.pisen.id, "stav": "personal", "soubor": pdf_upload()},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        verze = VerzePisne.objects.get(id=response.data["id"])
        self.assertEqual(verze.stav, VerzePisne.STAV_PERSONAL)
        self.assertEqual(verze.vlastnik_id, self.admin.id)
        # A rovnou se i nabídne jako aktivní verze pro svého autora.
        self.assertEqual(self.pisen.aktivni_verze(user=self.admin).id, verze.id)

    def test_adminova_neosobni_verze_zustava_bez_vlastnika(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/verze-pisni/",
            {"pisen": self.pisen.id, "stav": "confirmed", "soubor": pdf_upload()},
            format="multipart",
        )
        verze = VerzePisne.objects.get(id=response.data["id"])
        self.assertIsNone(verze.vlastnik_id)

    def test_admin_upravou_nepreveme_cizi_osobni_verzi(self):
        verze = self.nahraj(self.pisen, VerzePisne.STAV_PERSONAL, vlastnik=self.bob)
        self.client.force_authenticate(self.admin)
        response = self.client.patch(
            f"/api/verze-pisni/{verze.id}/", {"typ_obsahu": "pdf"}, format="multipart"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        verze.refresh_from_db()
        self.assertEqual(verze.vlastnik_id, self.bob.id)

    def test_neni_pdf_jen_prejmenovane(self):
        self.client.force_authenticate(self.admin)
        png = SimpleUploadedFile(
            "podvrh.pdf", b"\x89PNG\r\n\x1a\n" + b"x" * 100, content_type="application/pdf"
        )
        response = self.client.post(
            "/api/verze-pisni/",
            {"pisen": self.pisen.id, "stav": "confirmed", "soubor": png},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("soubor", response.data)

    def test_prazdny_soubor_odmitnut(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/verze-pisni/",
            {
                "pisen": self.pisen.id,
                "stav": "confirmed",
                "soubor": SimpleUploadedFile("prazdny.pdf", b""),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @override_settings(MAX_UPLOAD_SIZE=1024)
    def test_prilis_velky_soubor_odmitnut(self):
        self.client.force_authenticate(self.admin)
        velky = pdf_upload("velky.pdf", PDF_OBSAH + b"x" * 5000)
        response = self.client.post(
            "/api/verze-pisni/",
            {"pisen": self.pisen.id, "stav": "confirmed", "soubor": velky},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_path_traversal_ve_jmene_souboru_neuspeje(self):
        self.client.force_authenticate(self.admin)
        zakerny = pdf_upload("../../../../etc/passwd.pdf")
        response = self.client.post(
            "/api/verze-pisni/",
            {"pisen": self.pisen.id, "stav": "confirmed", "soubor": zakerny},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        verze = VerzePisne.objects.get(id=response.data["id"])
        # 1) cesta v DB je serverem generovaná, bez traversalu
        self.assertTrue(verze.soubor.name.startswith("verze/"))
        self.assertNotIn("..", verze.soubor.name)
        self.assertNotIn("etc", verze.soubor.name)
        # 2) soubor fyzicky leží uvnitř MEDIA_ROOT
        skutecna = os.path.realpath(verze.soubor.path)
        self.assertTrue(skutecna.startswith(os.path.realpath(self.media) + os.sep))
        # 3) původní jméno je uložené jen jako očištěný popisek
        self.assertEqual(verze.puvodni_nazev_souboru, "passwd.pdf")

    def test_windowsovska_cesta_ve_jmene_je_ocistena(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/verze-pisni/",
            {
                "pisen": self.pisen.id,
                "stav": "confirmed",
                "soubor": pdf_upload("C:\\Users\\petr\\tajne\\noty.pdf"),
            },
            format="multipart",
        )
        verze = VerzePisne.objects.get(id=response.data["id"])
        self.assertEqual(verze.puvodni_nazev_souboru, "noty.pdf")
        self.assertNotIn("\\", verze.soubor.name)

    def test_api_neprozradi_cestu_k_souboru(self):
        verze = self.nahraj(self.pisen, VerzePisne.STAV_CONFIRMED)
        self.client.force_authenticate(self.bob)
        response = self.client.get(f"/api/verze-pisni/{verze.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("soubor", response.data)
        self.assertTrue(response.data["ma_soubor"])


class StahovaniSouboruTests(SouboroveTestyZaklad):
    def setUp(self):
        super().setUp()
        self.pisen = Pisen.objects.create(nazev="Píseň ke stažení")
        self.bezna = self.nahraj(self.pisen, VerzePisne.STAV_CONFIRMED)
        self.personal_alice = self.nahraj(
            self.pisen, VerzePisne.STAV_PERSONAL, vlastnik=self.alice
        )

    def url(self, verze):
        return f"/api/verze-pisni/{verze.id}/soubor/"

    def test_neprihlaseny_nedostane_soubor(self):
        response = self.client.get(self.url(self.bezna))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertNotIn("X-Accel-Redirect", response)

    def test_clen_dostane_beznou_verzi(self):
        self.client.force_authenticate(self.bob)
        response = self.client.get(self.url(self.bezna))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response["X-Accel-Redirect"], "/protected/" + self.bezna.soubor.name
        )
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response["Content-Disposition"].startswith("inline"))

    def test_stahnout_posle_attachment_se_stejnymi_hlavickami(self):
        self.client.force_authenticate(self.bob)
        for x_accel in (True, False):
            with self.settings(X_ACCEL_REDIRECT=x_accel):
                inline = self.client.get(self.url(self.bezna))
                stazeni = self.client.get(self.url(self.bezna) + "?stahnout=1")
            self.assertTrue(inline["Content-Disposition"].startswith("inline;"))
            self.assertTrue(stazeni["Content-Disposition"].startswith("attachment;"))
            self.assertEqual(stazeni["Cache-Control"], inline["Cache-Control"])
            self.assertEqual(stazeni.get("X-Accel-Redirect"), inline.get("X-Accel-Redirect"))
            zavri_soubor(inline)
            zavri_soubor(stazeni)

    def test_nazev_stazeneho_souboru(self):
        self.client.force_authenticate(self.bob)
        pisen = Pisen.objects.create(nazev="Žízeň / proč?")
        verze = self.nahraj(pisen, VerzePisne.STAV_CONFIRMED)
        VerzePisne.objects.filter(pk=verze.pk).update(cislo=3)
        zpevnik = Zpevnik.objects.create(nazev="S kódem")
        jiny = Zpevnik.objects.create(nazev="Bez té písně")
        PolozkaZpevniku.objects.create(zpevnik=zpevnik, pisen=pisen, kod=7)

        def nazev(dotaz):
            response = self.client.get(self.url(verze) + dotaz)
            hlavicka = response["Content-Disposition"]
            self.assertTrue(hlavicka.startswith("attachment; filename*=UTF-8''"), hlavicka)
            self.assertTrue(hlavicka.isascii())
            return unquote(hlavicka.split("''", 1)[1])

        self.assertEqual(nazev(f"?stahnout=1&z={zpevnik.id}"), "007 Žízeň - proč- – v3.pdf")
        for z in ("", f"&z={jiny.id}", "&z=abc"):
            self.assertEqual(nazev("?stahnout=1" + z), "Žízeň - proč- – v3.pdf")

    def test_stahnout_nemeni_prava(self):
        url = self.url(self.personal_alice) + "?stahnout=1"
        self.assertEqual(self.client.get(url).status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)

    def test_stitky_ve_zpevniku_nepocitaji_cizi_personal(self):
        zpevnik = Zpevnik.objects.create(nazev="Štítky")
        jen_osobni = Pisen.objects.create(nazev="Jen osobní akordy")
        verze = self.nahraj(jen_osobni, VerzePisne.STAV_PERSONAL, vlastnik=self.alice)
        VerzePisne.objects.filter(pk=verze.pk).update(zdroj=VerzePisne.ZDROJ_AKORDY)
        PolozkaZpevniku.objects.create(zpevnik=zpevnik, pisen=jen_osobni, kod=1)

        def stitky(user):
            self.client.force_authenticate(user)
            polozka = self.client.get(f"/api/zpevniky/{zpevnik.id}/").data["pisne"][0]
            return polozka["ma_akordy"], polozka["ma_pdf"]

        self.assertEqual(stitky(self.alice), (True, False))
        self.assertEqual(stitky(self.admin), (True, False))
        self.assertEqual(stitky(self.bob), (False, False))

    def test_soubor_se_pred_pouzitim_revaliduje(self):
        self.client.force_authenticate(self.bob)
        for x_accel in (True, False):
            with self.settings(X_ACCEL_REDIRECT=x_accel):
                response = self.client.get(self.url(self.bezna))
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertIn("private", response["Cache-Control"])
            self.assertIn("no-cache", response["Cache-Control"])
            zavri_soubor(response)

    def test_clen_nedostane_cizi_personal_verzi(self):
        self.client.force_authenticate(self.bob)
        response = self.client.get(self.url(self.personal_alice))
        # 404, ne 403 — cizí personal verze nemá dát vědět ani že existuje.
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertNotIn("X-Accel-Redirect", response)

    def test_vlastnik_dostane_svoji_personal_verzi(self):
        self.client.force_authenticate(self.alice)
        response = self.client.get(self.url(self.personal_alice))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_admin_dostane_i_cizi_personal_verzi(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(self.url(self.personal_alice))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_verze_bez_souboru_vraci_404(self):
        prazdna = VerzePisne.objects.create(
            pisen=self.pisen, stav=VerzePisne.STAV_DRAFT
        )
        self.client.force_authenticate(self.bob)
        response = self.client.get(self.url(prazdna))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_neexistujici_verze_vraci_404(self):
        self.client.force_authenticate(self.bob)
        response = self.client.get("/api/verze-pisni/999999/soubor/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cesta_v_x_accel_jde_z_databaze_ne_z_requestu(self):
        self.client.force_authenticate(self.bob)
        ocekavana = "/protected/" + self.bezna.soubor.name

        # Ať klient přihodí do requestu cokoliv, hlavička se nehne.
        pokusy = [
            "?soubor=/etc/passwd",
            "?path=../../../../etc/passwd",
            "?soubor=../../../etc/shadow&filename=x.pdf",
        ]
        for dotaz in pokusy:
            response = self.client.get(
                self.url(self.bezna) + dotaz,
                HTTP_X_ACCEL_REDIRECT="/protected/../../etc/passwd",
                HTTP_X_ORIGINAL_URL="/protected/../../etc/passwd",
            )
            self.assertEqual(response.status_code, status.HTTP_200_OK, dotaz)
            self.assertEqual(response["X-Accel-Redirect"], ocekavana, dotaz)
            self.assertNotIn("..", response["X-Accel-Redirect"])


class OsobniVerzeVApiTests(SouboroveTestyZaklad):
    """API nesmí prozradit ani metadata cizí osobní verze."""

    def setUp(self):
        super().setUp()
        self.pisen = Pisen.objects.create(nazev="Se soukromou verzí")
        self.bezna = self.nahraj(self.pisen, VerzePisne.STAV_CONFIRMED)
        self.osobni = self.nahraj(self.pisen, VerzePisne.STAV_PERSONAL, vlastnik=self.alice)
        self.bez_vlastnika = self.nahraj(self.pisen, VerzePisne.STAV_PERSONAL)

    def idcka(self, user):
        self.client.force_authenticate(user)
        detail = self.client.get(f"/api/pisne/{self.pisen.id}/").data["verze"]
        seznam = self.client.get(f"/api/verze-pisni/?pisen={self.pisen.id}").data["results"]
        return {v["id"] for v in detail}, {v["id"] for v in seznam}

    def ocekavej(self, user, *verze):
        chci = {v.id for v in verze}
        self.assertEqual(self.idcka(user), (chci, chci))

    def test_viditelnost_podle_uzivatele(self):
        self.ocekavej(self.alice, self.bezna, self.osobni)
        self.ocekavej(self.bob, self.bezna)
        self.ocekavej(self.admin, self.bezna, self.osobni, self.bez_vlastnika)

    def test_detail_verze(self):
        url = f"/api/verze-pisni/{self.osobni.id}/"
        for user, kod in ((self.alice, 200), (self.admin, 200), (self.bob, 404)):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(url).status_code, kod, user.username)

    def test_neprihlaseny_nedostane_nic(self):
        for url in (f"/api/pisne/{self.pisen.id}/", "/api/verze-pisni/"):
            self.assertEqual(self.client.get(url).status_code, status.HTTP_403_FORBIDDEN)


class VerejnyPristupKSouboruTests(SouboroveTestyZaklad):
    def setUp(self):
        super().setUp()
        # Zpěvník s tokenem: jedna píseň s confirmed verzí, jedna jen s personal.
        self.pisen = Pisen.objects.create(nazev="Veřejná píseň")
        self.jen_personal = Pisen.objects.create(nazev="Jen osobní verze")
        self.bezna = self.nahraj(self.pisen, VerzePisne.STAV_CONFIRMED)
        self.personal = self.nahraj(
            self.jen_personal, VerzePisne.STAV_PERSONAL, vlastnik=self.alice
        )

        self.zpevnik = Zpevnik.objects.create(nazev="Veřejný zpěvník")
        self.kod = 700
        self.kod_jen_personal = 701
        PolozkaZpevniku.objects.create(zpevnik=self.zpevnik, pisen=self.pisen, kod=self.kod)
        PolozkaZpevniku.objects.create(
            zpevnik=self.zpevnik, pisen=self.jen_personal, kod=self.kod_jen_personal
        )
        self.token = self.zpevnik.vygeneruj_verejny_token()

        # Píseň mimo tenhle zpěvník (je v jiném, taky veřejném) — SCHVÁLNĚ se
        # stejným kódem jako `self.pisen` výš: kolize čísel mezi dvěma
        # nezávislými zpěvníky je teď v pořádku, kolidovat smí jen v rámci
        # JEDNOHO (viz PolozkaZpevniku.Meta.constraints).
        self.cizi_pisen = Pisen.objects.create(nazev="Cizí píseň")
        self.cizi_verze = self.nahraj(self.cizi_pisen, VerzePisne.STAV_CONFIRMED)
        self.jiny_zpevnik = Zpevnik.objects.create(nazev="Jiný zpěvník")
        self.kod_cizi = self.kod
        PolozkaZpevniku.objects.create(
            zpevnik=self.jiny_zpevnik, pisen=self.cizi_pisen, kod=self.kod_cizi
        )
        self.jiny_token = self.jiny_zpevnik.vygeneruj_verejny_token()

    def url(self, token, kod):
        return f"/api/verejny/{token}/pisen/{kod}/soubor/"

    def test_verejny_token_da_soubor_bez_prihlaseni(self):
        response = self.client.get(self.url(self.token, self.kod))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response["X-Accel-Redirect"], "/protected/" + self.bezna.soubor.name
        )

    def test_verejny_soubor_se_pred_pouzitim_revaliduje(self):
        response = self.client.get(self.url(self.token, self.kod))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("private", response["Cache-Control"])
        self.assertIn("no-cache", response["Cache-Control"])

    def test_verejny_token_nikdy_neda_personal_verzi(self):
        response = self.client.get(self.url(self.token, self.kod_jen_personal))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertNotIn("X-Accel-Redirect", response)

    def test_verejny_token_neda_neexistujici_kod(self):
        response = self.client.get(self.url(self.token, 999))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_stejny_kod_ve_dvou_zpevnicich_se_nemicha(self):
        # Stejné číslo (self.kod_cizi == self.kod) existuje ve DVOU různých
        # zpěvnících nezávisle na sobě — smí, kolidovat nesmí jen v rámci
        # JEDNOHO (viz PolozkaZpevniku.Meta.constraints). Přes token
        # `self.zpevnik` musí vrátit JEHO píseň, ne tu cizí.
        response = self.client.get(self.url(self.token, self.kod_cizi))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response["X-Accel-Redirect"], "/protected/" + self.bezna.soubor.name
        )
        # A přes SVŮJ vlastní token je cizí píseň dostupná taky — nezávisle.
        self.assertEqual(
            self.client.get(self.url(self.jiny_token, self.kod_cizi)).status_code,
            status.HTTP_200_OK,
        )

    def test_neplatny_token_neda_nic(self):
        for token in ["neexistujici", "x", self.token + "a", self.token[:-1]]:
            response = self.client.get(self.url(token, self.kod))
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, token)

    def test_odvolany_token_prestane_fungovat(self):
        stary = self.token
        self.zpevnik.vygeneruj_verejny_token()  # rotace tokenu
        response = self.client.get(self.url(stary, self.kod))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_zpevnik_bez_tokenu_neni_dostupny(self):
        self.zpevnik.verejny_token = None
        self.zpevnik.save()
        response = self.client.get(self.url(self.token, self.kod))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_vypis_zpevniku_nabizi_url_jen_k_verejnym_souborum(self):
        response = self.client.get(f"/api/verejny/{self.token}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        podle_kodu = {p["kod"]: p for p in response.data["pisne"]}
        self.assertIsNotNone(podle_kodu[self.kod]["soubor_url"])
        # Píseň, která má jen personal verzi, veřejné URL nedostane.
        self.assertIsNone(podle_kodu[self.kod_jen_personal]["soubor_url"])
        # A nikde se neprozradí cesta na disk.
        self.assertNotIn(self.bezna.soubor.name, str(response.data))


class AnotaceTests(SouboroveTestyZaklad):
    """Osobní poznámky nad konkrétní verzí (fáze 2a)."""

    def setUp(self):
        super().setUp()
        self.pisen = Pisen.objects.create(nazev="Píseň s poznámkami")
        self.verze = self.nahraj(self.pisen, VerzePisne.STAV_CONFIRMED)
        self.url = f"/api/verze-pisni/{self.verze.id}/anotace/"

    def objekt(self, **zmeny):
        zaklad = {
            "id": "a1",
            "strana": 1,
            "x": 0.42,
            "y": 0.17,
            "sirka": 0.2,
            "text": "REF 2x",
            "styl": "normal",
            "velikost": "normalni",
        }
        zaklad.update(zmeny)
        return zaklad

    def test_nova_verze_nema_zadne_poznamky(self):
        self.client.force_authenticate(self.alice)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"], [])

    def test_cteni_nezaklada_zaznam(self):
        """Čtečka se ptá při každém otevření písně — prolistování zpěvníku
        nesmí vyrobit prázdnou anotaci ke každé verzi."""
        self.client.force_authenticate(self.alice)
        self.client.get(self.url)
        self.client.get(self.url)
        self.assertEqual(Anotace.objects.count(), 0)

        self.client.put(self.url, {"data": [self.objekt()]}, format="json")
        self.assertEqual(Anotace.objects.count(), 1)

    def test_ulozeni_a_nacteni(self):
        self.client.force_authenticate(self.alice)
        objekty = [self.objekt(), self.objekt(id="a2", styl="akord", text="Ami")]
        response = self.client.put(self.url, {"data": objekty}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        znovu = self.client.get(self.url)
        self.assertEqual(znovu.data["data"], objekty)
        # Souřadnice musí přežít roundtrip přesně — na nich stojí umístění.
        self.assertEqual(znovu.data["data"][0]["x"], 0.42)
        self.assertEqual(znovu.data["data"][0]["y"], 0.17)

    def test_opakovane_ulozeni_prepise_a_nezaloz_druhy_zaznam(self):
        self.client.force_authenticate(self.alice)
        self.client.put(self.url, {"data": [self.objekt()]}, format="json")
        self.client.put(self.url, {"data": [self.objekt(text="jiny")]}, format="json")
        self.assertEqual(
            Anotace.objects.filter(verze_pisne=self.verze, vlastnik=self.alice).count(), 1
        )
        self.assertEqual(self.client.get(self.url).data["data"][0]["text"], "jiny")

    def test_poznamky_jsou_osobni(self):
        """Každý vidí jen svoje — a to i admin, který jinak smí všechno."""
        self.client.force_authenticate(self.alice)
        self.client.put(self.url, {"data": [self.objekt(text="Alicina")]}, format="json")

        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get(self.url).data["data"], [])

        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get(self.url).data["data"], [])

        # Bobovo uložení nesmí přepsat Alicino.
        self.client.force_authenticate(self.bob)
        self.client.put(self.url, {"data": [self.objekt(text="Bobova")]}, format="json")
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.get(self.url).data["data"][0]["text"], "Alicina")

    def test_cizi_personal_verze_je_neviditelna(self):
        cizi = self.nahraj(self.pisen, VerzePisne.STAV_PERSONAL, vlastnik=self.bob)
        self.client.force_authenticate(self.alice)
        response = self.client.get(f"/api/verze-pisni/{cizi.id}/anotace/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_neprihlaseny_nema_pristup(self):
        response = self.client.get(self.url)
        self.assertIn(
            response.status_code,
            {status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN},
        )

    def test_souradnice_mimo_stranku(self):
        self.client.force_authenticate(self.alice)
        for zmena in ({"x": 1.4}, {"y": -0.2}, {"x": 0.9, "sirka": 0.3}):
            with self.subTest(zmena=zmena):
                response = self.client.put(
                    self.url, {"data": [self.objekt(**zmena)]}, format="json"
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_neznamy_styl_a_chybejici_pole(self):
        self.client.force_authenticate(self.alice)
        spatne = self.client.put(
            self.url, {"data": [self.objekt(styl="duha")]}, format="json"
        )
        self.assertEqual(spatne.status_code, status.HTTP_400_BAD_REQUEST)

        bez_strany = self.objekt()
        del bez_strany["strana"]
        response = self.client.put(self.url, {"data": [bez_strany]}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_duplicitni_id_a_prilis_mnoho_poznamek(self):
        self.client.force_authenticate(self.alice)
        dvakrat = self.client.put(
            self.url, {"data": [self.objekt(), self.objekt()]}, format="json"
        )
        self.assertEqual(dvakrat.status_code, status.HTTP_400_BAD_REQUEST)

        moc = [self.objekt(id=f"a{i}") for i in range(201)]
        response = self.client.put(self.url, {"data": moc}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_dlouhy_text_odmitnut(self):
        self.client.force_authenticate(self.alice)
        response = self.client.put(
            self.url, {"data": [self.objekt(text="x" * 2001)]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_mono_zachova_mezery_a_radky(self):
        """Tab/rytmus stojí na mezerách — DRF by je jinak sám ořezal."""
        self.client.force_authenticate(self.alice)
        tab = "e|--0--|\nB|--1--|"
        self.client.put(
            self.url,
            {"data": [self.objekt(styl="mono", text=tab)]},
            format="json",
        )
        self.assertEqual(self.client.get(self.url).data["data"][0]["text"], tab)

    def test_velikost_pisma(self):
        self.client.force_authenticate(self.alice)
        odpoved = self.client.put(
            self.url, {"data": [self.objekt(velikost="mala")]}, format="json"
        )
        self.assertEqual(odpoved.status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get(self.url).data["data"][0]["velikost"], "mala")

        spatne = self.client.put(
            self.url, {"data": [self.objekt(velikost="obri")]}, format="json"
        )
        self.assertEqual(spatne.status_code, status.HTTP_400_BAD_REQUEST)

    def test_starsi_poznamka_bez_velikosti_se_precte(self):
        """Poznámky uložené před zavedením velikosti klíč nemají — musí vyjít
        jako střední, ne shodit čtení celé vrstvy."""
        stara = self.objekt()
        del stara["velikost"]
        Anotace.objects.create(
            verze_pisne=self.verze, vlastnik=self.alice, data=[stara]
        )
        self.client.force_authenticate(self.alice)
        odpoved = self.client.get(self.url)
        self.assertEqual(odpoved.status_code, status.HTTP_200_OK)
        self.assertEqual(odpoved.data["data"][0]["velikost"], "normalni")

    def test_poznamky_patri_ke_konkretni_verzi(self):
        druha = self.nahraj(self.pisen, VerzePisne.STAV_DOWNLOAD)
        self.client.force_authenticate(self.alice)
        self.client.put(self.url, {"data": [self.objekt()]}, format="json")
        response = self.client.get(f"/api/verze-pisni/{druha.id}/anotace/")
        self.assertEqual(response.data["data"], [])


class MazaniSouboruTests(SouboroveTestyZaklad):
    def setUp(self):
        super().setUp()
        self.pisen = Pisen.objects.create(nazev="Píseň k mazání")

    def test_smazani_verze_nechava_soubor_na_disku(self):
        """Vědomé rozhodnutí: mazání verze soubor nemaže (viz README)."""
        verze = self.nahraj(self.pisen, VerzePisne.STAV_CONFIRMED)
        cesta = verze.soubor.path
        verze.delete()
        self.assertTrue(os.path.exists(cesta))

    def test_uklid_bez_prepinace_nemaze(self):
        verze = self.nahraj(self.pisen, VerzePisne.STAV_CONFIRMED)
        cesta = verze.soubor.path
        verze.delete()

        vystup = StringIO()
        call_command("uklid_souboru", "--dny", "0", stdout=vystup)
        self.assertIn("osiřelé", vystup.getvalue())
        self.assertTrue(os.path.exists(cesta))

    def test_uklid_smaze_osirely_soubor(self):
        verze = self.nahraj(self.pisen, VerzePisne.STAV_CONFIRMED)
        cesta = verze.soubor.path
        verze.delete()

        call_command("uklid_souboru", "--dny", "0", "--smazat", stdout=StringIO())
        self.assertFalse(os.path.exists(cesta))

    def test_uklid_nesahne_na_pouzivany_soubor(self):
        verze = self.nahraj(self.pisen, VerzePisne.STAV_CONFIRMED)
        call_command("uklid_souboru", "--dny", "0", "--smazat", stdout=StringIO())
        self.assertTrue(os.path.exists(verze.soubor.path))

    def test_uklid_setri_cerstve_soubory(self):
        verze = self.nahraj(self.pisen, VerzePisne.STAV_CONFIRMED)
        cesta = verze.soubor.path
        verze.delete()

        # Výchozí odklad 30 dnů — čerstvý osiřelý soubor musí přežít.
        call_command("uklid_souboru", "--smazat", stdout=StringIO())
        self.assertTrue(os.path.exists(cesta))


class HromadnyImportTests(TestCase):
    """Import (fáze 1e, cíl podle PC_zpevnik_sprava.md bod 4) — jen admin,
    atomicita. Idempotence kódu přes reject-on-collision platí jen pro
    KATEGORIE; cílový zpěvník (`cely_zpevnik`) kolize řeší přeřazením kódu,
    ne odmítnutím (viz test_kolize_kodu_v_cilovem_zpevniku_prerazuje…)."""

    def setUp(self):
        self.media = tempfile.mkdtemp(prefix="zpevnik-test-import-")
        prepinac = override_settings(MEDIA_ROOT=self.media, X_ACCEL_REDIRECT=True)
        prepinac.enable()
        self.addCleanup(prepinac.disable)
        self.addCleanup(shutil.rmtree, self.media, True)

        self.client = APIClient()
        self.admin = User.objects.create_user(
            "admin_import", password="heslo123", is_staff=True
        )
        self.clen = User.objects.create_user("clen_import", password="heslo123")

    def kniha(self, pocet_stran=3):
        return SimpleUploadedFile(
            "kniha.pdf",
            vicestrankove_pdf_bytes(pocet_stran),
            content_type="application/pdf",
        )

    def zavolej(self, soubor, plan):
        return self.client.post(
            "/api/import/",
            {"soubor": soubor, "plan": json.dumps(plan)},
            format="multipart",
        )

    def zakladni_plan(self):
        return {
            "pisne": [
                {"kod": 101, "nazev": "První píseň", "interpret": "Kapela A", "stranky": [1]},
                # dvoustránková píseň — druhá strana jako "pokračování"
                {"kod": 102, "nazev": "Druhá píseň", "interpret": "", "stranky": [2, 3]},
            ],
            # `cely_zpevnik` je od bodu 4 POVINNÝ cíl — testy, kterým na
            # konkrétním cíli nezáleží, dostanou tenhle výchozí (nový).
            "cely_zpevnik": {"nazev": "Testovací kniha"},
        }

    def test_clen_nesmi_importovat(self):
        self.client.force_authenticate(self.clen)
        response = self.zavolej(self.kniha(), self.zakladni_plan())
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Pisen.objects.count(), 0)

    def test_neprihlaseny_nesmi_importovat(self):
        response = self.zavolej(self.kniha(), self.zakladni_plan())
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def podle_kodu(self, response):
        """Kód je od fáze 2b vlastnost zařazení do zpěvníku, ne písně —
        odpověď importu (`response.data["pisne"]`) je teď jediné místo, kde
        jde "kód z plánu" spárovat s PK nově založené písně, pokud plán
        necílí na žádný zpěvník (řada testů níž kategorie/celý zpěvník
        záměrně vynechává, aby otestovala jen samotné řezání/validaci)."""
        return {p["kod"]: p for p in response.data["pisne"]}

    def test_admin_importuje_vicestrankovou_pisen(self):
        self.client.force_authenticate(self.admin)
        response = self.zavolej(self.kniha(3), self.zakladni_plan())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(Pisen.objects.count(), 2)

        podle_kodu = self.podle_kodu(response)
        prvni = Pisen.objects.get(id=podle_kodu[101]["id"])
        druha = Pisen.objects.get(id=podle_kodu[102]["id"])
        self.assertEqual(prvni.nazev, "První píseň")
        self.assertEqual(druha.interpret, "")

        verze_prvni = prvni.verze.get()
        self.assertEqual(verze_prvni.stav, VerzePisne.STAV_DOWNLOAD)
        self.assertTrue(verze_prvni.soubor)
        # sama o sobě musí jít znovu otevřít jako platné jednostránkové PDF
        with verze_prvni.soubor.open("rb") as f:
            self.assertEqual(len(PdfReader(f).pages), 1)

        verze_druha = druha.verze.get()
        with verze_druha.soubor.open("rb") as f:
            self.assertEqual(len(PdfReader(f).pages), 2)

    def test_duplicitni_kod_v_ramci_planu_odmitnuto(self):
        self.client.force_authenticate(self.admin)
        plan = {
            "pisne": [
                {"kod": 101, "nazev": "A", "stranky": [1]},
                {"kod": 101, "nazev": "B", "stranky": [2]},
            ]
        }
        response = self.zavolej(self.kniha(2), plan)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Pisen.objects.count(), 0)

    def test_kolize_kodu_v_cilovem_zpevniku_prerazuje_misto_odmitnuti(self):
        """Bod 4: kolize kódu v CÍLOVÉM zpěvníku se neodmítá jako dřív, ale
        píseň dostane další volný kód — přeřazení se vrátí v
        `prejmenovani_kodu` pro souhrn importu ("312 → 745: …")."""
        existujici = Pisen.objects.create(nazev="Existující píseň")
        cil = Zpevnik.objects.create(nazev="Moje kniha")
        PolozkaZpevniku.objects.create(zpevnik=cil, pisen=existujici, kod=101)

        self.client.force_authenticate(self.admin)
        plan = self.zakladni_plan()  # kódy 101 (koliduje), 102 (volný)
        plan["cely_zpevnik"] = {"existujici_id": cil.id}
        response = self.zavolej(self.kniha(3), plan)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(Pisen.objects.count(), 3)
        self.assertEqual(cil.polozky.count(), 3)

        prejmenovani = response.data["prejmenovani_kodu"]
        self.assertEqual(len(prejmenovani), 1)
        self.assertEqual(prejmenovani[0]["puvodni"], 101)
        self.assertEqual(prejmenovani[0]["novy"], 103)
        self.assertEqual(prejmenovani[0]["nazev"], "První píseň")

        # Kód 102 z plánu nekoliduje s ničím existujícím, takže se použije
        # beze změny — náhradní kód pro "První píseň" ho proto nesmí sebrat
        # (rezervovaná množina zahrnuje VŠECHNY kódy dávky od začátku, ne
        # jen ty, co se ukážou postupně).
        kody = sorted(cil.polozky.values_list("kod", flat=True))
        self.assertEqual(kody, [101, 102, 103])

    def test_stejny_kod_v_jinem_zpevniku_nekoliduje(self):
        """Dvě různé kapely/repertoáry mohou mít stejné číslo zároveň — kód
        je jedinečný jen VNITŘ jednoho zpěvníku, ne napříč všemi."""
        existujici = Pisen.objects.create(nazev="Existující píseň jinde")
        jina_kapela = Zpevnik.objects.create(nazev="Jiná kapela")
        PolozkaZpevniku.objects.create(zpevnik=jina_kapela, pisen=existujici, kod=101)

        self.client.force_authenticate(self.admin)
        plan = self.zakladni_plan()
        plan["cely_zpevnik"] = {"nazev": "Moje nová kniha"}
        response = self.zavolej(self.kniha(3), plan)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(Pisen.objects.count(), 3)

    def test_druhe_spusteni_stejneho_importu_do_stejneho_cile_vyrobi_duplicity(self):
        """POZNÁMKA (bod 4, viz report): idempotence písní se NEŘEŠÍ — druhý
        běh stejného plánu do TÉHOŽ cílového zpěvníku už se neodmítne (na
        rozdíl od dřívějška), kódy se prostě přeřadí a vzniknou DUPLICITNÍ
        písně. Tenhle test tu záměrně dokumentuje současné (nedokonalé)
        chování, ne že by šlo o žádoucí vlastnost."""
        self.client.force_authenticate(self.admin)
        cil = Zpevnik.objects.create(nazev="Moje kniha")
        plan = self.zakladni_plan()
        plan["cely_zpevnik"] = {"existujici_id": cil.id}

        prvni = self.zavolej(self.kniha(3), plan)
        self.assertEqual(prvni.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Pisen.objects.count(), 2)

        druhy = self.zavolej(self.kniha(3), plan)
        self.assertEqual(druhy.status_code, status.HTTP_201_CREATED, druhy.data)
        self.assertEqual(Pisen.objects.count(), 4)
        self.assertEqual(cil.polozky.count(), 4)
        # obě "První píseň" existují teď jako dva samostatné záznamy
        self.assertEqual(Pisen.objects.filter(nazev="První píseň").count(), 2)
        # druhé kolo dostalo přeřazené kódy pro OBĚ písně (101, 102 už zabrané)
        self.assertEqual(len(druhy.data["prejmenovani_kodu"]), 2)

    def test_novy_zpevnik_zacina_cistym_kodem_bez_ohledu_na_db(self):
        """To hlavní, oč ve fázi 2b šlo: nový zpěvník bez vlastních čísel
        může vždycky začít na 100/101, i když DB obsahuje úplně jiné, byť
        stejně nízké kódy — patří jinému zpěvníku."""
        existujici = Pisen.objects.create(nazev="Píseň v jiné knize")
        jina_kniha = Zpevnik.objects.create(nazev="Úplně jiná kniha")
        PolozkaZpevniku.objects.create(zpevnik=jina_kniha, pisen=existujici, kod=101)
        PolozkaZpevniku.objects.create(
            zpevnik=jina_kniha,
            pisen=Pisen.objects.create(nazev="Druhá v jiné knize"),
            kod=102,
        )

        self.client.force_authenticate(self.admin)
        plan = self.zakladni_plan()  # kody 101, 102 - stejne jako "jina_kniha"
        plan["cely_zpevnik"] = {"nazev": "Čerstvá kniha"}
        response = self.zavolej(self.kniha(3), plan)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

        cerstva = Zpevnik.objects.get(nazev="Čerstvá kniha")
        self.assertEqual(sorted(cerstva.polozky.values_list("kod", flat=True)), [101, 102])

    def test_stranka_mimo_rozsah_odmitnuta(self):
        self.client.force_authenticate(self.admin)
        plan = {"pisne": [{"kod": 101, "nazev": "A", "stranky": [999]}]}
        response = self.zavolej(self.kniha(2), plan)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Pisen.objects.count(), 0)

    def test_stejna_strana_ve_dvou_pisnich_odmitnuta(self):
        self.client.force_authenticate(self.admin)
        plan = {
            "pisne": [
                {"kod": 101, "nazev": "A", "stranky": [1, 2]},
                {"kod": 102, "nazev": "B", "stranky": [2]},
            ]
        }
        response = self.zavolej(self.kniha(3), plan)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Pisen.objects.count(), 0)

    def test_soubor_ktery_neni_pdf_odmitnut(self):
        self.client.force_authenticate(self.admin)
        nepdf = SimpleUploadedFile(
            "kniha.pdf", b"toto neni pdf", content_type="application/pdf"
        )
        response = self.zavolej(nepdf, self.zakladni_plan())
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Pisen.objects.count(), 0)

    def test_kategorie_vytvori_slozku_a_zpevnik_a_prirazeni_pisni(self):
        self.client.force_authenticate(self.admin)
        plan = {
            "pisne": [
                {"kod": 101, "nazev": "A", "stranky": [1]},
                {"kod": 205, "nazev": "B", "stranky": [2]},
            ],
            "kategorie": [
                {"digit": "1", "nazev": "Ploužáky", "vytvorit": True},
                {"digit": "2", "nazev": "Pomalejší", "vytvorit": True},
            ],
            "cely_zpevnik": {"nazev": "Kniha pro kategorie"},
        }
        response = self.zavolej(self.kniha(2), plan)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

        plouzaky = Zpevnik.objects.get(nazev="Ploužáky")
        self.assertEqual(plouzaky.slozka.nazev, "Ploužáky")
        self.assertEqual(list(plouzaky.polozky.values_list("kod", flat=True)), [101])

        pomalejsi = Zpevnik.objects.get(nazev="Pomalejší")
        self.assertEqual(list(pomalejsi.polozky.values_list("kod", flat=True)), [205])

    def test_kategorie_oznacena_vytvorit_false_se_preskoci(self):
        self.client.force_authenticate(self.admin)
        plan = {
            "pisne": [{"kod": 101, "nazev": "A", "stranky": [1]}],
            "kategorie": [{"digit": "1", "nazev": "Ploužáky", "vytvorit": False}],
            "cely_zpevnik": {"nazev": "Kniha bez kategorie"},
        }
        response = self.zavolej(self.kniha(1), plan)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(Slozka.objects.filter(nazev="Ploužáky").exists())

    def test_opakovany_import_do_stejne_kategorie_nezdvoji_slozku(self):
        """Druhé kolo s NOVÝMI kódy do stejné kategorie musí přiřadit do
        stejné složky/zpěvníku, ne vyrobit druhou 'Ploužáky'. Cíl obou kol
        je STEJNÝ existující zpěvník (přes `existujici_id`) — jméno pro
        NOVÝ cíl je teď jednorázové (viz test_novy_cil_se_stejnym_nazvem…),
        tak by druhé kolo se stejným `nazev` samo o sobě spadlo."""
        self.client.force_authenticate(self.admin)
        cil = Zpevnik.objects.create(nazev="Sdílený cíl")
        plan1 = {
            "pisne": [{"kod": 101, "nazev": "A", "stranky": [1]}],
            "kategorie": [{"digit": "1", "nazev": "Ploužáky", "vytvorit": True}],
            "cely_zpevnik": {"existujici_id": cil.id},
        }
        self.assertEqual(
            self.zavolej(self.kniha(1), plan1).status_code, status.HTTP_201_CREATED
        )

        plan2 = {
            "pisne": [{"kod": 103, "nazev": "C", "stranky": [1]}],
            "kategorie": [{"digit": "1", "nazev": "Ploužáky", "vytvorit": True}],
            "cely_zpevnik": {"existujici_id": cil.id},
        }
        self.assertEqual(
            self.zavolej(self.kniha(1), plan2).status_code, status.HTTP_201_CREATED
        )

        self.assertEqual(Slozka.objects.filter(nazev="Ploužáky").count(), 1)
        zpevnik = Zpevnik.objects.get(nazev="Ploužáky")
        self.assertEqual(
            sorted(zpevnik.polozky.values_list("kod", flat=True)), [101, 103]
        )

    def test_prazdny_plan_odmitnut(self):
        self.client.force_authenticate(self.admin)
        response = self.zavolej(self.kniha(1), {"pisne": []})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cely_zpevnik_obsahuje_vsechny_pisne_bez_ohledu_na_kategorie(self):
        """Kategorie jsou navíc pro procházení, ne náhrada za knihu jako
        celek — ta musí jít jedním odkazem/setlistem nezávisle na nich."""
        self.client.force_authenticate(self.admin)
        plan = {
            "pisne": [
                {"kod": 101, "nazev": "A", "stranky": [1]},
                {"kod": 205, "nazev": "B", "stranky": [2]},
            ],
            "kategorie": [{"digit": "1", "nazev": "Ploužáky", "vytvorit": True}],
            "cely_zpevnik": {"nazev": "ŠUBAPS zpěvník 2026"},
        }
        response = self.zavolej(self.kniha(2), plan)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

        cely = Zpevnik.objects.get(nazev="ŠUBAPS zpěvník 2026")
        self.assertIsNone(cely.slozka)
        self.assertEqual(sorted(cely.polozky.values_list("kod", flat=True)), [101, 205])
        # kod 205 nebyl v žádné vytvořené kategorii, ale v celé knize být musí
        plouzaky = Zpevnik.objects.get(nazev="Ploužáky")
        self.assertEqual(list(plouzaky.polozky.values_list("kod", flat=True)), [101])

    def test_cely_zpevnik_je_povinny(self):
        """Bod 4: import je vždycky DO KONKRÉTNÍHO zpěvníku — na rozdíl od
        dřívějška (`vytvorit: False`/chybějící pole = přeskočit) teď bez
        `cely_zpevnik` neprojde vůbec."""
        self.client.force_authenticate(self.admin)
        response = self.zavolej(
            self.kniha(1), {"pisne": [{"kod": 101, "nazev": "A", "stranky": [1]}]}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("cely_zpevnik", response.data)
        self.assertEqual(Pisen.objects.count(), 0)

    def test_cily_zpevnik_existujici_podle_id(self):
        """`existujici_id` cílí přesně na jeden konkrétní zpěvník bez
        spoléhání na shodu názvu (na rozdíl od dřívějšího get_or_create)."""
        self.client.force_authenticate(self.admin)
        cil = Zpevnik.objects.create(nazev="Repertoár kapely")
        plan = {
            "pisne": [{"kod": 101, "nazev": "A", "stranky": [1]}],
            "cely_zpevnik": {"existujici_id": cil.id},
        }
        response = self.zavolej(self.kniha(1), plan)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(list(cil.polozky.values_list("kod", flat=True)), [101])

    def test_novy_cil_se_stejnym_nazvem_jako_existujici_zpevnik_odmitnut(self):
        """`nazev` je pro NOVÝ zpěvník — pokud už jméno existuje, appka to
        neslije potichu (jako dřívější get_or_create), ale odmítne s jasnou
        hláškou ať uživatel vybere „existující“."""
        self.client.force_authenticate(self.admin)
        Zpevnik.objects.create(nazev="Kniha")
        plan = self.zakladni_plan()
        plan["cely_zpevnik"] = {"nazev": "Kniha"}
        response = self.zavolej(self.kniha(3), plan)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("cely_zpevnik", response.data)
        self.assertEqual(Pisen.objects.count(), 0)


class AkordovyZapisSerializerTests(TestCase):
    """Validace schématu 2 (viz PC_zpevnik_akordovy_zapis_upravy.md) —
    čisté serializerové testy, bez DB/HTTP. Schéma 1 se NEPODPORUJE
    (viz test_schema_1_odmitnuto) — v produkci nikdy nic nebylo, není co
    převádět."""

    def zaklad(self, **prepis):
        data = {
            "schema": 2,
            "takt": {"dob": 4, "hodnota": 4},
            "sekce": [
                {
                    "nazev": "Sloka",
                    "radky": [{"takty": [{"bunky": ["A", "", "", ""]}]}],
                    "repetice": [],
                }
            ],
        }
        data.update(prepis)
        return data

    def test_platny_zapis_projde(self):
        serializer = AkordovyZapisSerializer(data=self.zaklad())
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_schema_1_odmitnuto(self):
        data = self.zaklad(schema=1)
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_pocet_bunek_musi_sedet_s_efektivnim_taktem(self):
        data = self.zaklad(
            sekce=[{"nazev": "X", "radky": [{"takty": [{"bunky": ["A", "G", "C"]}]}], "repetice": []}]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_vlastni_takt_na_baru_prepise_ocekavany_pocet_bunek(self):
        # 2 buňky sedí s vlastním přepisem 2/4, i když výchozí je 4/4.
        data = self.zaklad(
            sekce=[
                {
                    "nazev": "X",
                    "radky": [{"takty": [{"bunky": ["A", ""], "takt": {"dob": 2, "hodnota": 4}}]}],
                    "repetice": [],
                }
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_vlastni_takt_se_spatnym_poctem_bunek_odmitnut(self):
        data = self.zaklad(
            sekce=[
                {
                    "nazev": "X",
                    # takt 2/4 očekává 2 buňky, tady jsou 4
                    "radky": [{"takty": [{"bunky": ["A", "", "", ""], "takt": {"dob": 2, "hodnota": 4}}]}],
                    "repetice": [],
                }
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_repetice_pres_vic_radku_jedne_sekce_projde(self):
        # sekce se 2 řádky po 2 taktech (dob=4 => 8 bunek/radek), repetice
        # 0..3 sahá přes OBA řádky (takty 0,1 na 1. řádku, 2,3 na 2.)
        data = self.zaklad(
            sekce=[
                {
                    "nazev": "X",
                    "radky": [
                        {"takty": [{"bunky": ["A", "", "", ""]}, {"bunky": ["B", "", "", ""]}]},
                        {"takty": [{"bunky": ["C", "", "", ""]}, {"bunky": ["D", "", "", ""]}]},
                    ],
                    "repetice": [{"od_taktu": 0, "do_taktu": 3, "krat": 2}],
                }
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_prekryvajici_se_repetice_odmitnuty(self):
        data = self.zaklad(
            sekce=[
                {
                    "nazev": "X",
                    "radky": [{"takty": [{"bunky": ["A", "", "", ""]}] * 4}],
                    "repetice": [
                        {"od_taktu": 0, "do_taktu": 2, "krat": 2},
                        {"od_taktu": 1, "do_taktu": 3, "krat": 2},
                    ],
                }
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_repetice_mimo_sekci_odmitnuta(self):
        data = self.zaklad(
            sekce=[
                {
                    "nazev": "X",
                    "radky": [{"takty": [{"bunky": ["A", "", "", ""]}] * 2}],
                    "repetice": [{"od_taktu": 0, "do_taktu": 5, "krat": 2}],
                }
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_nesousedici_repetice_se_nepovazuji_za_prekryv(self):
        data = self.zaklad(
            sekce=[
                {
                    "nazev": "X",
                    "radky": [{"takty": [{"bunky": ["A", "", "", ""]}] * 6}],
                    "repetice": [
                        {"od_taktu": 0, "do_taktu": 1, "krat": 2},
                        {"od_taktu": 2, "do_taktu": 3, "krat": 3},
                    ],
                }
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_prilis_mnoho_radku_celkem_odmitnuto(self):
        # 200 limit je SOUČET řádků přes všechny sekce, ne per-sekce.
        data = self.zaklad(
            sekce=[
                {"nazev": "", "radky": [{"takty": [{"bunky": ["A", "", "", ""]}]}]} for _ in range(201)
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_prilis_mnoho_sekci_odmitnuto(self):
        data = self.zaklad(
            sekce=[
                {"nazev": "", "radky": [{"takty": [{"bunky": ["A", "", "", ""]}]}]} for _ in range(51)
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_prilis_dlouha_bunka_odmitnuta(self):
        data = self.zaklad(
            sekce=[{"nazev": "X", "radky": [{"takty": [{"bunky": ["A" * 17, "", "", ""]}]}]}]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_prazdna_sekce_povolena(self):
        serializer = AkordovyZapisSerializer(data=self.zaklad(sekce=[]))
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_sekce_bez_radku_povolena(self):
        # Sekce jen s nadpisem, bez taktů (editor: smazání úplně posledního
        # taktu sekci na tohle nechá, viz akordovyModel.odeberTaktZeSekce) —
        # `radky: []` musí projít, i beze změny výchozího `takt`.
        data = self.zaklad(sekce=[{"nazev": "Interlude", "radky": [], "repetice": []}])
        serializer = AkordovyZapisSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["sekce"][0]["radky"], [])

    def test_sekce_bez_radku_a_bez_nazvu_take_povolena(self):
        data = self.zaklad(sekce=[{"nazev": "", "radky": [], "repetice": []}])
        serializer = AkordovyZapisSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_sekce_bez_radku_s_repetici_odmitnuta(self):
        # V sekci bez taktů nemá repetice co indexovat — jakýkoliv rozsah
        # je nutně "mimo sekci" (0 taktů celkem).
        data = self.zaklad(
            sekce=[
                {
                    "nazev": "Interlude",
                    "radky": [],
                    "repetice": [{"od_taktu": 0, "do_taktu": 0, "krat": 2}],
                }
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def _sekce_s_10_takty(self, **prepis):
        radky = [{"takty": [{"bunky": ["A", "", "", ""]}] * 10}]
        sekce = {"nazev": "X", "radky": radky, "repetice": [], "volty": []}
        sekce.update(prepis)
        return sekce

    def test_volta_uvnitr_repetice_povolena(self):
        # Přesně příklad ze zadání: repetice 6-7, volta 1 UVNITŘ ní.
        data = self.zaklad(
            sekce=[
                self._sekce_s_10_takty(
                    repetice=[{"od_taktu": 4, "do_taktu": 7, "krat": 2}],
                    volty=[{"cislo": 1, "od_taktu": 6, "do_taktu": 7}],
                )
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_volta_hned_za_repetici_povolena(self):
        data = self.zaklad(
            sekce=[
                self._sekce_s_10_takty(
                    repetice=[{"od_taktu": 4, "do_taktu": 7, "krat": 2}],
                    volty=[{"cislo": 2, "od_taktu": 8, "do_taktu": 9}],
                )
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_prima_a_secunda_volta_spolu_povoleny(self):
        # Celý příklad ze zadání najednou - 1. UVNITŘ repetice, 2. HNED ZA ní.
        data = self.zaklad(
            sekce=[
                self._sekce_s_10_takty(
                    repetice=[{"od_taktu": 4, "do_taktu": 7, "krat": 2}],
                    volty=[
                        {"cislo": 1, "od_taktu": 6, "do_taktu": 7},
                        {"cislo": 2, "od_taktu": 8, "do_taktu": 9},
                    ],
                )
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_volta_s_mezerou_za_repetici_odmitnuta(self):
        # "hned za" - MEZERA (takt 9, ne 8) repetici nesplňuje.
        data = self.zaklad(
            sekce=[
                self._sekce_s_10_takty(
                    repetice=[{"od_taktu": 4, "do_taktu": 7, "krat": 2}],
                    volty=[{"cislo": 2, "od_taktu": 9, "do_taktu": 9}],
                )
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_volta_bez_jakekoliv_repetice_odmitnuta(self):
        data = self.zaklad(
            sekce=[self._sekce_s_10_takty(volty=[{"cislo": 1, "od_taktu": 2, "do_taktu": 3}])]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_volta_castecne_prekryvajici_repetici_ale_ne_cela_uvnitr_odmitnuta(self):
        # od_taktu(3) je PŘED repetici (4-7) - není to "uvnitř" ani "hned za".
        data = self.zaklad(
            sekce=[
                self._sekce_s_10_takty(
                    repetice=[{"od_taktu": 4, "do_taktu": 7, "krat": 2}],
                    volty=[{"cislo": 1, "od_taktu": 3, "do_taktu": 5}],
                )
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_prekryvajici_se_volty_odmitnuty(self):
        data = self.zaklad(
            sekce=[
                self._sekce_s_10_takty(
                    repetice=[{"od_taktu": 4, "do_taktu": 7, "krat": 2}],
                    volty=[
                        {"cislo": 1, "od_taktu": 6, "do_taktu": 7},
                        {"cislo": 2, "od_taktu": 7, "do_taktu": 7},
                    ],
                )
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_volta_mimo_sekci_odmitnuta(self):
        data = self.zaklad(
            sekce=[
                self._sekce_s_10_takty(
                    repetice=[{"od_taktu": 4, "do_taktu": 9, "krat": 2}],
                    volty=[{"cislo": 1, "od_taktu": 8, "do_taktu": 10}],
                )
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_volta_cislo_mimo_rozsah_odmitnuta(self):
        data = self.zaklad(
            sekce=[
                self._sekce_s_10_takty(
                    repetice=[{"od_taktu": 4, "do_taktu": 7, "krat": 2}],
                    volty=[{"cislo": 5, "od_taktu": 6, "do_taktu": 7}],
                )
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())

    def test_volta_do_taktu_pred_od_taktu_odmitnuta(self):
        data = self.zaklad(
            sekce=[
                self._sekce_s_10_takty(
                    repetice=[{"od_taktu": 4, "do_taktu": 7, "krat": 2}],
                    volty=[{"cislo": 1, "od_taktu": 7, "do_taktu": 6}],
                )
            ]
        )
        serializer = AkordovyZapisSerializer(data=data)
        self.assertFalse(serializer.is_valid())


class AkordyPdfMrizkaTests(TestCase):
    """Mřížka akordového PDF (zpevnik/akordy_pdf.py), schéma 2: ŘÁDEK SE
    NIKDY NEZALAMUJE — delší než 4 takty výchozího taktu zmenší CELÝ
    dokument, ne jen ten řádek. Prázdná doba má VŽDY tečku (nikdy se
    nepotlačuje, viz oprava bodu 4) a akord nesmí zasahovat do sousední
    doby — místo lokálního zmenšování písma se rozšíří jen POSTIŽENÁ doba
    na šířku textu (viz oprava bodu 5). Šířka doby se počítá PER POZICE
    NAPŘÍČ CELÝM DOKUMENTEM (viz oprava "zarovnání do mřížky"), ne uvnitř
    jednotlivého taktu — takže taktové čáry jsou ve všech řádcích ve
    stejné svislici, i když se řádky liší obsahem."""

    def test_prazdna_doba_ma_zakladni_sirku(self):
        from zpevnik.akordy_pdf import _sirka_doby

        self.assertEqual(_sirka_doby("", 40, 17.5), 40)

    def test_kratky_akord_se_vejde_do_zakladni_sirky(self):
        from zpevnik.akordy_pdf import _sirka_doby

        self.assertEqual(_sirka_doby("C", 40, 17.5), 40)

    def test_dlouhy_akord_rozsiri_dobu_na_sirku_textu_plus_rezervu(self):
        from reportlab.pdfbase import pdfmetrics

        from zpevnik.akordy_pdf import (
            BAS_POMER_VELIKOSTI,
            FONT_AKORD,
            REZERVA_MEZI_AKORDY,
            _sirka_doby,
            _zaregistruj_fonty,
        )

        _zaregistruj_fonty()
        text = "Gmaj7/D"
        sirka = _sirka_doby(text, 20, 17.5)
        # Akord celou velikostí + bas ("/D") zmenšený — tak se i kreslí.
        ocekavana = (
            pdfmetrics.stringWidth("Gmaj7", FONT_AKORD, 17.5)
            + pdfmetrics.stringWidth("/D", FONT_AKORD, 17.5 * BAS_POMER_VELIKOSTI)
            + REZERVA_MEZI_AKORDY
        )
        self.assertGreater(sirka, 20)
        self.assertAlmostEqual(sirka, ocekavana)

    def test_sirky_pozic_pro_kratke_akordy_je_zakladni_na_kazde_pozici(self):
        from zpevnik.akordy_pdf import _sirky_pozic

        radky = [{"takty": [{"bunky": ["C", "", "", ""]}]}]
        self.assertEqual(_sirky_pozic(radky, 40, 17.5), [40, 40, 40, 40])

    def test_takt_s_prepisem_na_2_doby_ma_presne_2x_zakladni_sirku_kdyz_prazdny(self):
        # Regrese k opravenému bodu 9: badge "2/4" nesmí mít za sebou žádné
        # navíc místo, pokud jsou obě doby prázdné/krátké a nic jinde v
        # dokumentu na těch pozicích nerozšiřuje.
        from zpevnik.akordy_pdf import _sirky_pozic

        radky = [{"takty": [{"bunky": ["G", "C"], "takt": {"dob": 2, "hodnota": 4}}]}]
        self.assertEqual(_sirky_pozic(radky, 40, 17.5), [40, 40])

    def test_sirky_pozic_je_globalni_max_pres_vsechny_radky_na_stejne_pozici(self):
        # Přímo srdce opravy "zarovnání do mřížky": dlouhý akord v JEDNOM
        # řádku na pozici 2 rozšíří POZICI 2 pro VŠECHNY řádky dokumentu,
        # ne jen svůj vlastní takt — jinak by taktové čáry nebyly pod
        # sebou (přesně bug, co se opravoval).
        from zpevnik.akordy_pdf import _sirky_pozic

        radky = [
            {"takty": [{"bunky": ["A", "", "Gmaj7", ""]}]},
            {"takty": [{"bunky": ["C", "", "", ""]}]},
        ]
        sirky = _sirky_pozic(radky, 40, 17.5)
        self.assertGreater(sirky[2], 40)
        self.assertEqual(sirky[0], 40)
        self.assertEqual(sirky[1], 40)
        self.assertEqual(sirky[3], 40)

    def test_kratsi_radek_neomezuje_sirku_pozic_za_svym_koncem(self):
        from zpevnik.akordy_pdf import _sirky_pozic

        radky = [
            {"takty": [{"bunky": ["C"]}]},
            {"takty": [{"bunky": ["D", "", "Gmaj7", ""]}]},
        ]
        sirky = _sirky_pozic(radky, 40, 17.5)
        self.assertEqual(len(sirky), 4)
        self.assertGreater(sirky[2], 40)

    def test_pozice_zacatku_taktu_scita_delky_predchozich_taktu(self):
        from zpevnik.akordy_pdf import _pozice_zacatku_taktu

        radek = {
            "takty": [
                {"bunky": ["A", "", "", ""]},
                {"bunky": ["G", "C"]},
                {"bunky": ["E"]},
            ]
        }
        self.assertEqual(_pozice_zacatku_taktu(radek, 0), 0)
        self.assertEqual(_pozice_zacatku_taktu(radek, 1), 4)
        self.assertEqual(_pozice_zacatku_taktu(radek, 2), 6)

    def test_taktove_cary_ve_dvou_ruznych_radcich_jsou_ve_stejne_pozici(self):
        # End-to-end ověření celé opravy: dva řádky, jeden s dlouhým
        # akordem, druhý bez — hranice mezi 1. a 2. taktem musí vyjít
        # STEJNĚ pro oba, i když jsou jinak obsahem různě "těžké".
        from zpevnik.akordy_pdf import _sirky_pozic, _x_pozice_taktu

        radek_s_dlouhym = {
            "takty": [{"bunky": ["A", "", "Gmaj7", ""]}, {"bunky": ["D", "", "", ""]}]
        }
        radek_kratky = {"takty": [{"bunky": ["C", "", "", ""]}, {"bunky": ["E", "", "", ""]}]}
        sirky = _sirky_pozic([radek_s_dlouhym, radek_kratky], 40, 17.5)

        hranice_dlouhy = _x_pozice_taktu(radek_s_dlouhym, sirky, 1)
        hranice_kratky = _x_pozice_taktu(radek_kratky, sirky, 1)
        self.assertEqual(hranice_dlouhy, hranice_kratky)
        self.assertGreater(hranice_dlouhy, 4 * 40)

    def test_mezery_znacek_repetice_zacatek_a_konec_mid_radku(self):
        from zpevnik.akordy_pdf import (
            SIRKA_ZNACKY_ZACATEK_REPETICE,
            VELIKOST_REPETICE_N,
            _mezery_znacek_repetice,
            _radky_s_metadaty,
            _zaregistruj_fonty,
        )

        _zaregistruj_fonty()
        sekce = [
            {
                "nazev": "S",
                "radky": [{"takty": [{"bunky": ["A"]}, {"bunky": ["B"]}, {"bunky": ["C"]}, {"bunky": ["D"]}]}],
                # repetice na taktech 1-2 (0-based) - ZAČÍNÁ i KONČÍ
                # uprostřed řádku (ne na taktu 0, ne na posledním taktu 3).
                "repetice": [{"od_taktu": 1, "do_taktu": 2, "krat": 2}],
            }
        ]
        polozky = _radky_s_metadaty(sekce)
        vlevo, vpravo = _mezery_znacek_repetice(polozky, VELIKOST_REPETICE_N)

        self.assertEqual(vlevo, {1: SIRKA_ZNACKY_ZACATEK_REPETICE})
        self.assertEqual(set(vpravo.keys()), {2})
        self.assertGreater(vpravo[2], 0)

    def test_znacka_konce_repetice_uprostred_radku_nezasahuje_do_dalsiho_taktu(self):
        # Regrese k bodu 1 PC_zpevnik_akordy_ovladani.md: ':|' + '×N' na
        # konci repetice uprostřed řádku nesmí přepsat akord následujícího
        # taktu (viz "Don't Bring Me Down", refrén: ×2 na G). Dva řádky -
        # jeden s repeticí končící uprostřed (takt index 1 ze 4), druhý bez
        # repetice - taktové čáry musí vyjít stejně (sdílená mřížka), a
        # '×N' text se musí vejít do rezervovaného místa PŘED další takt.
        from reportlab.pdfbase import pdfmetrics

        from zpevnik.akordy_pdf import (
            FONT_POPISEK_TUCNE,
            ODSTUP_ZA_ZNACKOU_KONCE,
            ODSTUP_ZNACKY_KONCE_OD_CARY,
            VELIKOST_REPETICE_N,
            _mezery_znacek_repetice,
            _radky_s_metadaty,
            _rozsir_sirky_pro_znacky,
            _sirky_pozic,
            _x_pozice_taktu,
            _zaregistruj_fonty,
        )

        _zaregistruj_fonty()
        sekce = [
            {
                "nazev": "S repeticí",
                "radky": [{"takty": [{"bunky": ["A"]}, {"bunky": ["B"]}, {"bunky": ["C"]}, {"bunky": ["D"]}]}],
                "repetice": [{"od_taktu": 0, "do_taktu": 1, "krat": 2}],
            },
            {
                "nazev": "Bez repetice",
                "radky": [{"takty": [{"bunky": ["E"]}, {"bunky": ["F"]}, {"bunky": ["G"]}, {"bunky": ["H"]}]}],
                "repetice": [],
            },
        ]
        polozky = _radky_s_metadaty(sekce)
        radek_s_rep, radek_bez_rep = polozky[0]["radek"], polozky[1]["radek"]
        radky = [p["radek"] for p in polozky]

        sirka_doby_zakladni, velikost_akordu = 40, 17.5
        sirky = _sirky_pozic(radky, sirka_doby_zakladni, velikost_akordu)
        vlevo, vpravo = _mezery_znacek_repetice(polozky, VELIKOST_REPETICE_N)
        sirky = _rozsir_sirky_pro_znacky(sirky, vlevo, vpravo)

        # Taktové čáry PO taktu 1 (hranice před taktem 2) ve stejné
        # svislici pro OBA řádky, přestože jen jeden má repetici na
        # týhle pozici - to je celý smysl sdílené mřížky pozic.
        hranice_s_rep = _x_pozice_taktu(radek_s_rep, sirky, 2)
        hranice_bez_rep = _x_pozice_taktu(radek_bez_rep, sirky, 2)
        self.assertEqual(hranice_s_rep, hranice_bez_rep)
        # a je znatelně širší než bez rezervy (jinak by test neověřoval nic).
        self.assertGreater(hranice_s_rep, 2 * sirka_doby_zakladni)

        # '×2' text (stejná logika jako _kresli_repetici) musí SKONČIT
        # PŘED touhle hranicí, s odstupem ODSTUP_ZA_ZNACKOU_KONCE - žádný
        # překryv s akordem taktu 2 ('C').
        mezera_konce = vpravo[1]
        x_konec_znacky = hranice_s_rep - mezera_konce
        sirka_textu = pdfmetrics.stringWidth("×2", FONT_POPISEK_TUCNE, VELIKOST_REPETICE_N)
        konec_textu = x_konec_znacky + ODSTUP_ZNACKY_KONCE_OD_CARY + sirka_textu
        self.assertLessEqual(konec_textu, hranice_s_rep - ODSTUP_ZA_ZNACKOU_KONCE + 0.01)

    def test_volty_v_radku_najde_jen_volty_ktere_radek_zasahuji(self):
        from zpevnik.akordy_pdf import _volty_v_radku

        sekce = {
            "volty": [
                {"cislo": 1, "od_taktu": 0, "do_taktu": 1},  # v prvnim radku (0-3)
                {"cislo": 2, "od_taktu": 5, "do_taktu": 5},  # v druhem radku (4-7)
            ]
        }
        self.assertEqual(len(_volty_v_radku(sekce, 0, 4)), 1)
        self.assertEqual(_volty_v_radku(sekce, 0, 4)[0]["cislo"], 1)
        self.assertEqual(len(_volty_v_radku(sekce, 4, 8)), 1)
        self.assertEqual(_volty_v_radku(sekce, 4, 8)[0]["cislo"], 2)

    def test_ma_navic_nad_radkem_kvuli_volte_i_bez_badge(self):
        from zpevnik.akordy_pdf import _ma_navic_nad_radkem

        sekce = {"volty": [{"cislo": 1, "od_taktu": 0, "do_taktu": 1}]}
        radek = {"takty": [{"bunky": ["A", "", "", ""]}] * 4}
        polozka = {"typ": "radek", "radek": radek, "sekce": sekce, "od_g": 0, "do_g": 4}
        self.assertTrue(_ma_navic_nad_radkem(polozka))

        polozka_bez_volty = {"typ": "radek", "radek": radek, "sekce": {"volty": []}, "od_g": 0, "do_g": 4}
        self.assertFalse(_ma_navic_nad_radkem(polozka_bez_volty))

    def test_volta_zavorka_koncici_soucasne_s_repetici_nezasahuje_do_znacky_konce(self):
        # Regrese k nálezu při ladění bodu 5: volta, co končí PŘESNĚ na
        # stejné pozici jako repetice (běžný případ - "volta 1" těsně
        # před ':|'), musí svojí závorkou skončit PŘED rezervou pro '×N',
        # ne za ní (jinak by přesahovala přes okraj stránky).
        from zpevnik.akordy_pdf import (
            OKRAJ,
            SIRKA_GUTTERU,
            SIRKA_STRANKY,
            VELIKOST_AKORDU,
            VELIKOST_REPETICE_N,
            POCET_TAKTU_NA_RADEK,
            TECHNICKY_MIN_VELIKOST,
            _mezery_znacek_repetice,
            _najdi_scale,
            _pozice_zacatku_taktu,
            _radky_s_metadaty,
            _rozsir_sirky_pro_znacky,
            _sirky_pozic,
            _x_pozice_taktu,
            _zaregistruj_fonty,
        )

        _zaregistruj_fonty()
        sekce = [
            {
                "nazev": "S",
                "radky": [{"takty": [{"bunky": ["A"]}, {"bunky": ["B"]}, {"bunky": ["C"]}, {"bunky": ["D"]}]}],
                "repetice": [{"od_taktu": 0, "do_taktu": 3, "krat": 2}],
                "volty": [{"cislo": 1, "od_taktu": 2, "do_taktu": 3}],
            }
        ]
        polozky = _radky_s_metadaty(sekce)
        polozky_radek = [p for p in polozky if p["typ"] == "radek"]
        radek = polozky_radek[0]["radek"]
        sirka_obsahu = SIRKA_STRANKY - 2 * OKRAJ - SIRKA_GUTTERU
        scale = _najdi_scale(polozky_radek, sirka_obsahu, 4)
        sirka_doby_zakladni = (sirka_obsahu / (POCET_TAKTU_NA_RADEK * 4)) * scale
        velikost_akordu = max(VELIKOST_AKORDU * scale, TECHNICKY_MIN_VELIKOST)
        velikost_repetice_n = max(VELIKOST_REPETICE_N * scale, TECHNICKY_MIN_VELIKOST)
        sirky = _sirky_pozic([radek], sirka_doby_zakladni, velikost_akordu)
        vlevo, vpravo = _mezery_znacek_repetice(polozky_radek, velikost_repetice_n)
        sirky = _rozsir_sirky_pro_znacky(sirky, vlevo, vpravo)

        # volta konci na taktu 3 (index 3, posledni takt radku) - stejne
        # jako repetice - takze p_konec_volty == p_konec_repetice.
        p_konec_volty = _pozice_zacatku_taktu(radek, 3) + len(radek["takty"][3]["bunky"]) - 1
        posun_konce = vpravo.get(p_konec_volty, 0.0)
        self.assertGreater(posun_konce, 0)

        x_konec_hranice = _x_pozice_taktu(radek, sirky, 4)
        x_konec_zavorky = x_konec_hranice - posun_konce
        x_konec_znacky_repetice = x_konec_hranice - vpravo[p_konec_volty]
        # zavorka konci PŘESNĚ tam, kde zacina rezerva pro ':|'+'×N', ne za ni.
        self.assertAlmostEqual(x_konec_zavorky, x_konec_znacky_repetice)

    def test_dokument_s_repetici_a_voltou_v_pdf_projde(self):
        from zpevnik import akordy_pdf

        class FakePisen:
            nazev = "Test"
            interpret = ""

        zapis = self._zapis(
            [
                {
                    "nazev": "Sloka",
                    "radky": [{"takty": [{"bunky": ["A"]}, {"bunky": ["B"]}, {"bunky": ["C"]}, {"bunky": ["D"]}]}],
                    "repetice": [{"od_taktu": 0, "do_taktu": 3, "krat": 2}],
                    "volty": [{"cislo": 1, "od_taktu": 2, "do_taktu": 3}],
                }
            ],
            dob=1,
        )
        pdf = akordy_pdf.vygeneruj_pdf(FakePisen(), zapis)
        self.assertEqual(pdf[:5], b"%PDF-")

    def test_vyska_obsahu_bez_mezery_za_posledni_polozkou(self):
        # Dokument je jedna souvislá stránka (viz modul docstring) — mezera
        # se přidává jen MEZI položkami, ne za úplně poslední (nic už po ní
        # nenásleduje). Dvě položky téže sekce: výška = 2 řádky + JEDNA
        # mezera mezi nimi, ne dvě.
        from zpevnik.akordy_pdf import (
            MEZERA_RADKU_STEJNA_SEKCE,
            VYSKA_RADKU,
            _vyska_obsahu,
        )

        prazdna_sekce = {"volty": []}
        spolecne = {
            "typ": "radek",
            "radek": {"takty": [{"bunky": [""]}]},
            "sekce": prazdna_sekce,
            "od_g": 0,
            "do_g": 1,
        }
        radek = {**spolecne, "je_prvni_v_sekci": True, "je_posledni_v_sekci": False}
        posledni = {**spolecne, "je_prvni_v_sekci": False, "je_posledni_v_sekci": True}
        vyska = _vyska_obsahu([radek, posledni], scale=1.0)
        self.assertAlmostEqual(vyska, 2 * VYSKA_RADKU + MEZERA_RADKU_STEJNA_SEKCE)

    def test_husta_pisen_zustane_na_jedne_strance_i_pri_nizkem_scale(self):
        # Regrese k ZRUŠENÉMU chování (viz modul docstring): dřív sdílená
        # mřížka přes moc řádků srážela scale a stránkování na výšku
        # reagovalo děním víc stránek. Teď žádné stránkování není — hustá
        # "písnička" se scale pod 1.0 kvůli širokým akordům musí pořád
        # vyjít jako JEDNA (vyšší) stránka.
        from zpevnik import akordy_pdf

        class FakePisen:
            nazev = "Test"
            interpret = ""

        # 12 řádků (4 takty po 4 dobách = 16 pozic), každý má "G#m7" na
        # JINÉ z prvních 12 pozic — žádný řádek sám o sobě není široký (jen
        # 1 široký akord v něm), ale mřížka sdílená přes všech 12 rozšíří
        # 12 pozic najednou, takže scale vyjde pod 1.0.
        radky_data = []
        for i in range(12):
            bunky = ["C", "", "", ""] * 4
            bunky[i] = "G#m7"
            takty = [{"bunky": bunky[t * 4 : t * 4 + 4]} for t in range(4)]
            radky_data.append({"takty": takty})
        zapis = self._zapis([{"nazev": "A", "radky": radky_data, "repetice": []}])

        pdf = akordy_pdf.vygeneruj_pdf(FakePisen(), zapis)

        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(pdf))
        self.assertEqual(len(reader.pages), 1)

    def test_radky_s_metadaty_sekce_bez_radku_je_polozka_typu_nadpis(self):
        from zpevnik.akordy_pdf import _radky_s_metadaty

        sekce = [
            {"nazev": "Intro", "radky": [], "repetice": []},
            {"nazev": "Sloka", "radky": [{"takty": [{"bunky": ["A"]}]}], "repetice": []},
        ]
        polozky = _radky_s_metadaty(sekce)
        self.assertEqual(len(polozky), 2)
        self.assertEqual(polozky[0]["typ"], "nadpis")
        self.assertNotIn("radek", polozky[0])
        self.assertTrue(polozky[0]["je_prvni_v_sekci"])
        self.assertTrue(polozky[0]["je_posledni_v_sekci"])
        self.assertEqual(polozky[1]["typ"], "radek")

    def _zapis(self, sekce, dob=4, hodnota=4):
        return {"schema": 2, "takt": {"dob": dob, "hodnota": hodnota}, "tempo": None, "sekce": sekce}

    def test_ctyri_takty_vychoziho_taktu_nezmensi_dokument(self):
        from zpevnik.akordy_pdf import vygeneruj_pdf

        class FakePisen:
            nazev = "Test"
            interpret = ""

        zapis = self._zapis(
            [
                {
                    "nazev": "A",
                    "radky": [{"takty": [{"bunky": ["A", "", "", ""]}] * 4}],
                    "repetice": [],
                }
            ]
        )
        pdf = vygeneruj_pdf(FakePisen(), zapis)
        self.assertEqual(pdf[:5], b"%PDF-")

    def test_delsi_radek_nez_4_takty_se_nezalomi_zmensi_dokument(self):
        # 4 takty 4/4 + 1 takt 2/4 = 18 dob > 16 (4*4) -> CELÝ dokument se
        # zmenší (scale = 16/18), řádek zůstane jeden, žádné auto-zalomení.
        from zpevnik import akordy_pdf

        class FakePisen:
            nazev = "Test"
            interpret = ""

        zapis = self._zapis(
            [
                {
                    "nazev": "A",
                    "radky": [
                        {
                            "takty": [{"bunky": ["A", "", "", ""]}] * 4
                            + [{"bunky": ["E", ""], "takt": {"dob": 2, "hodnota": 4}}]
                        }
                    ],
                    "repetice": [],
                }
            ]
        )
        pdf = akordy_pdf.vygeneruj_pdf(FakePisen(), zapis)
        self.assertEqual(pdf[:5], b"%PDF-")
        # jen jedna stránka (žádné zalomení řádku ani stránky u tak krátkého
        # zápisu) — PDF s jednou stránkou má v bytech přesně jeden "/Type /Page"
        # (ne /Pages, ten je vždy) mimo katalog; jednodušší a stabilnější
        # ověření je přes pypdf.
        from pypdf import PdfReader
        import io

        reader = PdfReader(io.BytesIO(pdf))
        self.assertEqual(len(reader.pages), 1)

    def test_sekce_bez_radku_v_pdf_projde(self):
        # Sekce jen s nadpisem (Intro) vedle normální sekce s obsahem -
        # vygeneruj_pdf nesmí spadnout, jen vykreslí Intro jako samotný
        # nadpis bez mřížky (viz akordy_pdf docstring).
        from zpevnik import akordy_pdf

        class FakePisen:
            nazev = "Test"
            interpret = ""

        zapis = self._zapis(
            [
                {"nazev": "Intro", "radky": [], "repetice": []},
                {
                    "nazev": "Sloka",
                    "radky": [{"takty": [{"bunky": ["A", "", "", ""]}] * 4}],
                    "repetice": [],
                },
            ]
        )
        pdf = akordy_pdf.vygeneruj_pdf(FakePisen(), zapis)
        self.assertEqual(pdf[:5], b"%PDF-")

        from pypdf import PdfReader
        import io

        reader = PdfReader(io.BytesIO(pdf))
        self.assertEqual(len(reader.pages), 1)

    def test_dokument_jen_z_nadpisu_bez_radku_v_pdf_projde(self):
        # Krajní případ: žádná sekce v celém dokumentu nemá řádky - mřížka
        # (scale i sirky_pozic) se počítá z prázdného seznamu.
        from zpevnik import akordy_pdf

        class FakePisen:
            nazev = "Test"
            interpret = ""

        zapis = self._zapis(
            [
                {"nazev": "Intro", "radky": [], "repetice": []},
                {"nazev": "Outro", "radky": [], "repetice": []},
            ]
        )
        pdf = akordy_pdf.vygeneruj_pdf(FakePisen(), zapis)
        self.assertEqual(pdf[:5], b"%PDF-")


class VerzeAkordyVytvoreniTests(TestCase):
    """POST /api/pisne/<id>/verze-akordy/ — nová akordová verze."""

    def setUp(self):
        self.pisen = Pisen.objects.create(nazev="Chord song", interpret="Kapela")
        self.clen = User.objects.create_user("clen-akordy", password="heslo123")
        self.client = APIClient()

    def test_prazdne_telo_vyrobi_prazdny_zapis_a_pdf(self):
        self.client.force_authenticate(self.clen)
        response = self.client.post(f"/api/pisne/{self.pisen.id}/verze-akordy/")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        verze = VerzePisne.objects.get(id=response.data["id"])
        self.assertEqual(verze.zdroj, VerzePisne.ZDROJ_AKORDY)
        self.assertEqual(verze.stav, VerzePisne.STAV_PERSONAL)
        self.assertEqual(verze.vlastnik_id, self.clen.id)
        self.assertTrue(verze.soubor)
        with verze.soubor.open("rb") as f:
            self.assertEqual(f.read(5), b"%PDF-")

    def test_telo_s_akordy_se_ulozi(self):
        self.client.force_authenticate(self.clen)
        telo = {
            "akordy": {
                "schema": 2,
                "takt": {"dob": 4, "hodnota": 4},
                "sekce": [
                    {
                        "nazev": "Refrén",
                        "radky": [{"takty": [{"bunky": ["D", "A", "Bm", "G"]}]}],
                        "repetice": [],
                    }
                ],
            }
        }
        response = self.client.post(
            f"/api/pisne/{self.pisen.id}/verze-akordy/", telo, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        verze = VerzePisne.objects.get(id=response.data["id"])
        self.assertEqual(verze.akordy["sekce"][0]["nazev"], "Refrén")

    def test_neplatny_akordovy_zapis_odmitnut(self):
        self.client.force_authenticate(self.clen)
        telo = {
            "akordy": {
                "schema": 2,
                "takt": {"dob": 4, "hodnota": 4},
                "sekce": [{"nazev": "X", "radky": [{"takty": [{"bunky": ["A", "B"]}]}]}],
            }
        }
        response = self.client.post(
            f"/api/pisne/{self.pisen.id}/verze-akordy/", telo, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_nepriblasenemu_uzivateli_se_odmita(self):
        response = self.client.post(f"/api/pisne/{self.pisen.id}/verze-akordy/")
        self.assertIn(
            response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
        )


class AkordyApiTests(TestCase):
    """GET/PUT /api/verze-pisni/<id>/akordy/ — roundtrip, práva, regenerace PDF."""

    def setUp(self):
        self.pisen = Pisen.objects.create(nazev="Písnička s akordy")
        self.alice = User.objects.create_user("alice-akordy", password="heslo123")
        self.bob = User.objects.create_user("bob-akordy", password="heslo123")
        self.admin = User.objects.create_user(
            "admin-akordy", password="heslo123", is_staff=True
        )
        self.zapis = {
            "schema": 2,
            "takt": {"dob": 4, "hodnota": 4},
            "tempo": None,
            "sekce": [
                {"nazev": "Sloka", "radky": [{"takty": [{"bunky": ["C", "", "", ""]}]}], "repetice": []}
            ],
        }
        self.verze_akordy = VerzePisne.objects.create(
            pisen=self.pisen,
            zdroj=VerzePisne.ZDROJ_AKORDY,
            stav=VerzePisne.STAV_PERSONAL,
            vlastnik=self.alice,
            akordy=self.zapis,
        )
        self.verze_pdf = VerzePisne.objects.create(
            pisen=self.pisen, zdroj=VerzePisne.ZDROJ_PDF, stav=VerzePisne.STAV_CONFIRMED
        )
        self.client = APIClient()

    def test_vlastnik_precte_svuj_zapis(self):
        self.client.force_authenticate(self.alice)
        response = self.client.get(f"/api/verze-pisni/{self.verze_akordy.id}/akordy/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["sekce"][0]["nazev"], "Sloka")

    def test_cizi_personal_verze_da_404(self):
        self.client.force_authenticate(self.bob)
        response = self.client.get(f"/api/verze-pisni/{self.verze_akordy.id}/akordy/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_admin_vidi_cizi_personal_zapis(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(f"/api/verze-pisni/{self.verze_akordy.id}/akordy/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_akordy_na_pdf_verzi_da_404(self):
        self.client.force_authenticate(self.alice)
        response = self.client.get(f"/api/verze-pisni/{self.verze_pdf.id}/akordy/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_put_prepise_zapis_a_regeneruje_pdf(self):
        self.client.force_authenticate(self.alice)
        puvodni_nazev_souboru = self.verze_akordy.soubor.name if self.verze_akordy.soubor else None
        novy_zapis = {
            "schema": 2,
            "takt": {"dob": 3, "hodnota": 4},
            "tempo": 120,
            "sekce": [
                {"nazev": "Bridge", "radky": [{"takty": [{"bunky": ["Em", "G", "D"]}]}], "repetice": []}
            ],
        }
        response = self.client.put(
            f"/api/verze-pisni/{self.verze_akordy.id}/akordy/", novy_zapis, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertIn("pocet_anotaci_ktere_mohly_ujet", response.data)

        self.verze_akordy.refresh_from_db()
        self.assertEqual(self.verze_akordy.akordy["sekce"][0]["nazev"], "Bridge")
        self.assertEqual(self.verze_akordy.akordy["takt"]["dob"], 3)
        self.assertTrue(self.verze_akordy.soubor)
        self.assertNotEqual(self.verze_akordy.soubor.name, puvodni_nazev_souboru)
        with self.verze_akordy.soubor.open("rb") as f:
            self.assertEqual(f.read(5), b"%PDF-")

    def test_sazba_ukazuje_automat_i_pri_rucni_volbe(self):
        url = f"/api/verze-pisni/{self.verze_akordy.id}/sazba/"
        self.client.force_authenticate(self.alice)
        response = self.client.put(
            f"/api/verze-pisni/{self.verze_akordy.id}/akordy/",
            {**self.zapis, "pdf_taktu_na_radek": 2},
            format="json",
        )
        self.assertEqual(response.data["akordy"]["pdf_taktu_na_radek"], 2)
        self.assertEqual(self.client.get(url).data, {"taktu_na_radek": 4, "scale": 1.0})
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)

    def test_put_vraci_pocet_anotaci_ktere_mohly_ujet(self):
        Anotace.objects.create(
            verze_pisne=self.verze_akordy,
            vlastnik=self.alice,
            data=[
                {"id": "a", "strana": 1, "x": 0.1, "y": 0.1, "sirka": 0.2, "text": "raz"},
                {"id": "b", "strana": 1, "x": 0.3, "y": 0.3, "sirka": 0.2, "text": "dva"},
            ],
        )
        self.client.force_authenticate(self.alice)
        response = self.client.put(
            f"/api/verze-pisni/{self.verze_akordy.id}/akordy/", self.zapis, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["pocet_anotaci_ktere_mohly_ujet"], 2)

    def test_clen_nemuze_prepsat_cizi_potvrzeny_zapis(self):
        cizi = VerzePisne.objects.create(
            pisen=self.pisen,
            zdroj=VerzePisne.ZDROJ_AKORDY,
            stav=VerzePisne.STAV_CONFIRMED,
            akordy=self.zapis,
        )
        self.client.force_authenticate(self.bob)
        response = self.client.put(
            f"/api/verze-pisni/{cizi.id}/akordy/", self.zapis, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_put_s_neplatnym_zapisem_neulozi_nic(self):
        self.client.force_authenticate(self.alice)
        response = self.client.put(
            f"/api/verze-pisni/{self.verze_akordy.id}/akordy/",
            {
                "schema": 2,
                "takt": {"dob": 4, "hodnota": 4},
                "sekce": [{"nazev": "X", "radky": [{"takty": [{"bunky": ["A", "B", "C"]}]}]}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.verze_akordy.refresh_from_db()
        self.assertEqual(self.verze_akordy.akordy, self.zapis)


class PridatPisenDoZpevnikuTests(TestCase):
    """GET dalsi-kod, POST pridat-pisen na ZpevnikViewSet."""

    def setUp(self):
        self.zpevnik = Zpevnik.objects.create(nazev="Zkušebna")
        self.pisen = Pisen.objects.create(nazev="Nová píseň")
        self.clen = User.objects.create_user("clen-pridani", password="heslo123")
        self.client = APIClient()

    def test_navrh_kodu_pro_prazdny_zpevnik_je_101(self):
        self.client.force_authenticate(self.clen)
        response = self.client.get(f"/api/zpevniky/{self.zpevnik.id}/dalsi-kod/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["kod"], 101)

    def test_navrh_kodu_pokracuje_za_nejvyssim(self):
        jina_pisen = Pisen.objects.create(nazev="Jiná")
        PolozkaZpevniku.objects.create(zpevnik=self.zpevnik, pisen=jina_pisen, kod=205)
        self.client.force_authenticate(self.clen)
        response = self.client.get(f"/api/zpevniky/{self.zpevnik.id}/dalsi-kod/")
        self.assertEqual(response.data["kod"], 206)

    def test_clen_muze_pridat_pisen(self):
        self.client.force_authenticate(self.clen)
        response = self.client.post(
            f"/api/zpevniky/{self.zpevnik.id}/pridat-pisen/",
            {"pisen": self.pisen.id, "kod": 101},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            PolozkaZpevniku.objects.filter(
                zpevnik=self.zpevnik, pisen=self.pisen, kod=101
            ).exists()
        )

    def test_kolize_kodu_odmitnuta(self):
        jina_pisen = Pisen.objects.create(nazev="Jiná")
        PolozkaZpevniku.objects.create(zpevnik=self.zpevnik, pisen=jina_pisen, kod=101)
        self.client.force_authenticate(self.clen)
        response = self.client.post(
            f"/api/zpevniky/{self.zpevnik.id}/pridat-pisen/",
            {"pisen": self.pisen.id, "kod": 101},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("kod", response.data)

    def test_pisen_jde_pridat_jen_jednou(self):
        PolozkaZpevniku.objects.create(zpevnik=self.zpevnik, pisen=self.pisen, kod=101)
        self.client.force_authenticate(self.clen)
        response = self.client.post(
            f"/api/zpevniky/{self.zpevnik.id}/pridat-pisen/",
            {"pisen": self.pisen.id, "kod": 102},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("pisen", response.data)

    def test_nepriblasenemu_uzivateli_se_odmita(self):
        response = self.client.post(
            f"/api/zpevniky/{self.zpevnik.id}/pridat-pisen/",
            {"pisen": self.pisen.id, "kod": 101},
            format="json",
        )
        self.assertIn(
            response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
        )


class ZalozeniZpevnikuTests(TestCase):
    """POST /api/zpevniky/ — založení nového zpěvníku (PC_zpevnik_sprava.md bod 2)."""

    def setUp(self):
        self.admin = User.objects.create_user(
            "admin-zalozeni", password="heslo123", is_staff=True
        )
        self.clen = User.objects.create_user("clen-zalozeni", password="heslo123")
        self.client = APIClient()

    def test_admin_zalozi_zpevnik(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/zpevniky/", {"nazev": "Nový repertoár"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(Zpevnik.objects.filter(nazev="Nový repertoár").exists())
        self.assertEqual(response.data["pisne"], [])

    def test_duplicitni_nazev_odmitnut(self):
        Zpevnik.objects.create(nazev="Repertoár")
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/zpevniky/", {"nazev": "Repertoár"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("nazev", response.data)

    def test_clen_nesmi_zalozit_zpevnik(self):
        self.client.force_authenticate(self.clen)
        response = self.client.post(
            "/api/zpevniky/", {"nazev": "Repertoár členů"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Zpevnik.objects.filter(nazev="Repertoár členů").exists())


class CisloVerzeTests(TestCase):
    """VerzePisne.cislo — přiděluje server (max+1), přes všechny cesty
    vzniku verze (viz PC_zpevnik_akordovy_zapis_upravy.md bod 5)."""

    def setUp(self):
        self.pisen = Pisen.objects.create(nazev="Číslovaná píseň")
        self.clen = User.objects.create_user("clen-cislo", password="heslo123")
        self.admin = User.objects.create_user("admin-cislo", password="heslo123", is_staff=True)
        self.client = APIClient()

    def test_prvni_verze_dostane_cislo_1(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/verze-pisni/", {"pisen": self.pisen.id, "stav": "confirmed"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["cislo"], 1)

    def test_druha_verze_dostane_cislo_2(self):
        VerzePisne.objects.create(pisen=self.pisen, cislo=1, stav=VerzePisne.STAV_CONFIRMED)
        self.client.force_authenticate(self.clen)
        response = self.client.post(
            "/api/verze-pisni/", {"pisen": self.pisen.id}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["cislo"], 2)

    def test_cislo_se_neprecisluje_po_smazani(self):
        VerzePisne.objects.create(pisen=self.pisen, cislo=1, stav=VerzePisne.STAV_CONFIRMED)
        druha = VerzePisne.objects.create(pisen=self.pisen, cislo=2, stav=VerzePisne.STAV_CONFIRMED)
        VerzePisne.objects.filter(cislo=1, pisen=self.pisen).delete()
        # další nová verze pokračuje za nejvyšším ZBÝVAJÍCÍM číslem (2), ne
        # za tím, co bylo smazáno
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/verze-pisni/", {"pisen": self.pisen.id, "stav": "confirmed"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["cislo"], 3)
        druha.refresh_from_db()
        self.assertEqual(druha.cislo, 2)  # nedotčeno

    def test_klient_nemuze_poslat_vlastni_cislo(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/verze-pisni/",
            {"pisen": self.pisen.id, "stav": "confirmed", "cislo": 999},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["cislo"], 1)  # 999 se ignoruje, cislo je read-only

    def test_akordova_verze_taky_dostane_cislo(self):
        self.client.force_authenticate(self.clen)
        response = self.client.post(f"/api/pisne/{self.pisen.id}/verze-akordy/")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["cislo"], 1)

    def test_cisla_ruznych_pisni_se_neovlivnuji(self):
        jina_pisen = Pisen.objects.create(nazev="Jiná píseň")
        VerzePisne.objects.create(pisen=jina_pisen, cislo=1, stav=VerzePisne.STAV_CONFIRMED)
        VerzePisne.objects.create(pisen=jina_pisen, cislo=2, stav=VerzePisne.STAV_CONFIRMED)
        self.assertEqual(self.pisen.dalsi_cislo_verze(), 1)  # nová píseň, žádná kolize


class SpaIndexCacheTests(TestCase):
    """index.html je jediná nehashovaná část frontendu a ukazuje na hashované
    bundly — bez `no-cache` by prohlížeč po nasazení držel starou appku."""

    def test_index_se_nekesuje(self):
        response = Client().get("/pisne/1/ctecka")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-cache")


class E001SystemCheckTests(TestCase):
    """Kontrola je vědomě vázaná na ENVIRONMENT, ne na DEBUG — Django test
    runner DEBUG vždy vynutí na False, takže vazba na DEBUG by kontrolu
    spouštěla i tady, v běžném `manage.py test` s X_ACCEL_REDIRECT=False."""

    @override_settings(ENVIRONMENT="production", X_ACCEL_REDIRECT=False)
    def test_produkce_bez_x_accel_redirect_spadne(self):
        chyby = zkontroluj_servirovani_souboru(None)
        self.assertEqual(len(chyby), 1)
        self.assertEqual(chyby[0].id, "zpevnik.E001")

    @override_settings(ENVIRONMENT="production", X_ACCEL_REDIRECT=True)
    def test_produkce_s_x_accel_redirect_projde(self):
        self.assertEqual(zkontroluj_servirovani_souboru(None), [])

    @override_settings(ENVIRONMENT="development", X_ACCEL_REDIRECT=False)
    def test_lokalni_vyvoj_bez_x_accel_redirect_projde(self):
        """Přesně scénář z README — lokální .env bez nginx."""
        self.assertEqual(zkontroluj_servirovani_souboru(None), [])


class MazaniPisneTests(TestCase):
    """DELETE /api/pisne/<id>/ a GET .../smazat-nahled/ (PC_zpevnik_sprava.md
    bod 5) — jen admin, kaskáda (verze, anotace, zařazení, položky
    setlistů), soubory z disku AŽ PO COMMITU, setlist samotný přežije."""

    def setUp(self):
        self.media = tempfile.mkdtemp(prefix="zpevnik-test-mazani-")
        prepinac = override_settings(MEDIA_ROOT=self.media)
        prepinac.enable()
        self.addCleanup(prepinac.disable)
        self.addCleanup(shutil.rmtree, self.media, True)

        self.admin = User.objects.create_user(
            "admin-mazani-pisne", password="heslo123", is_staff=True
        )
        self.clen = User.objects.create_user("clen-mazani-pisne", password="heslo123")
        self.client = APIClient()

    def _pisen_se_vsim(self):
        pisen = Pisen.objects.create(nazev="Píseň k smazání")
        verze = VerzePisne.objects.create(
            pisen=pisen,
            cislo=pisen.dalsi_cislo_verze(),
            soubor=pdf_upload(),
            stav=VerzePisne.STAV_CONFIRMED,
        )
        Anotace.objects.create(verze_pisne=verze, vlastnik=self.admin, data=[])
        Anotace.objects.create(pisen=pisen, vlastnik=self.admin, data=[])
        zpevnik = Zpevnik.objects.create(nazev="Zpěvník pro mazání písně")
        PolozkaZpevniku.objects.create(zpevnik=zpevnik, pisen=pisen, kod=101)
        setlist = Setlist.objects.create(nazev="Koncert")
        PolozkaSetlistu.objects.create(setlist=setlist, pisen=pisen, poradi=0)
        return pisen, verze, zpevnik, setlist

    def test_nahled_vraci_spravne_pocty(self):
        pisen, verze, zpevnik, setlist = self._pisen_se_vsim()
        self.client.force_authenticate(self.clen)
        response = self.client.get(f"/api/pisne/{pisen.id}/smazat-nahled/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["verzi"], 1)
        self.assertEqual(response.data["anotaci"], 2)
        self.assertEqual(response.data["zpevniky"], [zpevnik.nazev])
        self.assertEqual(response.data["setlisty"], 1)

    def test_admin_smaze_pisen_kaskadove_a_soubory_z_disku(self):
        pisen, verze, zpevnik, setlist = self._pisen_se_vsim()
        cesta_souboru = verze.soubor.path
        self.assertTrue(os.path.exists(cesta_souboru))

        self.client.force_authenticate(self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(f"/api/pisne/{pisen.id}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        self.assertFalse(Pisen.objects.filter(id=pisen.id).exists())
        self.assertFalse(VerzePisne.objects.filter(id=verze.id).exists())
        self.assertEqual(Anotace.objects.filter(pisen_id=pisen.id).count(), 0)
        self.assertEqual(Anotace.objects.filter(verze_pisne_id=verze.id).count(), 0)
        self.assertFalse(PolozkaZpevniku.objects.filter(pisen_id=pisen.id).exists())
        self.assertFalse(PolozkaSetlistu.objects.filter(pisen_id=pisen.id).exists())
        # Setlist SAMOTNÝ zůstává, jen bez týhle položky.
        self.assertTrue(Setlist.objects.filter(id=setlist.id).exists())
        # Zpěvník taky zůstává (má i jiné/žádné jiné písně, ale nemazal se on).
        self.assertTrue(Zpevnik.objects.filter(id=zpevnik.id).exists())
        self.assertFalse(os.path.exists(cesta_souboru))

    def test_clen_nesmi_smazat_pisen(self):
        pisen, verze, zpevnik, setlist = self._pisen_se_vsim()
        self.client.force_authenticate(self.clen)
        response = self.client.delete(f"/api/pisne/{pisen.id}/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Pisen.objects.filter(id=pisen.id).exists())

    def test_neprihlasenemu_se_odmita(self):
        pisen, verze, zpevnik, setlist = self._pisen_se_vsim()
        response = self.client.delete(f"/api/pisne/{pisen.id}/")
        self.assertIn(
            response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
        )
        self.assertTrue(Pisen.objects.filter(id=pisen.id).exists())


class MazaniZpevnikuTests(TestCase):
    """DELETE /api/zpevniky/<id>/ a GET .../smazat-nahled/ — výhradní písně
    (jen v tomhle zpěvníku) zmizí i s verzemi/soubory/anotacemi, sdílené
    (i v jiném zpěvníku) přežijí."""

    def setUp(self):
        self.media = tempfile.mkdtemp(prefix="zpevnik-test-mazani-zpevniku-")
        prepinac = override_settings(MEDIA_ROOT=self.media)
        prepinac.enable()
        self.addCleanup(prepinac.disable)
        self.addCleanup(shutil.rmtree, self.media, True)

        self.admin = User.objects.create_user(
            "admin-mazani-zpevniku", password="heslo123", is_staff=True
        )
        self.clen = User.objects.create_user("clen-mazani-zpevniku", password="heslo123")
        self.client = APIClient()

        self.zpevnik = Zpevnik.objects.create(nazev="Zpěvník k smazání")
        self.jiny_zpevnik = Zpevnik.objects.create(nazev="Jiný zpěvník")

        self.vyhradni = Pisen.objects.create(nazev="Jen v mazaném zpěvníku")
        self.vyhradni_verze = VerzePisne.objects.create(
            pisen=self.vyhradni,
            cislo=self.vyhradni.dalsi_cislo_verze(),
            soubor=pdf_upload("vyhradni.pdf"),
            stav=VerzePisne.STAV_CONFIRMED,
        )
        PolozkaZpevniku.objects.create(zpevnik=self.zpevnik, pisen=self.vyhradni, kod=101)
        self.setlist_vyhradni = Setlist.objects.create(nazev="Jen výhradní")
        PolozkaSetlistu.objects.create(
            setlist=self.setlist_vyhradni, pisen=self.vyhradni, poradi=0
        )

        self.sdilena = Pisen.objects.create(nazev="V obou zpěvnících")
        PolozkaZpevniku.objects.create(zpevnik=self.zpevnik, pisen=self.sdilena, kod=102)
        PolozkaZpevniku.objects.create(zpevnik=self.jiny_zpevnik, pisen=self.sdilena, kod=201)

    def test_nahled_pocita_vyhradni_sdilene_a_setlisty(self):
        self.client.force_authenticate(self.clen)
        response = self.client.get(f"/api/zpevniky/{self.zpevnik.id}/smazat-nahled/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["pisni_zmizi"], 1)
        self.assertEqual(response.data["pisni_zustane"], 1)
        self.assertEqual(response.data["setlisty"], 1)

    def test_admin_smaze_zpevnik_vyhradni_zmizi_sdilena_zustane(self):
        cesta_souboru = self.vyhradni_verze.soubor.path
        self.assertTrue(os.path.exists(cesta_souboru))

        self.client.force_authenticate(self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(f"/api/zpevniky/{self.zpevnik.id}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        self.assertFalse(Zpevnik.objects.filter(id=self.zpevnik.id).exists())
        self.assertFalse(Pisen.objects.filter(id=self.vyhradni.id).exists())
        self.assertFalse(VerzePisne.objects.filter(id=self.vyhradni_verze.id).exists())
        self.assertFalse(os.path.exists(cesta_souboru))
        self.assertFalse(PolozkaSetlistu.objects.filter(pisen_id=self.vyhradni.id).exists())
        self.assertTrue(Setlist.objects.filter(id=self.setlist_vyhradni.id).exists())

        # sdílená píseň přežije a zůstane v tom druhém zpěvníku
        self.assertTrue(Pisen.objects.filter(id=self.sdilena.id).exists())
        self.assertTrue(
            PolozkaZpevniku.objects.filter(
                zpevnik=self.jiny_zpevnik, pisen=self.sdilena
            ).exists()
        )

    def test_clen_nesmi_smazat_zpevnik(self):
        self.client.force_authenticate(self.clen)
        response = self.client.delete(f"/api/zpevniky/{self.zpevnik.id}/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Zpevnik.objects.filter(id=self.zpevnik.id).exists())


FIXTURE_AFRICA = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "tests", "fixtures", "africa_moises.musicxml"
)
FIXTURE_THE_LOOK = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "tests", "fixtures", "the_look_moises.musicxml"
)


class MusicXmlParserTests(TestCase):
    """import_musicxml.parsuj_musicxml — čisté parserové testy, bez DB/HTTP
    (PC_zpevnik_akordovy_zapis_upravy.md bod 6)."""

    def test_africa_fixture_se_precte_cele_bez_chyb(self):
        from .import_musicxml import parsuj_musicxml

        with open(FIXTURE_AFRICA, "rb") as f:
            vysledek = parsuj_musicxml(f)

        self.assertEqual(vysledek["pocet_taktu"], 101)
        self.assertEqual(vysledek["harmony_chyb"], 0)
        akordy = vysledek["akordy"]
        self.assertEqual(akordy["schema"], 2)
        self.assertEqual(akordy["takt"], {"dob": 4, "hodnota": 4})
        self.assertEqual(akordy["tempo"], 94)

        # 101 taktů / 4 na řádek -> 26 řádků (poslední neúplný, 1 takt)
        radky = akordy["sekce"][0]["radky"]
        self.assertEqual(len(radky), 26)
        self.assertEqual(sum(len(r["takty"]) for r in radky), 101)

        # takt 6 (index 5): "A . . C#m7" (viz XML — harmony na dobu 1 a 4)
        takt6 = radky[1]["takty"][1]
        self.assertEqual(takt6["bunky"], ["A", "", "", "C#m7"])

        # posledni takt (101, index 100): stejný vzorec, "A . . C#m7"
        posledni = radky[-1]["takty"][-1]
        self.assertEqual(posledni["bunky"], ["A", "", "", "C#m7"])

        # žádný takt v týhle fixture nemá vlastní přepis - je jen 4/4 všude
        self.assertTrue(all("takt" not in t for r in radky for t in r["takty"]))

    def test_akordy_z_fixture_projdou_validaci_serializeru(self):
        from .import_musicxml import parsuj_musicxml

        with open(FIXTURE_AFRICA, "rb") as f:
            vysledek = parsuj_musicxml(f)
        serializer = AkordovyZapisSerializer(data=vysledek["akordy"])
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def _xml(self, telo):
        hlavicka = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<score-partwise version="4.0"><part-list>'
            '<score-part id="P1"><part-name>X</part-name></score-part>'
            "</part-list><part id=\"P1\">"
        )
        return io.BytesIO((hlavicka + telo + "</part></score-partwise>").encode("utf-8"))

    def test_harmony_bez_korene_se_pocita_jako_neprectena(self):
        xml = self._xml(
            "<measure number=\"1\">"
            "<attributes><divisions>1</divisions>"
            "<time><beats>4</beats><beat-type>4</beat-type></time></attributes>"
            "<harmony><kind>major</kind></harmony>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "</measure>"
        )
        from .import_musicxml import parsuj_musicxml

        vysledek = parsuj_musicxml(xml)
        self.assertEqual(vysledek["harmony_chyb"], 1)
        self.assertEqual(vysledek["akordy"]["sekce"][0]["radky"][0]["takty"][0]["bunky"], ["", "", "", ""])

    def test_zmena_taktu_uprostred_skladby_se_projevi_jako_prepis(self):
        xml = self._xml(
            "<measure number=\"1\">"
            "<attributes><divisions>1</divisions>"
            "<time><beats>4</beats><beat-type>4</beat-type></time></attributes>"
            "<harmony><root><root-step>C</root-step></root><kind>major</kind></harmony>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "</measure>"
            "<measure number=\"2\">"
            "<attributes><time><beats>3</beats><beat-type>4</beat-type></time></attributes>"
            "<harmony><root><root-step>G</root-step></root><kind>major</kind></harmony>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "</measure>"
        )
        from .import_musicxml import parsuj_musicxml

        vysledek = parsuj_musicxml(xml)
        akordy = vysledek["akordy"]
        self.assertEqual(akordy["takt"], {"dob": 4, "hodnota": 4})
        takty = akordy["sekce"][0]["radky"][0]["takty"]
        self.assertNotIn("takt", takty[0])
        self.assertEqual(takty[1]["takt"], {"dob": 3, "hodnota": 4})
        self.assertEqual(takty[1]["bunky"], ["G", "", ""])

    def test_nezname_score_timewise_odmitnuto(self):
        from .import_musicxml import parsuj_musicxml

        xml = io.BytesIO(
            b'<?xml version="1.0"?><score-timewise version="4.0"></score-timewise>'
        )
        with self.assertRaises(Exception):
            parsuj_musicxml(xml)

    def test_the_look_fixture_predtakti_zkraceno_a_akordy_na_spravne_dobe(self):
        # the_look_moises.musicxml: takt 1 je předtaktí (Moises ho nezkrátí
        # v XML, jen před první akord dá plné 2 doby pomlk navíc) - musí
        # vyjít jako takt o 2 dobách s "A" na 1. době, ne akord uprostřed
        # plného 4/4 taktu. Takt 3 (Am na 3. době) je regulérní - beze změny.
        from .import_musicxml import parsuj_musicxml

        with open(FIXTURE_THE_LOOK, "rb") as f:
            vysledek = parsuj_musicxml(f)

        self.assertEqual(vysledek["pocet_taktu"], 92)
        self.assertEqual(vysledek["harmony_chyb"], 0)
        akordy = vysledek["akordy"]
        self.assertEqual(akordy["takt"], {"dob": 4, "hodnota": 4})
        self.assertEqual(akordy["tempo"], 95)

        takty = akordy["sekce"][0]["radky"][0]["takty"]
        self.assertEqual(takty[0]["bunky"], ["A", ""])
        self.assertEqual(takty[0]["takt"], {"dob": 2, "hodnota": 4})
        self.assertEqual(takty[1]["bunky"], ["", "", "", ""])
        self.assertNotIn("takt", takty[1])
        self.assertEqual(takty[2]["bunky"], ["", "", "Am", ""])
        self.assertNotIn("takt", takty[2])
        self.assertEqual(takty[3]["bunky"], ["", "", "", ""])

    def test_africa_fixture_nema_predtakti_prvni_takt_beze_zmeny(self):
        # Africa: první takt je úplně tichý (žádná harmonie) - "předtaktí"
        # heuristika se nesmí spustit jen proto, že je první takt skladby.
        from .import_musicxml import parsuj_musicxml

        with open(FIXTURE_AFRICA, "rb") as f:
            vysledek = parsuj_musicxml(f)

        prvni_takt = vysledek["akordy"]["sekce"][0]["radky"][0]["takty"][0]
        self.assertEqual(prvni_takt["bunky"], ["", "", "", ""])
        self.assertNotIn("takt", prvni_takt)

    def test_predtakti_jen_pokud_pred_prvni_harmonii_je_jen_ticho(self):
        # Znějící nota (ne pomlka) před první harmonií v prvním taktu ->
        # neni to "tiché zahřívací" místo, předtaktí heuristika se nesmí
        # uplatnit.
        xml = self._xml(
            "<measure number=\"1\">"
            "<attributes><divisions>1</divisions>"
            "<time><beats>4</beats><beat-type>4</beat-type></time></attributes>"
            "<note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "<harmony><root><root-step>G</root-step></root><kind>major</kind></harmony>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "</measure>"
        )
        from .import_musicxml import parsuj_musicxml

        vysledek = parsuj_musicxml(xml)
        takt1 = vysledek["akordy"]["sekce"][0]["radky"][0]["takty"][0]
        self.assertEqual(takt1["bunky"], ["", "", "G", ""])
        self.assertNotIn("takt", takt1)

    def test_predtakti_se_neuplatni_na_druhy_takt(self):
        # Stejný vzor pomlk před harmonií, ale ve DRUHÉM taktu skladby -
        # předtaktí je z definice jen na začátku, tenhle akord musí
        # zůstat na spočtené (nezkrácené) době.
        xml = self._xml(
            "<measure number=\"1\">"
            "<attributes><divisions>1</divisions>"
            "<time><beats>4</beats><beat-type>4</beat-type></time></attributes>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "</measure>"
            "<measure number=\"2\">"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "<harmony><root><root-step>D</root-step></root><kind>major</kind></harmony>"
            "<note><rest/><duration>1</duration></note>"
            "<note><rest/><duration>1</duration></note>"
            "</measure>"
        )
        from .import_musicxml import parsuj_musicxml

        vysledek = parsuj_musicxml(xml)
        takt2 = vysledek["akordy"]["sekce"][0]["radky"][0]["takty"][1]
        self.assertEqual(takt2["bunky"], ["", "", "D", ""])
        self.assertNotIn("takt", takt2)

    def test_harmony_offset_posune_dobu(self):
        # <offset> u <harmony> (Moises konvence, může být i záporný) -
        # posune vypočtenou dobu, i když je note/rest struktura beze změny.
        xml = self._xml(
            "<measure number=\"1\">"
            "<attributes><divisions>4</divisions>"
            "<time><beats>4</beats><beat-type>4</beat-type></time></attributes>"
            "<harmony><root><root-step>C</root-step></root><kind>major</kind>"
            "<offset>4</offset></harmony>"
            "<note><rest/><duration>4</duration></note>"
            "<note><rest/><duration>4</duration></note>"
            "<harmony><root><root-step>G</root-step></root><kind>major</kind>"
            "<offset>-4</offset></harmony>"
            "<note><rest/><duration>4</duration></note>"
            "<note><rest/><duration>4</duration></note>"
            "</measure>"
        )
        from .import_musicxml import parsuj_musicxml

        vysledek = parsuj_musicxml(xml)
        takt1 = vysledek["akordy"]["sekce"][0]["radky"][0]["takty"][0]
        # C: bez posunu doba 0, s offsetem +4 (1 doba) -> doba 1.
        # G: bez posunu doba 2 (po 2 dobách pomlk), s offsetem -4 -> doba 1,
        # ale to uz je obsazene C, takze G ho prepise (poslednejsi harmonie
        # na stejne dobe vyhrava - stejne jako dosud).
        self.assertEqual(takt1["bunky"], ["", "G", "", ""])


class ImportMusicXmlApiTests(TestCase):
    """POST /api/pisne/<id>/verze-musicxml/ — end-to-end přes API."""

    def setUp(self):
        self.pisen = Pisen.objects.create(nazev="Africa", interpret="Toto")
        self.clen = User.objects.create_user("clen-musicxml", password="heslo123")
        self.client = APIClient()

    def _soubor(self):
        with open(FIXTURE_AFRICA, "rb") as f:
            obsah = f.read()
        return SimpleUploadedFile(
            "africa_moises.musicxml", obsah, content_type="application/xml"
        )

    def test_clen_naimportuje_musicxml(self):
        self.client.force_authenticate(self.clen)
        response = self.client.post(
            f"/api/pisne/{self.pisen.id}/verze-musicxml/",
            {"soubor": self._soubor()},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["pocet_taktu"], 101)
        self.assertEqual(response.data["harmony_chyb"], 0)

        verze = VerzePisne.objects.get(id=response.data["id"])
        self.assertEqual(verze.zdroj, VerzePisne.ZDROJ_AKORDY)
        self.assertEqual(verze.stav, VerzePisne.STAV_PERSONAL)
        self.assertEqual(verze.vlastnik_id, self.clen.id)
        self.assertEqual(verze.akordy["tempo"], 94)
        self.assertTrue(verze.soubor)
        with verze.soubor.open("rb") as f:
            self.assertEqual(f.read(5), b"%PDF-")

    def test_bez_souboru_odmitnuto(self):
        self.client.force_authenticate(self.clen)
        response = self.client.post(
            f"/api/pisne/{self.pisen.id}/verze-musicxml/", {}, format="multipart"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_nepriblasenemu_se_odmita(self):
        response = self.client.post(
            f"/api/pisne/{self.pisen.id}/verze-musicxml/",
            {"soubor": self._soubor()},
            format="multipart",
        )
        self.assertIn(
            response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
        )


# --- Akordy v3, fáze F1 (PC_zpevnik_akordy_v3_f1.md) ---

AKORDY_TYPY_PRIPADY = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "tests",
    "fixtures",
    "akordy_typy_pripady.json",
)
AKORDY_UKAZKA_V3 = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "fixtures", "akordy_ukazka_v3.json"
)


def _nacti_json(cesta):
    with open(cesta, encoding="utf-8") as f:
        return json.load(f)


class AkordyTypySekceTests(TestCase):
    """Odvození typu sekce z názvu — STEJNÁ sada případů jako vitest
    (tests/fixtures/akordy_typy_pripady.json)."""

    def test_odvozeni_typu_z_nazvu(self):
        from zpevnik.akordy_typy import odvod_typ_sekce

        for nazev, typ in _nacti_json(AKORDY_TYPY_PRIPADY)["typ_sekce"]:
            with self.subTest(nazev=nazev):
                self.assertEqual(odvod_typ_sekce(nazev), typ)

    def test_vyslovny_typ_ma_prednost_pred_nazvem(self):
        from zpevnik.akordy_typy import efektivni_typ

        self.assertEqual(efektivni_typ({"nazev": "night", "typ": "ref"}), "ref")
        self.assertEqual(efektivni_typ({"nazev": "Refrén"}), "ref")

    def test_paleta_ma_vsechny_typy(self):
        from zpevnik.akordy_typy import PALETA_AKORDU, TYPY_SEKCE

        self.assertEqual(set(PALETA_AKORDU), set(TYPY_SEKCE))


class AkordyRozborBunkyTests(TestCase):
    """Regex akordu — STEJNÁ sada případů jako vitest."""

    def test_rozbor_bunky(self):
        from zpevnik.akordy_typy import rozloz_bunku

        for text, druh, akord, bas, stopka, vykresli, *zbytek in _nacti_json(AKORDY_TYPY_PRIPADY)["bunka"]:
            with self.subTest(text=text):
                r = rozloz_bunku(text)
                self.assertEqual(r["druh"], druh)
                self.assertEqual(r["akord"], akord)
                self.assertEqual(r["bas"], bas)
                self.assertEqual(r["akord2"], zbytek[0] if zbytek else None)
                self.assertEqual(r["stopka"], stopka)
                self.assertEqual(r["sipka"], zbytek[1] if len(zbytek) > 1 else None)
                if druh in ("text", "riff", "akordy"):
                    self.assertEqual(r["text"], vykresli)


class AkordovyZapisSchema3Tests(TestCase):
    def zaklad(self, schema=3, **sekce_extra):
        sekce = {"nazev": "Sloka", "radky": [{"takty": [{"bunky": ["A", "", "", ""]}]}]}
        sekce.update(sekce_extra)
        return {"schema": schema, "takt": {"dob": 4, "hodnota": 4}, "sekce": [sekce]}

    def test_schema_2_i_3_projde(self):
        for schema in (2, 3):
            with self.subTest(schema=schema):
                s = AkordovyZapisSerializer(data=self.zaklad(schema=schema))
                self.assertTrue(s.is_valid(), s.errors)

    def test_schema_1_a_4_neprojde(self):
        for schema in (1, 4):
            with self.subTest(schema=schema):
                self.assertFalse(AkordovyZapisSerializer(data=self.zaklad(schema=schema)).is_valid())

    def test_platny_typ_projde_a_ulozi_se(self):
        s = AkordovyZapisSerializer(data=self.zaklad(typ="ref"))
        self.assertTrue(s.is_valid(), s.errors)
        self.assertEqual(s.validated_data["sekce"][0]["typ"], "ref")

    def test_neplatny_typ_neprojde(self):
        self.assertFalse(AkordovyZapisSerializer(data=self.zaklad(typ="bridge")).is_valid())

    def test_chybejici_typ_se_nedoplnuje(self):
        s = AkordovyZapisSerializer(data=self.zaklad())
        self.assertTrue(s.is_valid(), s.errors)
        self.assertNotIn("typ", s.validated_data["sekce"][0])


class AkordyPdfV3Tests(TestCase):
    def test_pdf_z_ukazky_se_vygeneruje_na_jedne_strance(self):
        from zpevnik.akordy_pdf import vygeneruj_pdf

        serializer = AkordovyZapisSerializer(data=_nacti_json(AKORDY_UKAZKA_V3))
        self.assertTrue(serializer.is_valid(), serializer.errors)
        pisen = Pisen(nazev="Ukázka v3", interpret="Test")
        pdf = vygeneruj_pdf(pisen, serializer.validated_data)
        self.assertEqual(pdf[:5], b"%PDF-")
        self.assertEqual(len(PdfReader(io.BytesIO(pdf)).pages), 1)

    def test_sirka_bunky_pocita_zmenseny_bas_a_ignoruje_stopku(self):
        from zpevnik.akordy_pdf import _sirka_bunky, _zaregistruj_fonty

        _zaregistruj_fonty()
        self.assertEqual(_sirka_bunky("", 17.5), 0)
        self.assertAlmostEqual(_sirka_bunky("C!", 17.5), _sirka_bunky("C", 17.5))
        self.assertGreater(_sirka_bunky("C/E", 17.5), _sirka_bunky("C", 17.5))
        self.assertAlmostEqual(_sirka_bunky("C/E", 17.5), 10.5 + 2 * 10.5 * 0.6)
        # C/Am7 = dva akordy plnou velikostí (bez zmenšení): 5 znaků * 10.5
        self.assertAlmostEqual(_sirka_bunky("C/Am7", 17.5), 5 * 10.5)
        self.assertAlmostEqual(_sirka_bunky("G#m7/D#m7", 17.5), 9 * 10.5)

    def test_ceska_diakritika_se_vykresli(self):
        from zpevnik.akordy_pdf import vygeneruj_pdf

        zapis = {
            "schema": 3,
            "takt": {"dob": 4, "hodnota": 4},
            "sekce": [
                {
                    "nazev": "Předrefrén",
                    "radky": [{"takty": [{"bunky": ["Am", "", "", ""]}]}],
                    "repetice": [],
                    "volty": [],
                }
            ],
        }
        pdf = vygeneruj_pdf(Pisen(nazev="Řež ůčko", interpret="Příšerně žluťoučký"), zapis)
        self.assertEqual(len(PdfReader(io.BytesIO(pdf)).pages), 1)


class PregenerujAkordyPdfTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp(prefix="zpevnik-test-")
        prepinac = override_settings(MEDIA_ROOT=self.media)
        prepinac.enable()
        self.addCleanup(prepinac.disable)
        self.addCleanup(shutil.rmtree, self.media, True)
        self.pisen = Pisen.objects.create(nazev="Přegenerovaná", interpret="Kapela")
        self.zapis = {
            "schema": 2,
            "takt": {"dob": 4, "hodnota": 4},
            "sekce": [
                {
                    "nazev": "Sloka",
                    "radky": [{"takty": [{"bunky": ["D", "A", "Bm", "G"]}]}],
                    "repetice": [],
                    "volty": [],
                }
            ],
        }
        self.verze = VerzePisne.objects.create(
            pisen=self.pisen,
            zdroj=VerzePisne.ZDROJ_AKORDY,
            stav=VerzePisne.STAV_CONFIRMED,
            akordy=self.zapis,
        )
        self.verze.soubor.save("akordy-stary.pdf", pdf_upload("a.pdf", b"%PDF-1.4 stary"), save=True)

    def _obsah(self):
        self.verze.refresh_from_db()
        with self.verze.soubor.open("rb") as f:
            return f.read()

    def test_nasucho_nic_nezmeni(self):
        pred = self._obsah()
        nazev_pred = self.verze.soubor.name
        out = StringIO()
        call_command("pregeneruj_akordy_pdf", stdout=out)
        self.assertEqual(self._obsah(), pred)
        self.assertEqual(self.verze.soubor.name, nazev_pred)
        self.assertIn("nasucho", out.getvalue())
        self.assertIn("1 akordových verzí", out.getvalue())
        self.assertIn("scale 1.000", out.getvalue())
        self.assertNotIn("dělí se", out.getvalue())

    def test_vypis_hlasi_deleni_na_dva_takty(self):
        VerzePisne.objects.filter(pk=self.verze.pk).update(akordy=_husty_zapis())
        for prepinac in ((), ("--provest",)):
            out = StringIO()
            call_command("pregeneruj_akordy_pdf", *prepinac, stdout=out)
            self.assertIn("dělí se na 2 takty (se 4 takty 0.", out.getvalue())
            self.assertIn("režim auto", out.getvalue())
        VerzePisne.objects.filter(pk=self.verze.pk).update(
            akordy={**_husty_zapis(), "pdf_taktu_na_radek": 4}
        )
        out = StringIO()
        call_command("pregeneruj_akordy_pdf", stdout=out)
        self.assertIn("režim ručně", out.getvalue())

    def test_provest_prepise_soubor_a_nechava_json(self):
        pred = self._obsah()
        call_command("pregeneruj_akordy_pdf", "--provest", stdout=StringIO())
        po = self._obsah()
        self.assertNotEqual(po, pred)
        self.assertEqual(po[:5], b"%PDF-")
        self.assertEqual(self.verze.akordy, self.zapis)

    def test_chyba_jedne_verze_nezastavi_ostatni_a_vrati_chybu(self):
        from django.core.management.base import CommandError

        spatna = VerzePisne.objects.create(
            pisen=self.pisen,
            zdroj=VerzePisne.ZDROJ_AKORDY,
            stav=VerzePisne.STAV_CONFIRMED,
            akordy=None,
        )
        pred = self._obsah()
        err = StringIO()
        with self.assertRaises(CommandError):
            call_command("pregeneruj_akordy_pdf", "--provest", stdout=StringIO(), stderr=err)
        self.assertIn(f"id={spatna.pk}", err.getvalue())
        self.assertNotEqual(self._obsah(), pred)


AKORDY_UKAZKA_F2 = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "fixtures", "akordy_ukazka_f2.json"
)


def _vyska_stranky_pdf(pdf):
    return float(re.search(rb"/MediaBox \[ 0 0 [\d.]+ ([\d.]+) \]", pdf).group(1))


class AkordovyZapisF2Tests(TestCase):
    def zapis(self, radek_extra=None, **sekce_extra):
        radek = {"takty": [{"bunky": ["A", "", "", ""]}, {"bunky": ["E", "", "", ""]}]}
        radek.update(radek_extra or {})
        sekce = {"nazev": "Sloka", "radky": [radek], **sekce_extra}
        return {"schema": 3, "takt": {"dob": 4, "hodnota": 4}, "sekce": [sekce]}

    def serializer(self, data):
        s = AkordovyZapisSerializer(data=data)
        s.is_valid()
        return s

    def test_platna_nova_pole_projdou_a_ulozi_se(self):
        linky = [{"struna": "e", "takty": [["5", "7", "", "x" * 40], ["", "", "", ""]]}]
        data = self.zapis({"pod": linky}, krat=16, poznamka="x" * 40)
        s = self.serializer(data)
        self.assertEqual(s.errors, {})
        sekce = s.validated_data["sekce"][0]
        self.assertEqual((sekce["krat"], sekce["poznamka"]), (16, "x" * 40))
        self.assertEqual(sekce["radky"][0]["pod"], linky)

    def test_stary_tvar_pod_se_prevede_a_prazdny_se_neulozi(self):
        s = self.serializer(self.zapis({"pod": ["A: 5 7", ""]}))
        self.assertEqual(s.errors, {})
        self.assertEqual(
            s.validated_data["sekce"][0]["radky"][0]["pod"],
            [{"struna": "", "takty": [["A: 5 7", "", "", ""], ["", "", "", ""]]}],
        )
        s = self.serializer(self.zapis({"pod": []}))
        self.assertEqual(s.errors, {})
        self.assertNotIn("pod", s.validated_data["sekce"][0]["radky"][0])

    def test_neplatne_hodnoty_neprojdou(self):
        pripady = {
            "krat 0": self.zapis(krat=0),
            "krat 17": self.zapis(krat=17),
            "poznamka 41": self.zapis(poznamka="x" * 41),
            "pod kratsi": self.zapis({"pod": ["1"]}),
            "pod delsi": self.zapis({"pod": ["1", "2", "3"]}),
            "pod 41 znaku": self.zapis({"pod": ["x" * 41, ""]}),
            "linka kratsi": self.zapis({"pod": [{"struna": "e", "takty": ["1"]}]}),
            "linka delsi": self.zapis({"pod": [{"struna": "e", "takty": ["1", "2", "3"]}]}),
            "linka 41 znaku": self.zapis({"pod": [{"struna": "e", "takty": ["x" * 41, ""]}]}),
            "struna 4 znaky": self.zapis({"pod": [{"struna": "Esus", "takty": ["", ""]}]}),
            "7 linek": self.zapis({"pod": [{"struna": "e", "takty": ["", ""]}] * 7}),
            "smiseny tvar": self.zapis({"pod": ["1", {"struna": "e", "takty": ["", ""]}]}),
            "mene dob": self.zapis({"pod": [{"struna": "e", "takty": [["1"], ["", "", "", ""]]}]}),
            "doba 41 znaku": self.zapis(
                {"pod": [{"struna": "e", "takty": [["x" * 41, "", "", ""], ["", "", "", ""]]}]}
            ),
        }
        for popis, data in pripady.items():
            with self.subTest(popis):
                self.assertFalse(self.serializer(data).is_valid())

    def test_normalizace_tri_tvaru(self):
        from zpevnik.akordy_typy import normalizuj_pod

        takty = [{"bunky": ["A", "", "", ""]}, {"bunky": ["E", ""]}]
        cil = [{"struna": "", "takty": [["1 2", "", "", ""], ["", ""]]}]
        self.assertEqual(normalizuj_pod(["1 2", ""], takty), cil)
        self.assertEqual(normalizuj_pod([{"struna": "", "takty": ["1 2", ""]}], takty), cil)
        self.assertEqual(normalizuj_pod(cil, takty), cil)

    def test_dokument_bez_novych_poli_se_nedoplnuje(self):
        sekce = self.serializer(self.zapis()).validated_data["sekce"][0]
        self.assertNotIn("krat", sekce)
        self.assertNotIn("poznamka", sekce)
        self.assertNotIn("pod", sekce["radky"][0])


class AkordyPdfF2Tests(TestCase):
    def pdf(self, data):
        from zpevnik.akordy_pdf import vygeneruj_pdf

        s = AkordovyZapisSerializer(data=data)
        self.assertTrue(s.is_valid(), s.errors)
        return vygeneruj_pdf(Pisen(nazev="Ukázka", interpret="Zpěvník"), s.validated_data)

    def test_obe_ukazky_maji_jednu_stranku(self):
        for cesta in (AKORDY_UKAZKA_V3, AKORDY_UKAZKA_F2):
            with self.subTest(cesta=os.path.basename(cesta)):
                pdf = self.pdf(_nacti_json(cesta))
                self.assertEqual(len(re.findall(rb"/Type /Page\b", pdf)), 1)

    def test_pod_zvysi_stranku_prazdne_pod_ne(self):
        data = _nacti_json(AKORDY_UKAZKA_F2)
        radek = data["sekce"][8]["radky"][2]
        s_pod = _vyska_stranky_pdf(self.pdf(data))
        radek["pod"] = [{"struna": "", "takty": [["", "", "", ""]] * 4}]
        s_prazdnym = _vyska_stranky_pdf(self.pdf(data))
        del radek["pod"]
        bez = _vyska_stranky_pdf(self.pdf(data))
        self.assertGreater(s_pod, bez)
        self.assertEqual(s_prazdnym, bez)

    def test_dve_linky_jsou_vyssi_nez_jedna_stary_tvar_jako_jedna(self):
        data = _nacti_json(AKORDY_UKAZKA_F2)
        radek = data["sekce"][8]["radky"][2]
        dve = _vyska_stranky_pdf(self.pdf(data))
        radek["pod"] = radek["pod"][1:]
        jedna = _vyska_stranky_pdf(self.pdf(data))
        radek["pod"] = radek["pod"][0]["takty"]
        stary = _vyska_stranky_pdf(self.pdf(data))
        self.assertGreater(dve, jedna)
        self.assertEqual(stary, jedna)

    def test_renderer_umi_stary_tvar_bez_serializeru(self):
        from zpevnik.akordy_pdf import vygeneruj_pdf

        data = _nacti_json(AKORDY_UKAZKA_F2)
        data["sekce"][8]["radky"][2]["pod"] = ["1", "2", "3", "4"]
        pdf = vygeneruj_pdf(Pisen(nazev="Ukázka", interpret="Zpěvník"), data)
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_husta_mezera_jen_mezi_sekcemi_bez_radku(self):
        from zpevnik.akordy_pdf import (
            MEZERA_MEZI_SEKCEMI,
            MEZERA_RADKU_STEJNA_SEKCE,
            _mezera_za,
            _radky_s_metadaty,
        )

        plna = {"nazev": "a", "radky": [{"takty": [{"bunky": ["A"]}]}]}
        prazdna = {"nazev": "b", "radky": []}
        polozky = _radky_s_metadaty([plna, prazdna, prazdna, plna])
        self.assertEqual(
            [_mezera_za(polozky, i) for i in range(3)],
            [MEZERA_MEZI_SEKCEMI, MEZERA_RADKU_STEJNA_SEKCE, MEZERA_MEZI_SEKCEMI],
        )

    def test_tab_ma_jednu_velikost_v_celem_dokumentu(self):
        from unittest import mock

        from reportlab.pdfgen.canvas import Canvas

        from zpevnik.akordy_pdf import vygeneruj_pdf

        radek = {
            "takty": [{"bunky": ["A", "", "", ""]}, {"bunky": ["E", "", "", ""]}],
            "pod": [{"struna": "", "takty": [["T1", "", "", ""], ["T" * 40, "T3", "", ""]]}],
        }
        data = {
            "schema": 3,
            "takt": {"dob": 4, "hodnota": 4},
            "sekce": [{"nazev": "", "radky": [radek], "repetice": [], "volty": []}],
        }
        velikosti, kresby = [], []
        puvodni = Canvas.setFont

        def set_font(canvas, jmeno, velikost, *a):
            canvas._test_velikost = velikost
            puvodni(canvas, jmeno, velikost, *a)

        def draw(canvas, x, y, text, *a):
            if text.startswith("T"):
                velikosti.append(canvas._test_velikost)
                kresby.append(text)

        with mock.patch.object(Canvas, "setFont", set_font), mock.patch.object(Canvas, "drawString", draw):
            vygeneruj_pdf(Pisen(nazev="x"), data)
        self.assertEqual(len(kresby), 3)
        self.assertEqual(len(set(velikosti)), 1)
        self.assertTrue(kresby[1].endswith("…"))

    def test_tab_pretece_do_prazdne_doby_a_orizne_se(self):
        from reportlab.pdfbase import pdfmetrics

        from zpevnik.akordy_pdf import FONT_POPISEK, _rozloz_tab, _zaregistruj_fonty

        _zaregistruj_fonty()
        x = [0, 30, 60, 90]
        sirka = pdfmetrics.stringWidth("12345678", FONT_POPISEK, 8)
        self.assertGreater(sirka, 30)
        # Za textem prázdné doby: přeteče celý.
        self.assertEqual(_rozloz_tab(["12345678", "", "", ""], x, 117, 8, 3), [(0, "12345678")])
        # Neprázdná doba i konec taktu text uříznou.
        prvni, druha = _rozloz_tab(["12345678", "9", "", ""], x, 117, 8, 3)
        self.assertTrue(prvni[1].endswith("…"))
        self.assertLessEqual(pdfmetrics.stringWidth(prvni[1], FONT_POPISEK, 8), 27)
        self.assertEqual(druha, (30, "9"))
        [posledni] = _rozloz_tab(["", "", "", "12345678"], x, 117, 8, 3)
        self.assertTrue(posledni[1].endswith("…"))

    def test_text_pres_takt_se_zmensi_nebo_orizne(self):
        from reportlab.pdfbase import pdfmetrics

        from zpevnik.akordy_pdf import FONT_POPISEK, _text_pod, _zaregistruj_fonty

        _zaregistruj_fonty()
        self.assertEqual(_text_pod("757", 100, 8), ("757", 8))
        text, velikost = _text_pod("14 15 12 14 10 12", 40, 8)
        self.assertEqual(text, "14 15 12 14 10 12")
        self.assertLess(velikost, 8)
        text, velikost = _text_pod("1" * 40, 5, 8)
        self.assertTrue(text.endswith("…"))
        self.assertLessEqual(pdfmetrics.stringWidth(text, FONT_POPISEK, velikost), 5)


class TeckyKonceRepeticeTests(TestCase):
    def sirka_posledni_doby(self, text, repetice=True):
        from zpevnik.akordy_pdf import (
            _radky_s_metadaty,
            _rozsir_pro_tecky_konce,
            _zaregistruj_fonty,
        )

        _zaregistruj_fonty()
        sekce = {
            "nazev": "a",
            "radky": [{"takty": [{"bunky": ["A", "", "", text]}]}],
            "repetice": [{"od_taktu": 0, "do_taktu": 0, "krat": 2}] if repetice else [],
        }
        return _rozsir_pro_tecky_konce([44.0] * 4, _radky_s_metadaty([sekce]), 17.5)[3]

    def test_dlouhy_text_na_konci_repetice_dostane_odstup(self):
        from zpevnik.akordy_pdf import ODSTUP_TEXTU_OD_KONCE_REPETICE, _sirka_bunky

        sirka = self.sirka_posledni_doby("=AAGA")
        self.assertAlmostEqual((sirka - _sirka_bunky("=AAGA", 17.5)) / 2, ODSTUP_TEXTU_OD_KONCE_REPETICE)

    def test_kratky_prazdny_a_bez_repetice_se_nemeni(self):
        self.assertEqual(self.sirka_posledni_doby("G"), 44.0)
        self.assertEqual(self.sirka_posledni_doby(""), 44.0)
        self.assertEqual(self.sirka_posledni_doby("=AAGA", repetice=False), 44.0)


def _husty_zapis(taktu=4, **sekce_extra):
    """Samé široké akordy — se 4 takty na řádek vyjde scale pod 0,7."""
    takty = [{"bunky": ["G#m7", "C#m7", "D#m7", "F#m7"]} for _ in range(taktu)]
    sekce = {"nazev": "A", "radky": [{"takty": takty}], "repetice": [], "volty": [], **sekce_extra}
    return {"schema": 3, "takt": {"dob": 4, "hodnota": 4}, "sekce": [sekce]}


class DeleniNaDvaTaktyTests(TestCase):
    def radky(self, data):
        from zpevnik.akordy_pdf import rozvrzeni

        return [p for p in rozvrzeni(data)["polozky"] if p["typ"] == "radek"]

    def test_deli_se_jen_pod_prahem(self):
        from zpevnik.akordy_pdf import MIN_SCALE_PRO_4_TAKTY, rozvrzeni

        husty = rozvrzeni(_husty_zapis())
        self.assertLess(husty["scale_4_takty"], MIN_SCALE_PRO_4_TAKTY)
        self.assertEqual(husty["taktu_na_radek"], 2)
        self.assertGreater(husty["scale"], husty["scale_4_takty"])
        ridky = _husty_zapis()
        for takt in ridky["sekce"][0]["radky"][0]["takty"]:
            takt["bunky"] = ["C", "", "", ""]
        self.assertEqual(rozvrzeni(ridky)["taktu_na_radek"], 4)
        self.assertEqual(len(self.radky(ridky)), 1)

    def test_deli_se_cely_dokument_i_ridke_radky(self):
        data = _husty_zapis()
        ridka = {"takty": [{"bunky": ["C", "", "", ""]} for _ in range(4)]}
        data["sekce"].append({"nazev": "B", "radky": [ridka], "repetice": [], "volty": []})
        self.assertEqual([len(p["radek"]["takty"]) for p in self.radky(data)], [2, 2, 2, 2])

    def test_lichy_pocet_metadata_a_prepis_taktu(self):
        data = _husty_zapis(taktu=5)
        data["sekce"][0]["radky"][0]["takty"][3] = {
            "bunky": ["G#m7", "C#m7"],
            "takt": {"dob": 2, "hodnota": 4},
        }
        radky = self.radky(data)
        self.assertEqual([(p["od_g"], p["do_g"]) for p in radky], [(0, 2), (2, 4), (4, 5)])
        self.assertEqual([p["je_prvni_v_sekci"] for p in radky], [True, False, False])
        self.assertEqual([p["je_posledni_v_sekci"] for p in radky], [False, False, True])
        self.assertEqual(radky[1]["radek"]["takty"][1]["takt"], {"dob": 2, "hodnota": 4})

    def test_pod_se_deli_se_vsemi_linkami(self):
        data = _husty_zapis(taktu=6)
        data["sekce"][0]["radky"][0]["pod"] = [
            {"struna": "e", "takty": [[t, "", "", ""] for t in ["1", "2", "3", "4", "", ""]]},
            {"struna": "A", "takty": [[t, "", "", ""] for t in ["5", "6", "7", "8", "", ""]]},
        ]
        radky = [p["radek"] for p in self.radky(data)]
        prvni = lambda radek: [[doby[0] for doby in l["takty"]] for l in radek["pod"]]
        self.assertEqual(prvni(radky[0]), [["1", "2"], ["5", "6"]])
        self.assertEqual(prvni(radky[1]), [["3", "4"], ["7", "8"]])
        self.assertEqual([l["struna"] for l in radky[1]["pod"]], ["e", "A"])
        self.assertNotIn("pod", radky[2])

    def _kresby(self, data):
        """Kolikrát a pro které úseky se kreslí repetice a volta."""
        from unittest import mock

        from zpevnik import akordy_pdf

        with mock.patch.object(akordy_pdf, "_kresli_repetici") as repetice, mock.patch.object(
            akordy_pdf, "_kresli_voltu"
        ) as volta:
            akordy_pdf.vygeneruj_pdf(Pisen(nazev="T"), data)
        klice = ("od_v_radku", "do_v_radku", "kresli_zacatek", "kresli_konec")
        return [
            [tuple(call.kwargs[k] for k in klice) for call in m.call_args_list]
            for m in (repetice, volta)
        ]

    def test_repetice_a_volta_pretnute_delenim(self):
        data = _husty_zapis(
            repetice=[{"od_taktu": 1, "do_taktu": 2, "krat": 2}],
            volty=[{"cislo": 1, "od_taktu": 1, "do_taktu": 2}],
        )
        repetice, volty = self._kresby(data)
        ocekavane = [(1, 1, True, False), (0, 0, False, True)]
        self.assertEqual(repetice, ocekavane)
        self.assertEqual(volty, ocekavane)

    def test_stranka_je_na_vysku(self):
        from zpevnik.akordy_pdf import vygeneruj_pdf

        pdf = vygeneruj_pdf(Pisen(nazev="T"), _husty_zapis())
        sirka = float(re.search(rb"/MediaBox \[ 0 0 ([\d.]+) ", pdf).group(1))
        self.assertAlmostEqual(sirka, 595.28, places=1)


class TextPresCelyTaktTests(TestCase):
    def sirky(self, bunky):
        from zpevnik.akordy_pdf import _sirky_pozic, _zaregistruj_fonty

        _zaregistruj_fonty()
        return _sirky_pozic([{"takty": [{"bunky": bunky}]}], 30.0, 17.5)

    def test_samotny_text_mrizku_nerozsiri(self):
        for text in ("=AAGA E . .", '"jen kytara a zpěv"', "9 10 7 9"):
            with self.subTest(text):
                self.assertEqual(self.sirky([text, "", "", ""]), self.sirky(["", "", "", ""]))

    def test_akord_a_text_vedle_akordu_jako_driv(self):
        self.assertGreater(self.sirky(["G#m7/D#m7", "", "", ""])[0], 30.0)
        self.assertGreater(self.sirky(["=AAGA E . .", "G", "", ""])[0], 30.0)

    def tecky(self, bunky):
        from unittest import mock

        from reportlab.pdfgen.canvas import Canvas

        from zpevnik.akordy_pdf import vygeneruj_pdf

        data = {
            "schema": 3,
            "takt": {"dob": 4, "hodnota": 4},
            "sekce": [
                {"nazev": "", "radky": [{"takty": [{"bunky": bunky}]}], "repetice": [], "volty": []}
            ],
        }
        with mock.patch.object(Canvas, "circle", autospec=True) as kruh:
            vygeneruj_pdf(Pisen(nazev="T"), data)
        return kruh.call_count

    def test_tecky_za_textem_se_nekresli(self):
        self.assertEqual(self.tecky(["757", "", "", ""]), 0)
        self.assertEqual(self.tecky(["", "", "757", ""]), 2)
        self.assertEqual(self.tecky(["G", "", "", ""]), 3)
        self.assertEqual(self.tecky(["757", "G", "", ""]), 2)


class HlavickaNaVyskuTests(TestCase):
    def test_kratka_hlavicka_beze_zmeny_dlouha_se_vejde(self):
        from reportlab.pdfbase import pdfmetrics

        from zpevnik import akordy_pdf as a

        a._zaregistruj_fonty()
        plne = (a.VELIKOST_TITULKU, a.VELIKOST_INTERPRETA)
        self.assertEqual(a._velikosti_hlavicky("AFRICA", "Toto", 380), plne)
        for nazev, interpret in (("I JUST DIED IN YOUR ARMS", "Cutting Crew"), ("X" * 60, "")):
            vn, vi = a._velikosti_hlavicky(nazev, interpret, 380)
            sirka = pdfmetrics.stringWidth(nazev, a.FONT_POPISEK_TUCNE, vn)
            if interpret:
                sirka += a.MEZERA_NAZEV_INTERPRET
                sirka += pdfmetrics.stringWidth(interpret, a.FONT_POPISEK, vi)
            self.assertLess(vn, a.VELIKOST_TITULKU)
            self.assertAlmostEqual(sirka, 380, places=3)


class ViceAkorduVBunceTests(TestCase):
    def test_mrizku_rozsiri_mene_nez_stejny_text_jako_pokyn(self):
        from zpevnik.akordy_pdf import _sirky_pozic, _zaregistruj_fonty

        _zaregistruj_fonty()

        def sirka(text):
            return _sirky_pozic([{"takty": [{"bunky": [text, "G"]}]}], 20.0, 17.5)[0]

        self.assertLess(sirka("E    E"), sirka('"E    E"'))
        self.assertEqual(sirka("E    E"), sirka("E E"))

    def test_kazdy_akord_se_kresli_barvou_sekce_a_stopka_pod_svym(self):
        from unittest import mock

        from reportlab.pdfgen.canvas import Canvas

        from zpevnik.akordy_pdf import vygeneruj_pdf

        data = {
            "schema": 3,
            "takt": {"dob": 1, "hodnota": 4},
            "sekce": [
                {"nazev": "", "radky": [{"takty": [{"bunky": ["C/E G!"]}]}], "repetice": [], "volty": []}
            ],
        }
        with mock.patch.object(Canvas, "drawString", autospec=True) as text, mock.patch.object(
            Canvas, "circle", autospec=True
        ) as kruh:
            vygeneruj_pdf(Pisen(nazev="T"), data)
        x = {call.args[3]: call.args[1] for call in text.call_args_list}
        self.assertLess(x["C"], x["/E"])
        self.assertLess(x["/E"], x["G"])
        self.assertEqual(kruh.call_count, 1)
        self.assertGreater(kruh.call_args.args[1], x["G"])


class RucniDeleniTests(TestCase):
    def ridky(self):
        data = _husty_zapis()
        for takt in data["sekce"][0]["radky"][0]["takty"]:
            takt["bunky"] = ["C", "", "", ""]
        return data

    def plan(self, data, **volba):
        from zpevnik.akordy_pdf import rozvrzeni

        plan = rozvrzeni({**data, **volba})
        return plan["taktu_na_radek"], plan["rucne"]

    def test_vsechny_tri_hodnoty(self):
        husty, ridky = _husty_zapis(), self.ridky()
        for volba in ({}, {"pdf_taktu_na_radek": None}):
            self.assertEqual(self.plan(husty, **volba), (2, False))
            self.assertEqual(self.plan(ridky, **volba), (4, False))
        self.assertEqual(self.plan(husty, pdf_taktu_na_radek=4), (4, True))
        self.assertEqual(self.plan(ridky, pdf_taktu_na_radek=2), (2, True))

    def test_serializer_pusti_jen_null_2_4(self):
        from zpevnik.serializers import AkordovyZapisSerializer

        for hodnota in (None, 2, 4):
            s = AkordovyZapisSerializer(data={**_husty_zapis(), "pdf_taktu_na_radek": hodnota})
            self.assertTrue(s.is_valid(), s.errors)
            self.assertEqual(s.validated_data["pdf_taktu_na_radek"], hodnota)
        bez = AkordovyZapisSerializer(data=_husty_zapis())
        self.assertTrue(bez.is_valid(), bez.errors)
        self.assertNotIn("pdf_taktu_na_radek", bez.validated_data)
        for hodnota in (0, 1, 3, 8, "x", True):
            s = AkordovyZapisSerializer(data={**_husty_zapis(), "pdf_taktu_na_radek": hodnota})
            self.assertFalse(s.is_valid(), hodnota)


class SetlistApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.clen = User.objects.create_user("clen_setlist", password="heslo123")
        self.client.force_authenticate(self.clen)
        self.zpevnik = Zpevnik.objects.create(nazev="Kapela")
        self.jiny = Zpevnik.objects.create(nazev="Druhá kapela")
        self.a = Pisen.objects.create(nazev="Á", interpret="X")
        self.b = Pisen.objects.create(nazev="Bé")
        self.cizi = Pisen.objects.create(nazev="Cizí")
        PolozkaZpevniku.objects.create(zpevnik=self.zpevnik, pisen=self.a, kod=201)
        PolozkaZpevniku.objects.create(zpevnik=self.zpevnik, pisen=self.b, kod=215)
        PolozkaZpevniku.objects.create(zpevnik=self.jiny, pisen=self.a, kod=7)

    def _vytvor(self, **data):
        data.setdefault("nazev", "Zkouška")
        data.setdefault("zpevnik", self.zpevnik.id)
        return self.client.post("/api/setlisty/", data, format="json")

    def test_poradi_podle_seznamu_a_duplicita_povolena(self):
        r = self._vytvor(
            polozky=[{"pisen": self.b.id}, {"pisen": self.a.id}, {"pisen": self.b.id, "poradi": 0}]
        )
        self.assertEqual(r.status_code, 201, r.data)
        polozky = r.data["polozky"]
        self.assertEqual([p["pisen"] for p in polozky], [self.b.id, self.a.id, self.b.id])
        self.assertEqual([p["poradi"] for p in polozky], [0, 1, 2])
        self.assertEqual([p["kod"] for p in polozky], [215, 201, 215])
        self.assertEqual(polozky[1]["nazev"], "Á")
        self.assertEqual(polozky[1]["interpret"], "X")
        self.assertFalse(polozky[1]["ma_akordy"])
        self.assertFalse(polozky[1]["ma_pdf"])

        r = self.client.patch(
            f"/api/setlisty/{r.data['id']}/",
            {"polozky": [{"pisen": self.a.id}, {"pisen": self.b.id}]},
            format="json",
        )
        self.assertEqual([p["pisen"] for p in r.data["polozky"]], [self.a.id, self.b.id])
        self.assertEqual(r.data["nazev"], "Zkouška")

    def test_zpevnik_je_povinny_a_nemenny(self):
        r = self.client.post("/api/setlisty/", {"nazev": "Bez"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("zpevnik", r.data)
        self.assertEqual(self._vytvor(zpevnik=None).status_code, 400)

        sid = self._vytvor().data["id"]
        r = self.client.patch(f"/api/setlisty/{sid}/", {"zpevnik": self.jiny.id}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.client.patch(
            f"/api/setlisty/{sid}/",
            {"zpevnik": self.zpevnik.id, "datum": "2026-12-13"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["datum"], "2026-12-13")

    def test_cizi_pisen_je_400_a_nic_nezmeni(self):
        r = self._vytvor(polozky=[{"pisen": self.cizi.id}])
        self.assertEqual(r.status_code, 400)
        self.assertIn("Cizí", str(r.data["polozky"]))
        self.assertEqual(Setlist.objects.count(), 0)

        sid = self._vytvor(polozky=[{"pisen": self.a.id}]).data["id"]
        r = self.client.patch(
            f"/api/setlisty/{sid}/", {"polozky": [{"pisen": self.cizi.id}]}, format="json"
        )
        self.assertEqual(r.status_code, 400)
        self.assertEqual(PolozkaSetlistu.objects.get(setlist_id=sid).pisen_id, self.a.id)

    def test_filtr_a_razeni(self):
        self._vytvor(nazev="bez data")
        self._vytvor(nazev="stary", datum="2026-01-01")
        self._vytvor(nazev="novy", datum="2026-12-01")
        self._vytvor(nazev="jinde", zpevnik=self.jiny.id)
        r = self.client.get(f"/api/setlisty/?zpevnik={self.zpevnik.id}")
        self.assertEqual([s["nazev"] for s in r.data["results"]], ["novy", "stary", "bez data"])

    def test_clen_smi_smazat_a_neprihlaseny_nic(self):
        sid = self._vytvor().data["id"]
        anonym = APIClient()
        url = f"/api/setlisty/{sid}/"
        self.assertEqual(anonym.get(url).status_code, 403)
        self.assertEqual(anonym.post("/api/setlisty/", {}, format="json").status_code, 403)
        self.assertEqual(anonym.patch(url, {"nazev": "x"}, format="json").status_code, 403)
        self.assertEqual(anonym.delete(url).status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_polozky_nejdou_zapsat_mimo_setlist(self):
        self._vytvor(polozky=[{"pisen": self.a.id}])
        pk = PolozkaSetlistu.objects.get().pk
        r = self.client.patch(
            f"/api/polozky-setlistu/{pk}/", {"pisen": self.cizi.id}, format="json"
        )
        self.assertEqual(r.status_code, 405)

    def test_nahled_smazani_zpevniku_pocita_jeho_setlisty(self):
        self._vytvor(polozky=[{"pisen": self.b.id}])
        self.client.force_authenticate(
            User.objects.create_user("admin_setlist", password="heslo123", is_staff=True)
        )
        r = self.client.get(f"/api/zpevniky/{self.zpevnik.id}/smazat-nahled/")
        self.assertEqual(r.data["setlisty_zpevniku"], 1)
        self.assertEqual(r.data["setlisty"], 0)
