// Textkartan i Hajk: Hajks karta (bakgrund och planens lager från GeoServer) bredvid planhandlingens text.
// Hajk är en egen app, så den ligger i en iframe i kartdelen. Sidan och Hajk måste ha samma ursprung (samma server),
// annars kommer sidan inte åt Hajks karta (window.hajkPublicApi.olMap) i iframen.
// Texten väljer temats lager i GeoServer (hajk.json: tema -> lagernamn) och markerar avsnittets objekt ovanpå.
// Ett vanligt skript efter textkarta.js (window.Textkarta), som textkartan.
(() => {
"use strict";
const { start, reportFailure, checkChanged } = window.Textkarta;

const BOUNDARY = "plangeometri";
const WAIT = 30000; // så länge Hajk får på sig att starta (ms)
const ZOOM_OUT = 'button[aria-label="Zooma ut"]';
const RESET = 'button[aria-label="Återställ kartan till startläget"]';
// Läggs in i Hajks sida i iframen: bakgrunden alltid nedtonad, som i webbkartan (klassen bakgrund i textkarta.css), och
// Hajks knapp för startläget borta (med sin ruta), eftersom textkartans Hela planen står där.
const FRAME_CSS = `.bakgrund { filter: grayscale(1) contrast(.85); opacity: .55; }
${RESET}, div:has(> ${RESET}) { display: none !important; }
`;
const GAP = 8; // Hajks avstånd mellan knappgrupperna (px)

// Hela planen står under Hajks zoomknappar, i en egen ruta som Hajks (hajk.css): läget räknas ut från zoomknapparna,
// som flyttar sig med Hajks layout (fönsterbredd, mobil). Hajk ritar knapparna efter kartan, så de väntas in; hittas de
// inte står Hela planen där Hajks knappar brukar sluta (standardläget i hajk.css), hellre än att inte synas alls.
async function placeButtons(frame) {
  const kartdel = document.getElementById("kartdel");
  const zoomOut = () => frame.contentDocument && frame.contentDocument.querySelector(ZOOM_OUT);
  const place = () => {
    const minus = zoomOut();
    if (!minus || !minus.offsetParent) return;
    const group = minus.parentElement.getBoundingClientRect(); // rutan med + och − (i iframens koordinater)
    const area = kartdel.getBoundingClientRect();
    const box = frame.getBoundingClientRect();
    kartdel.style.setProperty("--hela-topp", `${Math.round(box.top - area.top + group.bottom + GAP)}px`);
    kartdel.style.setProperty("--hela-hoger", `${Math.round(area.right - box.left - group.right)}px`);
    kartdel.style.setProperty("--hajk-knapp", `${Math.round(group.width)}px`);
  };
  try {
    await waitFor(() => zoomOut() && zoomOut().offsetParent, "zoomknapparna", 10000);
  } catch (error) {
    console.warn(error.message);
  }
  place();
  kartdel.classList.add("hajk-knappar");
  new ResizeObserver(place).observe(kartdel);
  frame.contentWindow.addEventListener("resize", () => setTimeout(place, 50));
}

// Väntar tills ``test()`` ger ett värde (Hajk startar sin karta och lägger till lagren efter hand).
function waitFor(test, what, wait = WAIT) {
  return new Promise((resolve, reject) => {
    const until = Date.now() + wait;
    const poll = () => {
      let value;
      try {
        value = test();
      } catch (error) {
        reject(error);
        return;
      }
      if (value) resolve(value);
      else if (Date.now() > until) reject(new Error(`Hajk svarade inte (${what})`));
      else setTimeout(poll, 100);
    };
    poll();
  });
}

async function hajkMap() {
  const setup = await (await fetch("hajk.json", { cache: "no-cache" })).json();
  if (checkChanged) checkChanged(setup.kontroll); // väntar inte: en upplysning om planen ändrats efter exporten
  const frame = document.createElement("iframe");
  frame.id = "hajk";
  frame.title = "Karta över planen (Hajk)";
  frame.src = setup.karta;
  document.getElementById("karta").appendChild(frame);

  const map = await waitFor(() => frame.contentWindow.hajkPublicApi && frame.contentWindow.hajkPublicApi.olMap,
    "kartan");
  window.hajkMap = map; // för felsökning
  // Hajks karta går redan att flytta och zooma med tangentbordet (den har en tabbstopp); den får samma beskrivning
  // som webbkartans egen karta, så att en skärmläsare säger vad den är och hur den styrs.
  map.getTargetElement().setAttribute("aria-label",
    "Karta över planen. Flytta med piltangenterna, zooma med plus och minus.");
  // Textkartan räknar om planens objekt (EPSG:3857) till Hajks projektion med sin egen OpenLayers, som inte känner
  // till SWEREF 99 och de andra svenska projektionerna: de läggs in med proj4 (definitionerna ur Hajks karta).
  const code = map.getView().getProjection().getCode();
  if (code !== "EPSG:3857" && !ol.proj.get(code)) {
    const definition = (setup.projektioner || []).find((p) => p.code === code);
    if (!definition || !window.proj4) throw new Error(`Kartans projektion ${code} saknas i hajk.json`);
    for (const p of setup.projektioner) window.proj4.defs(p.code, p.definition);
    ol.proj.proj4.register(window.proj4);
  }
  const wmsLayers = () => map.getAllLayers().filter((l) => l.getSource() && l.getSource().getParams);
  // Planens lager i Hajk: WMS-lagret som ritar planens gräns. Temat byter vilka tabeller GeoServer ritar (LAYERS).
  const layer = await waitFor(() => wmsLayers().find((l) => `${l.getSource().getParams().LAYERS}`.split(",")
    .some((name) => name === setup.lager || name === setup.lager.split(":").pop())), `lagret ${setup.lager}`);
  // Hajk ger lagret ritordningen ur kartans drawOrder (1000 och uppåt). Textkartans markering och namn ligger på
  // zIndex 100 och 101 och ska ritas ovanpå GeoServers bild: planens lager läggs direkt över bakgrunden.
  layer.setZIndex(1);

  // Bakgrundskartan alltid nedtonad, som i webbkartan. Hajk ritar bakgrunden (OpenStreetMap eller en WMS, se
  // hajk.json) i samma ruta som planens lager, så den byts mot ett lager av samma slag med klassen bakgrund (samma
  // OpenLayers som Hajk: konstruktorn tas från Hajks lager). En WMS kan dröja: den väntas in en stund.
  const wanted = setup.bakgrund || { typ: "osm" };
  const isBackground = (l) => {
    const source = l.getSource();
    if (!source || l === layer) return false;
    if (wanted.typ === "wms") {
      return source.getParams && `${source.getParams().LAYERS}` === wanted.lager;
    }
    const urls = source.getUrls && source.getUrls();
    return urls && urls.some((url) => url.includes("openstreetmap"));
  };
  let background = map.getAllLayers().find(isBackground);
  if (!background) {
    background = await waitFor(() => map.getAllLayers().find(isBackground), "bakgrundskartan", 5000)
      .catch((error) => console.warn(error.message));
  }
  if (background) {
    const Kind = background.constructor;
    map.removeLayer(background);
    map.getLayers().insertAt(0, new Kind({ source: background.getSource(), className: "bakgrund" }));
  }
  // Textkartans lager (markeringen och etiketterna) ska vara Hajks egen OpenLayers, samma som kartan: etiketterna tar
  // bort namn som krockar (declutter), och det gör kartan bara för sina egna lager. Hajk lämnar inte ut OpenLayers,
  // men har alltid egna vektorlager i kartan; klasserna tas därifrån. Stilarna och objekten är textkartans egna.
  const hajkVector = map.getAllLayers().find((l) => l.getSource() && l.getSource().getFeatures
    && l.getDeclutter && !(l instanceof ol.layer.Vector));
  if (hajkVector) {
    window.ol.layer = { ...window.ol.layer, Vector: hajkVector.constructor };
    window.ol.source = { ...window.ol.source, Vector: hajkVector.getSource().constructor };
  }
  const style = frame.contentDocument.createElement("style");
  style.textContent = FRAME_CSS + (setup.css || "");
  frame.contentDocument.head.appendChild(style);
  placeButtons(frame); // väntar inte: kartan och texten startar medan Hajk ritar sina knappar

  const all = Object.values(setup.teman).flat();
  const boundary = new Set(setup.teman[BOUNDARY] || []);
  const onTheme = (theme) => {
    const wanted = new Set(theme ? [...(setup.teman[theme] || []), ...boundary] : all);
    const names = setup.ordning.filter((name) => wanted.has(name));
    // GeoServer ritar stilarna utan etiketter (<lager>_utan_text); namnen ritar textkartan, annars blir de dubbla.
    // Planens gräns har ingen text och behåller sin stil ("").
    const styles = names.map((name) => (boundary.has(name) ? "" : `${name}_utan_text`));
    layer.getSource().updateParams({ LAYERS: names.join(","), STYLES: styles.join(",") });
    layer.setVisible(true);
  };
  return { map, onTheme, symbols: false, labels: true };
}

start({ createMap: hajkMap }).catch(reportFailure);
})();
