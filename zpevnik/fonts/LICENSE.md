# Fonty pro generovaný akordový PDF

Použité pro `zpevnik/akordy_pdf.py` (viz `PC_zpevnik_akordovy_zapis.md`) — bez
závislosti na systémových fontech v Docker image.

- **JetBrainsMono-Regular.ttf**, **JetBrainsMono-Bold.ttf**,
  **JetBrainsMono-Italic.ttf** — [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono)
  v2.304 (oficiální release), © 2020 The JetBrains Mono Project Authors.
  Licence: SIL Open Font License 1.1 (plné znění v `OFL-JetBrainsMono.txt`).
  Aktuálně jediné fonty, které `akordy_pdf.py` používá (české znaky ověřeny;
  chybí jen ♩ U+2669, proto hlavička píše „BPM“).

Dřívější fonty (Carlito, DejaVu) byly odstraněny — kód je už nepoužívá.
