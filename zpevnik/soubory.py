"""Chráněné servírování souborů.

Django soubor sám neposílá — blokoval by tím gunicorn worker na celou dobu
přenosu. Místo toho ověří práva a vrátí prázdnou odpověď s hlavičkou
`X-Accel-Redirect`; soubor pak ze složky pošle nginx, který to umí.

Nginx vhost (viz our-hub/infra/nginx/zpevnik.upupaepops.cz.conf):

    location /protected/ {
        internal;
        alias /opt/zpevnik/media/;
    }

`internal` znamená, že /protected/ nejde zvenčí zavolat přímo — jen jako
následek X-Accel-Redirect z Djanga. Proto ve vhostu nesmí vzniknout žádný
`location /media/`, který by stejné soubory servíroval bez kontroly práv.
"""

import os
import re
from urllib.parse import quote

from django.conf import settings
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse

from .models import PolozkaZpevniku, VerzePisne


CACHE_CONTROL_SOUBORU = "private, no-cache"


def smi_cist_verzi(user, verze):
    """Personal verze je soukromá (vlastník + admin), ostatní vidí každý přihlášený."""
    if not (user and user.is_authenticated):
        return False
    if verze.stav == VerzePisne.STAV_PERSONAL:
        return bool(user.is_staff or verze.vlastnik_id == user.id)
    return True


def _hlavicka_disposition(nazev_k_zobrazeni, stahnout=False):
    """`inline` — čtečka má PDF zobrazit; `attachment` jen na výslovné
    `?stahnout=1` (Export ve čtečce)."""
    bezpecny = nazev_k_zobrazeni or "noty.pdf"
    # filename* kvůli diakritice v názvech písní (RFC 5987).
    typ = "attachment" if stahnout else "inline"
    # safe="" — v hodnotě filename* nesmí zůstat ani lomítko.
    return f"{typ}; filename*=UTF-8''{quote(bezpecny, safe='')}"


def nazev_ke_stazeni(verze, zpevnik_id=None):
    """„{kód} {název písně} – v{číslo}.pdf“. Kód platí jen v rámci zpěvníku;
    bez zpěvníku (nebo když v něm píseň není) se vynechá."""
    kod = None
    if zpevnik_id and zpevnik_id.isdecimal():
        kod = (
            PolozkaZpevniku.objects.filter(zpevnik_id=int(zpevnik_id), pisen_id=verze.pisen_id)
            .values_list("kod", flat=True)
            .first()
        )
    casti = [f"{kod:03d}"] if kod is not None else []
    casti.append(verze.pisen.nazev)
    if verze.cislo is not None:
        casti.append(f"– v{verze.cislo}")
    # Znaky, které souborový systém v názvu nesnese („AC/DC“, „Proč?“).
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", " ".join(casti)) + ".pdf"


def odpoved_se_souborem(verze, stahnout=False, zpevnik_id=None):
    """Odpověď, která nechá soubor poslat nginx.

    Cesta v X-Accel-Redirect se skládá **výhradně z hodnoty v databázi**
    (`verze.soubor.name`), nikdy z parametru requestu. Klient volí jen to,
    o kterou verzi si řekne — a jestli na ni má právo, se rozhoduje dřív,
    než se sem vůbec dostane.

    Obě větve posílají `Cache-Control: private, no-cache`. URL souboru se
    nemění, ale obsah ano (`pregeneruj_akordy_pdf`, uložení v editoru akordů).
    Bez hlavičky si prohlížeč odvodil dobu platnosti sám a po přegenerování
    1. 12. 2026 dál ukazoval staré PDF, aniž by se serveru zeptal.
    `no-cache` = smí uložit, ale před použitím ověří (nginx pošle levné 304);
    `no-store` ne, iPad by stahoval znovu při každém listování. `private` =
    žádná sdílená cache, soubory jsou za přihlášením nebo tokenem.
    """
    if not verze.soubor:
        raise Http404("Verze nemá nahraný soubor.")

    nazev = verze.soubor.name

    # Obrana do hloubky: cesta z DB musí zůstat relativní a bez '..'. Když se sem
    # něco takového dostane, je to bug jinde — a nesmí skončit servírováním
    # souboru mimo media složku.
    if nazev.startswith("/") or nazev.startswith("\\") or ".." in nazev.replace("\\", "/").split("/"):
        raise Http404("Neplatná cesta k souboru.")

    disposition = _hlavicka_disposition(
        nazev_ke_stazeni(verze, zpevnik_id)
        if stahnout
        else verze.puvodni_nazev_souboru or os.path.basename(nazev),
        stahnout,
    )

    if settings.X_ACCEL_REDIRECT:
        odpoved = HttpResponse(content_type="application/pdf")
        odpoved["X-Accel-Redirect"] = settings.X_ACCEL_PREFIX + quote(nazev)
        odpoved["Content-Disposition"] = disposition
        odpoved["Cache-Control"] = CACHE_CONTROL_SOUBORU
        return odpoved

    # Nouzový režim pro lokální vývoj, kde nginx neběží. V produkci musí být
    # X_ACCEL_REDIRECT=True — hlídá to i system check zpevnik.E001 v apps.py.
    if not verze.soubor.storage.exists(nazev):
        raise Http404("Soubor na disku neexistuje.")
    odpoved = FileResponse(verze.soubor.open("rb"), content_type="application/pdf")
    odpoved["Content-Disposition"] = disposition
    odpoved["Cache-Control"] = CACHE_CONTROL_SOUBORU
    return odpoved


def naplanuj_smazani_souboru(storages_a_jmena):
    """Smaže soubory z disku, ale AŽ PO ÚSPĚŠNÉM COMMITU aktuální transakce
    (`transaction.on_commit`) — kdyby transakce spadla (rollback), DB řádky
    zůstanou a soubory k nim taky, místo aby zbyly záznamy bez souboru.

    POZOR — tohle je záměrně JINÉ chování než zbytek appky: běžné mazání
    verze (VerzePisneViewSet, admin) soubor na disku NEmaže vůbec, viz
    `uklid_souboru` management command a jeho docstring — dává to prostor
    překlep v adminu ještě vzít zpět. Tady (PC_zpevnik_sprava.md bod 5,
    "Smazat píseň"/"Smazat zpěvník") je to naopak explicitní, potvrzená
    admin akce (typování názvu na potvrzení) — okamžité smazání je žádoucí.

    `storages_a_jmena` — seznam dvojic (storage, name), ne cest ani
    FieldFile objektů — v okamžiku volání můžou už patřit smazaným řádkům
    (FieldFile.path by po smazání instance nemuselo jít spolehlivě znovu
    sestavit), storage+name samo o sobě stačí a nezávisí na existenci řádku.
    """
    dvojice = list(storages_a_jmena)
    if not dvojice:
        return

    def _smaz():
        for storage, jmeno in dvojice:
            try:
                storage.delete(jmeno)
            except OSError:
                pass  # už smazané/nedostupné — cíl (soubor pryč) je stejně splněný

    transaction.on_commit(_smaz)
