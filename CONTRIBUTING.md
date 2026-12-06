# Bidra till Hajk-kartan för Rita Översiktsplan

Tack för att du vill hjälpa till! Tillägget är ungt och all återkoppling är värdefull, särskilt från dig som kör Hajk
och GeoServer i en kommun och har en annan miljö än den jag har provat med.

## Rapportera fel eller önska något

Öppna ett ärende under [Issues](https://github.com/ritaplan/rita-oversiktsplan-hajk/issues). Ange gärna
Hajk-version, hur Hajk körs (utvecklingsläge, produktionsbygge eller Docker), GeoServer-version, kartans
koordinatsystem, vilken version av Rita Översiktsplan webbkartan är exporterad med och vad som syns i webbläsarens
konsol. **Klistra inte in lösenord, nycklar, innehållet i `geoserver.env` eller adresser till interna system, och
bifoga aldrig en plan med uppgifter du inte får dela.** Skärmbilder hjälper mycket.

Frågor om Hajk i sig hör hemma i [Hajks eget repo](https://github.com/hajkmap/Hajk), och frågor om hur planen,
bokmärkena och webbkartan görs i QGIS hör till [Rita Översiktsplan](https://github.com/ritaplan/rita-oversiktsplan).

## Köra och prova koden

- **Verktygen** (`verktyg/`) har tester som bara kräver Python 3.9 eller senare, inte QGIS, Hajk eller GeoServer:

  ```
  python -m unittest discover tests -v
  ```

- **Sidan** (`hajkmap/hajk.js` och `hajk.css`) provas i en webbläsare: bygg en sida med `skapa_sida.py` enligt
  [README](README.md) och lägg den på samma server som en Hajk med kartan och lagret ur `karta-mall.json`, mot en
  GeoServer med en plan, till exempel pluginets exempelplan för Exempelstads kommun. Prova att byta avsnitt och tema,
  klicka på namn i texten och i kartan, och att sidan fungerar på en smal skärm.

## Kodstil

- **Texterna på sidan är på svenska, koden på engelska** (namn på funktioner och variabler). Kommentarer får vara på
  svenska där de förklarar varför.
- Verktygen använder **bara Pythons egna moduler**, och sidan bara det Hajk redan har (OpenLayers). Lägg inte till
  egna beroenden.
- Lösenord läses ur en fil eller miljövariabel och **skrivs aldrig ut**, inte heller i felmeddelanden. Se
  [SECURITY.md](SECURITY.md).
- Följ stilen i omgivande kod. Liten och tydlig kod före smart kod.

## Pull requests

1. Forka repot och skapa en gren.
2. Prova ändringen enligt ovan. På GitHub körs testerna, kodanalys (CodeQL) och OpenSSF Scorecard; de ska vara gröna.
   Hittar du en säkerhetsbrist: öppna inte ett ärende eller en pull request, utan följ [SECURITY.md](SECURITY.md).
3. Beskriv vad ändringen gör och varför, och lägg en rad i [CHANGELOG.md](CHANGELOG.md) under *Ej utgivet*.
4. Öppna en pull request.

Genom att bidra godkänner du att ditt bidrag licensieras under samma licens som projektet (GPL-2.0-or-later).
