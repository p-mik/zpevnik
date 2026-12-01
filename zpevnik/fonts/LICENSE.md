# Fonty pro generovaný akordový PDF

Použité pro `zpevnik/akordy_pdf.py` (viz `PC_zpevnik_akordovy_zapis.md`) — bez
závislosti na systémových fontech v Docker image.

- **JetBrainsMono-Regular.ttf**, **JetBrainsMono-Bold.ttf**,
  **JetBrainsMono-Italic.ttf** — [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono)
  v2.304 (oficiální release), © 2020 The JetBrains Mono Project Authors.
  Licence: SIL Open Font License 1.1 (plné znění v `OFL-JetBrainsMono.txt`).
  Aktuálně jediné fonty, které `akordy_pdf.py` používá (české znaky ověřeny;
  chybí jen ♩ U+2669, proto hlavička píše „BPM“).

Níže uvedené fonty (Carlito, DejaVu) už kód NEPOUŽÍVÁ — zůstaly v repu jen do
doby, než je Peťa výslovně schválí ke smazání.

- **Carlito-Bold.ttf** — [Carlito](https://github.com/googlefonts/carlito),
  © 2010–2013 tyPoland Łukasz Dziedzic. Licence: SIL Open Font License 1.1.
- **DejaVuSans.ttf**, **DejaVuSans-Bold.ttf** — [DejaVu Fonts](https://dejavu-fonts.github.io/),
  odvozeno z Bitstream Vera. Licence: Bitstream Vera License (volná, s
  povolenou redistribucí).

Oba fonty volně redistribuovatelné, zdrojové balíčky Debianu
(`fonts-crosextra-carlito`, `fonts-dejavu-core`).
