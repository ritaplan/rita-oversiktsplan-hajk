# Ändringar

## 0.1.0 – 2026-12-05

Första versionen.

- `skapa_sida.py` bygger sidan med översiktsplanens text bredvid en Hajk-karta ur webbkartan från Rita Översiktsplan,
  och kartan och planens lager för Hajk (`--app-data` lägger in dem direkt i Hajks App_Data).
- `hajk.js` startar Hajk i kartdelen (iframe, samma ursprung), byter lager och stil i GeoServer efter temat i texten och
  ritar textdelens markering och namn med Hajks egna vektorlager.
- `konfigurera_geoserver.py` från Origo-versionen ställer in GeoServer.
- Planens lager ritas under textdelens markering och namn (Hajk lade det överst).
- *Hela planen* står under Hajks zoomknappar, som en knapp i Hajks stil med symbol, i stället för Hajks knapp för
  startläget. Hajk ritar zoomknapparna efter kartan: de väntas in, och *Hela planen* visas även om de inte hittas.
- Sidans filer (`hajk.js`, `hajk.css`, `proj4.js`) har en version i adressen, så att webbläsaren hämtar nya filer
  efter en ändring.
- Provad med Hajk 4.3 och GeoServer 3.0.2, i dator och mobil.
