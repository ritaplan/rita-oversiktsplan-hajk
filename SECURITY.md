# Säkerhet

Det här är ett tillägg till QGIS-pluginet [Rita Översiktsplan](https://github.com/ritaplan/rita-oversiktsplan). Det
har två delar:

- **Sidan** (`hajkmap/`): `hajk.js` och `hajk.css` körs i webbläsaren tillsammans med webbkartans textdel
  (`textkarta.js`) från pluginet. Hur textdelen hanterar texten ur planhandlingen står i pluginets
  [SECURITY.md](https://github.com/ritaplan/rita-oversiktsplan/blob/main/SECURITY.md). Sidan har ingen egen serverdel:
  den läser planens lager ur GeoServer genom Hajks proxy, och ska ligga på samma server som Hajk.
- **Verktygen** (`verktyg/`) körs av den som publicerar. `konfigurera_geoserver.py` ställer in GeoServer genom dess
  REST-gränssnitt. Användarnamn och lösenord till GeoServer och databasen läses ur miljövariabler eller en fil som du
  skriver själv (`--env-fil`). Skriptet skriver aldrig ut lösenorden, och de finns inte i repot.

På GitHub körs automatisk kodanalys (CodeQL för JavaScript och Python), testerna och OpenSSF Scorecard, och Dependabot
håller de fastlåsta versionerna av GitHub Actions uppdaterade. De ersätter inte en oberoende granskning.

## Rapportera en säkerhetsbrist

Beskriv inte säkerhetsbrister i ett öppet ärende. Använd i stället GitHubs
[privata rapportering](https://github.com/ritaplan/rita-oversiktsplan-hajk/security/advisories/new) (fliken
*Security* → *Report a vulnerability*). Då syns rapporten bara för dig och underhållaren. Skriv gärna:

- vad du gjorde och i vilken version av repot (commit) och av Hajk,
- vad som hände och vad du hade väntat dig,
- om du har ett exempel som visar felet (ta bort uppgifter du inte får dela).

**Vad du kan vänta dig:** repot underhålls av en enskild person på fritiden. Målet är att bekräfta rapporten inom
**14 dagar** och att ha en rättning eller en plan inom 60 dagar för det som är allvarligt.

## Vad som räknas

Som säkerhetsbrist räknas till exempel att sidan kan fås att köra kod eller skicka uppgifter till en adress du inte
angett, eller att verktygen kan läcka lösenord. Att Hajk, GeoServer eller något beroende har en sårbarhet räknas inte
hit: rapportera det till respektive projekt och uppdatera versionen.

## Stödda versioner

Bara den senaste versionen på `main` får rättningar.
