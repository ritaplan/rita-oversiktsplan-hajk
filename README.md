# Rita Översiktsplan – Hajk-karta

> **Arkiverat i december 2026.** Det här arkivet uppdateras inte längre. Rita Översiktsplan gör samma sida och
> samma skript direkt ur QGIS: dialogen *Webbkarta* → *Exportera* → *Hajk med GeoServer*. Se
> [handboken](https://github.com/ritaplan/rita-oversiktsplan/blob/main/docs/handbok/webbkarta.md#hajk-med-geoserver).

Översiktsplanens text bredvid en [Hajk](https://github.com/hajkmap/Hajk)-karta. Texten styr kartan: när du läser
ett avsnitt visar kartan temat och markerar det som avsnittet handlar om. Kartbilden kommer från GeoServer, genom Hajk.

Det här är ett tillägg till QGIS-pluginet [Rita Översiktsplan](https://github.com/ritaplan/rita-oversiktsplan). Pluginet
gör webbkartan: texten ur planhandlingen (Word), planens objekt och kopplingarna mellan avsnitt och objekt. Arkivet
här sätter in webbkartans textdel bredvid en karta i Hajk och ställer in GeoServer för den. Det är samma sak som
[rita-oversiktsplan-origomap](https://github.com/ritaplan/rita-oversiktsplan-origomap) gör för Origo.

Från Rita Översiktsplan 0.1.31 gör pluginet samma sak själv: välj *Hajk med GeoServer* under *Exportera för
webbservern* i *Webbkarta*. Verktygen här är till för den som vill bygga sidan på servern ur en fristående export.

**Prova testkartan:** <https://ritaplan.xyz/hajk/oversiktsplan/> – en påhittad översiktsplan för Exempelstads
kommun, med Hajk och GeoServer på samma sätt som här.

> **Förhandsversion.** Provad med en påhittad exempelplan, Hajk 4.3 (Node-backend, Docker) och GeoServer 3.0.2 på en
> server. Inte provad med en riktig översiktsplan eller i en kommuns egen Hajk. Kräver Rita Översiktsplan 0.1.29 eller
> senare.

## Så fungerar sidan

- Sidan är webbkartans `index.html` med Hajk i kartdelen. Hajk är en egen app och ligger i en iframe. Webbkartans egen
  karta startar inte; `hajk.js` startar textdelen med Hajks karta i stället.
- `hajk.js` når kartan i iframen genom Hajks publika API (`window.hajkPublicApi.olMap`). Det går bara när sidan och
  Hajk har **samma ursprung** (samma server och port), annars stoppar webbläsaren det.
- Planens lager är **ett** WMS-lager i Hajk, ritat som en enda bild. När temat byts i texten ändrar `hajk.js` vilka
  tabeller GeoServer ritar (`LAYERS`), så att bara temat och planens gräns syns.
- GeoServer ritar med stilarna utan etiketter (`<lager>_utan_text`). Namnen i kartan skriver textdelen själv, ovanpå
  markeringen, så att de inte blir dubbla.
- Kartan i Hajk visas utan Hajks egna menyer och verktyg (`clean=true`). Bakgrunden är OpenStreetMap, alltid
  nedtonad. Textdelen har egen teckenförklaring, egen info med länkar till texten och knappen *Hela planen*.
- Kartan är i SWEREF 99 TM. GeoServer räknar om planens lager om planen har ett annat koordinatsystem. Textdelen räknar
  om planens objekt med [proj4js](https://github.com/proj4js/proj4js) (följer med i `hajkmap/`).

## Det här behövs

- Planen i **PostGIS**, sparad med Rita Översiktsplan (eller planens GeoPackage i GeoServer, se `--tabellnamn`).
- **GeoServer** med en användare som får ändra konfigurationen via REST, och en databasanvändare som får läsa planens
  schema.
- **Hajk** med Node-backend (provat med 4.3). Hajks proxy till GeoServer (`PROXY_GEOSERVER` i Hajks `.env`) gör att
  kartan hämtar GeoServers bilder från samma adress som Hajk. Annars behövs en adress till GeoServers WMS på samma
  server.
- En plats för sidans filer på **samma server som Hajk**, till exempel en mapp under Hajks `static/client/` (se nedan)
  eller en egen sökväg i webbservern framför Hajk.
- Python 3.9 eller senare. Verktygen använder bara Pythons egna moduler.

## Gör så här

1. **I QGIS, med Rita Översiktsplan:**
   - Skapa bokmärken i planhandlingen och koppla avsnitten till planens innehåll.
   - Skriv webbkartan (*Webbkarta*) till en mapp.
   - Spara stilarna med *Spara stilar för GeoServer (SLD)…* till en annan mapp.
2. **Bygg sidan och Hajks konfiguration:**

   ```
   python verktyg/skapa_sida.py --webbkarta <webbkartans mapp> --hajk /hajk/ --karta oversiktsplan --ut <sidans mapp>
   ```

   - `--hajk` är adressen till Hajk sett från sidan (Hajks startsida, där `?m=<karta>` läggs till).
   - `--karta` är kartans namn i Hajk (standard `oversiktsplan`). Lagret i Hajk heter `<karta>_plan`.
   - `--wms` är GeoServers WMS för arbetsytan sett från webbläsaren. Standard är Hajks proxy:
     `<hajk>api/v2/proxy/geoserver/<arbetsyta>/wms`.
   - `--arbetsyta` är arbetsytan i GeoServer (standard `oversiktsplan`).
   - `--app-data <Hajks App_Data>` lägger in kartan och lagret direkt i Hajk (`layers.json` och `<karta>.json`). Utan
     den hamnar de i `<sidans mapp>/hajk/` för att läggas in för hand eller med Hajks admin. Det kan köras om: lagret
     med samma id byts ut.

   I Git Bash på Windows görs en adress som börjar med `/` om till en filsökväg: kör då med `MSYS_NO_PATHCONV=1`
   först på raden, eller i PowerShell.
3. **Ställ in GeoServer.** Skriv uppgifterna i en fil som bara du kan läsa, till exempel `geoserver.env`:

   ```
   GEOSERVER_URL=http://127.0.0.1:8080/geoserver
   GEOSERVER_LOSENORD=…
   PG_VARD=localhost
   PG_DATABAS=gis
   PG_SCHEMA=oversiktsplan
   PG_ANVANDARE=karta_ro
   PG_LOSENORD=…
   ```

   Kör sedan:

   ```
   python verktyg/konfigurera_geoserver.py --lager <sidans mapp>/geoserver-lager.json --stilar <stilarnas mapp> --env-fil geoserver.env
   ```

   Skriptet är samma som i Origo-versionen. Det skapar arbetsytan, kopplingen till databasen och ett lager per tabell
   som planen har innehåll i, var och ett med två stilar: pluginets stil och samma stil utan etiketter. Det kan köras
   om. Lösenorden skrivs aldrig ut. Alla inställningar står i `python verktyg/konfigurera_geoserver.py --help`.
4. **Hajks proxy till GeoServer.** I Hajks `.env`, med GeoServers adress sedd från Hajk (i Docker gärna containerns
   namn):

   ```
   PROXY_GEOSERVER=http://geoserver:8080/geoserver
   ```

   Starta om Hajk efteråt.
5. **Lägg ut sidans mapp** så att den nås från samma server som Hajk. Med Hajk i Docker kan mappen monteras i Hajks
   klient, så att den nås under Hajks adress (här `/hajk/sidor/<namn>/`):

   ```
   docker run … -v <mappen med sidorna>:/usr/app/static/client/sidor:ro … ghcr.io/hajkmap/hajk:4.3
   ```

   Ta inte med `geoserver-lager.json` och `hajk/` om du inte vill visa tabellnamnen (filerna behövs bara i steg 2–3).

## Filer

| Fil | Vad |
|---|---|
| `hajkmap/hajk.js` | startar Hajk i kartdelen och textdelen med Hajks karta, byter lager och stil i GeoServer efter temat |
| `hajkmap/hajk.css` | Hajk i kartdelen, textdelens knappar och rutor på rätt plats bredvid Hajks |
| `hajkmap/karta-mall.json` | grunden för kartan i Hajk (Hajk 4.3:s standardkarta utan exempel) |
| `hajkmap/proj4.js` | proj4js 2.19.10, för att textdelen ska kunna räkna om till kartans projektion (MIT, `LICENSE-proj4.md`) |
| `verktyg/skapa_sida.py` | bygger sidan: `index.html`, `hajk.json` (karta, tema → lager), Hajks karta och lager, lagerlistan för GeoServer |
| `verktyg/konfigurera_geoserver.py` | ställer in GeoServer via REST (samma som i Origo-versionen) |
| `tests/` | tester av verktygen utan server: `python -m unittest discover tests` |

## Kända begränsningar

- `skapa_sida.py` gör bara kartor i SWEREF 99 TM med OpenStreetMap som bakgrund. `hajk.js` klarar också en
  WMS som bakgrund. Pluginets eget Hajk-paket (*Webbkarta → Hajk* i Rita Översiktsplan 0.1.33) låter dig välja
  en lokal SWEREF 99-zon och en WMS-bakgrund.
- `hajk.js` använder delar av Hajk som inte är ett dokumenterat API: kartan i `window.hajkPublicApi.olMap`, Hajks egna
  vektorlager (för att textdelens lager ska ritas med samma OpenLayers som kartan) och knappen *Återställ kartan till
  startläget* (som döljs). En ny Hajk-version kan behöva en ny `hajk.js`.
- Hajk startar en hel app i iframen, så kartan tar några sekunder att visa första gången.
- Stilarna är QGIS SLD 1.1 med pluginets anpassningar för GeoServer. Egna punktsymboler (SVG) laddas upp bredvid
  stilarna, men det är inte provat med en riktig plan.
- GeoServers objektinfo används inte: ett klick i kartan visar textdelens egen info.

## Licens

GPL-2.0-or-later, som Rita Översiktsplan. Se `LICENSE`. proj4js (MIT) följer med i `hajkmap/` med sin licens. Hajk
(MIT) och OpenLayers följer inte med i arkivet.
