"""Přegenerování PDF všech akordových verzí z uloženého JSON zápisu.

Proč to existuje: vzhled PDF (fonty, barvy, rozvržení) žije v kódu
`akordy_pdf.py`, ale uložený `soubor` je hotový artefakt — po změně vzhledu
zůstane staré PDF, dokud ho někdo neuloží v editoru. Tenhle příkaz to udělá
hromadně.

Výchozí běh je NASUCHO: vypíše, co by přegeneroval, a nic nezapisuje. S
`--provest` přegeneruje `soubor` z `akordy` stejně jako PUT v
`VerzePisneViewSet.akordy`. JSON `akordy` se NEMĚNÍ (schéma zůstává, jaké
bylo) a `upraveno` se nepřepisuje (jde o údržbu, ne o úpravu obsahu).

Anotace jsou ve zlomcích stránky — při změně rozvržení mohou ujet, proto se
u každé verze vypisuje jejich počet (napříč všemi vlastníky).

U každé verze se vypíše i scale sazby, jestli se dělí na 2 takty na řádek a
jestli to určil automat, nebo ruční volba (viz `akordy_pdf.rozvrzeni`).

Chyba jedné verze nesmí shodit ostatní: vypíše se a jede se dál, na konci
je exit code 1, pokud něco selhalo.
"""

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError

from zpevnik.akordy_pdf import rozvrzeni, vygeneruj_pdf
from zpevnik.models import Anotace, VerzePisne


def _popis_sazby(akordy):
    try:
        plan = rozvrzeni(akordy)
    except Exception:  # noqa: BLE001 — vadný zápis ohlásí až samotné generování
        return "scale ?"
    rezim = "ručně" if plan["rucne"] else "auto"
    if plan["taktu_na_radek"] == 4:
        return f"scale {plan['scale']:.3f} · režim {rezim}"
    return (
        f"scale {plan['scale']:.3f} · dělí se na {plan['taktu_na_radek']} takty "
        f"(se 4 takty {plan['scale_4_takty']:.3f}) · režim {rezim}"
    )


class Command(BaseCommand):
    help = "Přegeneruje PDF akordových verzí z uloženého zápisu (výchozí běh je nasucho)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--provest",
            action="store_true",
            help="Opravdu přegenerovat a zapsat soubory. Bez tohoto přepínače jde jen o výpis.",
        )

    def handle(self, *args, **options):
        provest = options["provest"]
        verze_qs = (
            VerzePisne.objects.filter(zdroj=VerzePisne.ZDROJ_AKORDY)
            .select_related("pisen")
            .order_by("pisen_id", "cislo", "pk")
        )

        pocet = 0
        pocet_anotaci_celkem = 0
        chyby = 0
        for verze in verze_qs:
            pocet += 1
            pocet_anotaci = sum(len(a.data) for a in Anotace.objects.filter(verze_pisne=verze))
            pocet_anotaci_celkem += pocet_anotaci
            popis = (
                f"verze id={verze.pk} · píseň id={verze.pisen_id} „{verze.pisen.nazev}“ · "
                f"číslo verze {verze.cislo if verze.cislo is not None else '-'} · "
                f"anotací {pocet_anotaci} · {_popis_sazby(verze.akordy)}"
            )

            if not provest:
                self.stdout.write(f"[nasucho] {popis}")
                continue

            try:
                if not verze.akordy:
                    raise CommandError("verze nemá uložený akordový zápis")
                pdf_bytes = vygeneruj_pdf(verze.pisen, verze.akordy)
                verze.soubor.save(f"akordy-{verze.pk}.pdf", ContentFile(pdf_bytes), save=False)
                verze.save(update_fields=["soubor"])
            except Exception as exc:  # noqa: BLE001 — jedna chyba nesmí shodit ostatní
                chyby += 1
                self.stderr.write(f"[CHYBA] {popis}: {exc}")
            else:
                self.stdout.write(f"[hotovo] {popis}")

        rezim = "přegenerováno" if provest else "k přegenerování (nasucho, nic se nezapsalo)"
        self.stdout.write(
            f"Součet: {pocet} akordových verzí {rezim}, anotací celkem {pocet_anotaci_celkem}"
            + (f", chyb {chyby}" if provest else "")
            + "."
        )
        if chyby:
            raise CommandError(f"Selhalo {chyby} verzí (viz výpis výše).")
