import secrets
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


def cesta_pro_soubor_verze(instance, filename):
    """Cestu na disku skládá výhradně server — jméno od klienta se zahazuje.

    Tím je path traversal vyloučený konstrukčně: do cesty nevstupuje žádný
    uživatelský vstup. Rok/měsíc drží počet souborů v jedné složce v rozumných
    mezích, vlastní jméno je náhodné UUID (nejde uhodnout ani z ID verze).
    """
    dnes = timezone.now()
    return f"verze/{dnes:%Y/%m}/{uuid.uuid4().hex}.pdf"


class Pisen(models.Model):
    """Kmenová píseň — nese jen metadata, obsah nesou verze.

    ŽÁDNÝ vlastní kód — ten je vlastností zařazení do konkrétního zpěvníku
    (viz PolozkaZpevniku), ne písně samotné. Stejná píseň může být ve dvou
    zpěvnících různých kapel pod dvěma různými čísly; číslování je věc
    zpěvníku/repertoáru, ne písně. Identita písně v databázi je PK (`id`),
    to jediné je napříč appkou skutečně unikátní a neměnné."""

    nazev = models.CharField(max_length=255)
    interpret = models.CharField(max_length=255, blank=True)
    tonina = models.CharField(max_length=20, blank=True, verbose_name="Tónina")
    capo = models.PositiveSmallIntegerField(null=True, blank=True)
    tempo = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="BPM, pro vizuální metronom"
    )
    odkaz_nahravka = models.URLField(blank=True, verbose_name="Odkaz na nahrávku")

    class Meta:
        verbose_name = "Píseň"
        verbose_name_plural = "Písně"
        ordering = ["nazev"]

    def __str__(self):
        return self.nazev

    def aktivni_verze(self, user=None):
        """Logika auto-loadu verze z README: (1) uživatelova nejnovější personal,
        jinak (2) confirmed, jinak (3) nejnovější cokoliv (bez cizích personal verzí).
        Vrací None, pokud píseň nemá žádnou verzi.

        Volá se `self.verze.all()` bez dalšího filtrování, takže při
        `prefetch_related("verze")` na volající straně proběhne 0 dalších dotazů
        (filtrování/výběr nejnovější se dál dělá v Pythonu, ne přes DB filter/order_by,
        aby se prefetch cache dala znovupoužít).
        """
        Verze = self.verze.model
        verze_list = list(self.verze.all())
        if not verze_list:
            return None

        authenticated_user = user if getattr(user, "is_authenticated", False) else None

        def nejnovejsi(seznam):
            return max(seznam, key=lambda v: v.vytvoreno)

        if authenticated_user is not None:
            osobni = [
                v
                for v in verze_list
                if v.stav == Verze.STAV_PERSONAL and v.vlastnik_id == authenticated_user.id
            ]
            if osobni:
                return nejnovejsi(osobni)

        potvrzene = [v for v in verze_list if v.stav == Verze.STAV_CONFIRMED]
        if potvrzene:
            return nejnovejsi(potvrzene)

        if authenticated_user is not None:
            zbytek = [
                v
                for v in verze_list
                if not (v.stav == Verze.STAV_PERSONAL and v.vlastnik_id != authenticated_user.id)
            ]
        else:
            zbytek = [v for v in verze_list if v.stav != Verze.STAV_PERSONAL]

        if not zbytek:
            return None
        return nejnovejsi(zbytek)

    def dalsi_cislo_verze(self):
        """Další volné pořadové číslo verze (max + 1, 1 pro první verzi) —
        viz VerzePisne.cislo. Nepřečíslovává, jen navrhuje další volné."""
        maximum = self.verze.aggregate(m=models.Max("cislo"))["m"]
        return (maximum or 0) + 1


class VerzePisne(models.Model):
    """Konkrétní obsahová verze písně (PDF, později text/ChordPro)."""

    TYP_PDF = "pdf"
    TYP_TEXT = "text"
    TYP_OBSAHU_CHOICES = [
        (TYP_PDF, "PDF"),
        (TYP_TEXT, "Text"),
    ]

    STAV_DRAFT = "draft"
    STAV_DOWNLOAD = "download"
    STAV_CONFIRMED = "confirmed"
    STAV_HANDMADE = "handmade"
    STAV_PERSONAL = "personal"
    STAV_CHOICES = [
        (STAV_DRAFT, "Koncept"),
        (STAV_DOWNLOAD, "Stažené"),
        (STAV_CONFIRMED, "Potvrzené"),
        (STAV_HANDMADE, "Ručně vyrobené"),
        (STAV_PERSONAL, "Osobní"),
    ]

    ZDROJ_PDF = "pdf"
    ZDROJ_AKORDY = "akordy"
    ZDROJ_CHOICES = [
        (ZDROJ_PDF, "Nahrané PDF"),
        (ZDROJ_AKORDY, "Akordový zápis"),
    ]

    pisen = models.ForeignKey(Pisen, on_delete=models.CASCADE, related_name="verze")
    # Pořadové číslo verze V RÁMCI PÍSNĚ — přiděluje server při vytvoření
    # (Pisen.dalsi_cislo_verze, max + 1), nikdy klient. Po smazání verze se
    # zbylá čísla NEPŘEČÍSLOVÁVAJÍ — "verze 3" zůstává "verze 3", i když
    # verze 1 a 2 už neexistují. Bez týhle vlastnosti nejde v detailu písně
    # rozeznat, která verze je která (viz PC_zpevnik_akordovy_zapis_upravy.md).
    cislo = models.PositiveIntegerField(null=True, blank=True, verbose_name="Číslo verze")
    typ_obsahu = models.CharField(
        max_length=10, choices=TYP_OBSAHU_CHOICES, default=TYP_PDF
    )
    soubor = models.FileField(upload_to=cesta_pro_soubor_verze, blank=True, null=True)
    # Akordový zápis (viz PC_zpevnik_akordovy_zapis.md) — zdroj je vždycky
    # JSON zápis, `soubor` je z něj VYGENEROVANÉ PDF (viz akordy_pdf.py), ne
    # nahrané. Tím zadarmo funguje čtečka, stage mode i anotace — ty pracují
    # jen se souborem, nikdy s `akordy` přímo. `zdroj=pdf` (default) je
    # beze změny chování, `akordy` zůstává NULL — obojí platí pro všechny
    # verze vytvořené před touhle funkcí.
    zdroj = models.CharField(max_length=10, choices=ZDROJ_CHOICES, default=ZDROJ_PDF)
    akordy = models.JSONField(
        null=True,
        blank=True,
        help_text="Zdrojová data akordového zápisu (jen zdroj=akordy) — viz PC_zpevnik_akordovy_zapis.md",
    )
    puvodni_nazev_souboru = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Jméno, pod kterým soubor nahrál uživatel — jen pro zobrazení, "
        "na disku se nepoužívá",
    )
    stav = models.CharField(max_length=20, choices=STAV_CHOICES, default=STAV_DRAFT)
    vlastnik = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="verze_pisni",
        null=True,
        blank=True,
        help_text="Povinné jen u stavu 'personal'",
    )
    vytvoreno = models.DateTimeField(auto_now_add=True)
    upraveno = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Verze písně"
        verbose_name_plural = "Verze písní"
        ordering = ["-upraveno"]
        constraints = [
            models.UniqueConstraint(
                fields=["pisen", "cislo"], name="unikatni_cislo_verze_pisne"
            ),
        ]

    def __str__(self):
        return f"{self.pisen} ({self.get_stav_display()})"


class Slozka(models.Model):
    """Stromová struktura pro organizaci zpěvníků."""

    nazev = models.CharField(max_length=255)
    rodic = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        related_name="podslozky",
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = "Složka"
        verbose_name_plural = "Složky"
        ordering = ["nazev"]

    def __str__(self):
        return self.nazev


class Zpevnik(models.Model):
    nazev = models.CharField(max_length=255)
    slozka = models.ForeignKey(
        Slozka,
        on_delete=models.SET_NULL,
        related_name="zpevniky",
        null=True,
        blank=True,
    )
    verejny_token = models.CharField(
        max_length=64,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
        help_text="Neuhodnutelný token pro veřejný (read-only) odkaz",
    )
    # `through` schválně — kód písně je vlastnost TOHOTO zařazení
    # (PolozkaZpevniku), ne písně samotné. Viz Pisen a PolozkaZpevniku výš/níž.
    pisne = models.ManyToManyField(
        Pisen, through="PolozkaZpevniku", related_name="zpevniky", blank=True
    )

    class Meta:
        verbose_name = "Zpěvník"
        verbose_name_plural = "Zpěvníky"
        ordering = ["nazev"]

    def __str__(self):
        return self.nazev

    def save(self, *args, **kwargs):
        # Prázdný token drž jako NULL, ne "" — jednak by dvě prázdné hodnoty
        # spadly na unique constraintu, jednak "nemá token" musí být jednoznačný
        # stav (zpěvník bez tokenu je veřejně nedostupný).
        if not self.verejny_token:
            self.verejny_token = None
        return super().save(*args, **kwargs)

    def vygeneruj_verejny_token(self):
        """Kryptograficky bezpečný token (secrets, ne uuid4/random) pro veřejný odkaz."""
        self.verejny_token = secrets.token_urlsafe(32)
        self.save(update_fields=["verejny_token"])
        return self.verejny_token


class PolozkaZpevniku(models.Model):
    """Píseň v konkrétním zpěvníku — kód je vlastnost TOHOTO zařazení, ne
    písně samotné (viz Pisen). Stejná píseň může být ve dvou zpěvnících
    různých kapel/repertoárů pod dvěma různými čísly zároveň — proto číslo
    žije tady, ne na Pisen. VerzePisne a Anotace se tohohle netýkají, na
    Pisen se odkazují přes PK, ten je pořád jednoznačný a stálý napříč
    appkou."""

    zpevnik = models.ForeignKey(Zpevnik, on_delete=models.CASCADE, related_name="polozky")
    pisen = models.ForeignKey(Pisen, on_delete=models.CASCADE, related_name="polozky_zpevniku")
    kod = models.PositiveIntegerField(verbose_name="Kód")

    class Meta:
        verbose_name = "Položka zpěvníku"
        verbose_name_plural = "Položky zpěvníku"
        ordering = ["kod"]
        constraints = [
            # Kód je unikátní jen VNITŘ zpěvníku, ne globálně — to je celý
            # smysl týhle tabulky.
            models.UniqueConstraint(fields=["zpevnik", "kod"], name="unikatni_kod_ve_zpevniku"),
            # A píseň nejde do stejného zpěvníku zařadit dvakrát (i kdyby
            # pod jiným kódem) — to by nedávalo smysl.
            models.UniqueConstraint(fields=["zpevnik", "pisen"], name="pisen_jednou_ve_zpevniku"),
        ]

    def __str__(self):
        return f"{self.zpevnik} #{self.kod}: {self.pisen}"


class Setlist(models.Model):
    """Trvalé pojmenované pořadí písní, nezávislé na session."""

    nazev = models.CharField(max_length=255)
    # Setlist žije vždy pod jedním zpěvníkem. NULL jen kvůli záznamům z doby
    # před tímhle polem — v appce se neukazují, API nový bez zpěvníku nepustí.
    zpevnik = models.ForeignKey(
        Zpevnik, on_delete=models.CASCADE, related_name="setlisty", null=True
    )
    datum = models.DateField(null=True, blank=True)
    pisne = models.ManyToManyField(
        Pisen, through="PolozkaSetlistu", related_name="setlisty"
    )
    vytvoreno = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Setlist"
        verbose_name_plural = "Setlisty"
        ordering = [models.F("datum").desc(nulls_last=True), "-vytvoreno"]

    def __str__(self):
        return self.nazev


class PolozkaSetlistu(models.Model):
    setlist = models.ForeignKey(
        Setlist, on_delete=models.CASCADE, related_name="polozky"
    )
    pisen = models.ForeignKey(Pisen, on_delete=models.CASCADE)
    poradi = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Položka setlistu"
        verbose_name_plural = "Položky setlistu"
        ordering = ["poradi"]

    def __str__(self):
        return f"{self.setlist} #{self.poradi}: {self.pisen}"


class Session(models.Model):
    """Živý kanál kapelník + členové, řízený pollingem na frontendu."""

    kapelnik = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sessions_jako_kapelnik",
    )
    setlist = models.ForeignKey(
        Setlist,
        on_delete=models.SET_NULL,
        related_name="sessions",
        null=True,
        blank=True,
    )
    aktualni_pozice = models.PositiveIntegerField(default=0)
    aktivni = models.BooleanField(default=True)
    vytvoreno = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Session"
        verbose_name_plural = "Session"
        ordering = ["-vytvoreno"]

    def __str__(self):
        return f"Session {self.pk} ({self.kapelnik})"


class Anotace(models.Model):
    """Poznámková overlay vrstva nad PDF (nebo nad kmenovou písní)."""

    verze_pisne = models.ForeignKey(
        VerzePisne,
        on_delete=models.CASCADE,
        related_name="anotace",
        null=True,
        blank=True,
    )
    pisen = models.ForeignKey(
        Pisen,
        on_delete=models.CASCADE,
        related_name="anotace",
        null=True,
        blank=True,
    )
    vlastnik = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="anotace"
    )
    data = models.JSONField(
        default=list,
        help_text="Seznam objektů: textbox, akord, tab_grid, znacka — s pozicí (x, y, strana)",
    )
    vytvoreno = models.DateTimeField(auto_now_add=True)
    upraveno = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Anotace"
        verbose_name_plural = "Anotace"
        ordering = ["-upraveno"]
        constraints = [
            # Na dvojici (verze, uživatel) existuje nejvýš jeden záznam —
            # celá sada poznámek se ukládá najednou jako jedno pole, takže
            # druhý řádek by znamenal tiše rozdvojené poznámky. Postgres bere
            # NULL jako různé hodnoty, takže tohle neomezuje anotace vedené
            # na kmenové písni (verze_pisne = NULL).
            models.UniqueConstraint(
                fields=["verze_pisne", "vlastnik"],
                name="unikatni_anotace_verze_vlastnik",
            )
        ]

    def __str__(self):
        cil = self.verze_pisne or self.pisen
        return f"Anotace {self.vlastnik} — {cil}"
