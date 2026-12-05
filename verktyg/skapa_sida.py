"""Bygger en sida med översiktsplanens text bredvid en Hajk-karta, ur en webbkarta från Rita Översiktsplan.

    python verktyg/skapa_sida.py --webbkarta <mapp> --hajk <adress> --ut <mapp> [--karta oversiktsplan]
                                 [--wms <adress>] [--arbetsyta oversiktsplan] [--app-data <mapp>]
                                 [--tabellnamn postgis|geopackage]

``--webbkarta`` är mappen som Rita Översiktsplan skriver med *Webbkarta* (index.html, plan.json, planhandling.html,
textkarta.js/css, vendor/, bilder/). ``--hajk`` är adressen till Hajk sett från sidan, till exempel ``/hajk/``. Sidan
och Hajk måste ligga på samma server (samma ursprung), annars kommer sidan inte åt Hajks karta. ``--karta`` är namnet
på kartan i Hajk (``?m=``). ``--wms`` är GeoServers WMS för arbetsytan sett från webbläsaren; standard är Hajks egen
proxy till GeoServer (``<hajk>api/v2/proxy/geoserver/<arbetsyta>/wms``, se README).

I ``--ut`` hamnar webbkartans filer och:
- ``index.html``: webbkartans sida med Hajk i kartdelen,
- ``hajk.json``: kartan i Hajk, vilka lager i GeoServer som hör till vilket tema i texten, ritordningen och kartans
  projektioner,
- ``hajk.js``/``hajk.css`` och ``proj4.js`` ur ``hajkmap/``,
- ``geoserver-lager.json``: lagren som ``konfigurera_geoserver.py`` ska skapa,
- ``hajk/``: kartan (``<karta>.json``) och lagret (``lager.json``) för Hajks konfiguration (App_Data).

Med ``--app-data`` läggs kartan och lagret också in direkt i Hajks App_Data (layers.json och ``<karta>.json``). Det
kan göras om: lagret med samma id byts ut.

Ren Python (3.9 eller senare), inget annat behövs."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HAJKMAP = HERE.parent / "hajkmap"
TEMPLATE = HAJKMAP / "karta-mall.json"
PAGE_FILES = ("hajk.js", "hajk.css", "proj4.js")

BOUNDARY = "plangeometri"
POLYGON_ONLY = {"plangeometri", "omrade"}  # tabeller utan _polygon/_line/_point
GEOMETRY = {"yta": "polygon", "linje": "line", "punkt": "point"}
DRAWING_ORDER = {"polygon": 0, "line": 1, "point": 2}  # ytor underst, planens gräns överst
# Som Rita Översiktsplans storage.db_name: PostgreSQL kortar namn till 63 byte
MAX_IDENTIFIER = 63
SHORT_NAMES = {"sarskiltvardefullabyggnadsverkallmannaplatserochbebyggelseomraden": "sarskiltvardefullkulturmiljo"}
MAP_NAME = re.compile(r"^[A-Za-z0-9_-]+$")

# Kartan i SWEREF 99 TM, med samma upplösningar som Origo-kartan. GeoServer räknar om planens lager.
PROJECTION = "EPSG:3006"
RESOLUTIONS = [4096 / 2 ** i for i in range(17)]
ORIGIN = [-1200000, 8500000]
EXTENT = [-1200000, 4700000, 2600000, 8500000]


def db_name(name: str, postgis: bool = True) -> str:
    """Tabellens namn i databasen (samma regel som Rita Översiktsplan)."""
    if not postgis or len(name.encode("utf-8")) <= MAX_IDENTIFIER:
        return name
    for long, short in SHORT_NAMES.items():
        name = name.replace(long, short)
    if len(name.encode("utf-8")) <= MAX_IDENTIFIER:
        return name
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]
    head = name.encode("utf-8")[:MAX_IDENTIFIER - 9].decode("utf-8", "ignore")
    return f"{head}_{digest}"


def table_of(group: str, geometry: str) -> str:
    """Tabellen i Boverkets databasmodell (som Rita Översiktsplan skriver den) för en grupp och geometri."""
    if group in POLYGON_ONLY:
        return f"innehall_op_{group}"
    return f"innehall_op_{group}_{GEOMETRY.get(geometry, geometry)}"


def plan_layers(plan: dict, postgis: bool = True) -> list[dict]:
    """Lagren som planen har innehåll i, i ritordning: ytor, linjer, punkter och planens gräns sist (överst)."""
    found: dict[str, dict] = {}
    for feature in plan["objekt"]["features"]:
        props = feature["properties"]
        group, geometry = props["grupp"], props.get("geometri", "yta")
        source = table_of(group, geometry)
        entry = found.setdefault(source, {
            "tabell": source, "lager": db_name(source, postgis), "grupp": group,
            "geometri": "polygon" if group in POLYGON_ONLY else GEOMETRY.get(geometry, geometry),
            "titel": props.get("gruppnamn") or group, "antal": 0})
        entry["antal"] += 1
    return sorted(found.values(), key=lambda e: (e["grupp"] == BOUNDARY, DRAWING_ORDER.get(e["geometri"], 0)))


def boundary_of(layers: list[dict]) -> str:
    return next((l["lager"] for l in layers if l["grupp"] == BOUNDARY), layers[0]["lager"])


def hajk_base(address: str) -> str:
    return address if address.endswith("/") else address + "/"


def default_wms(hajk: str, workspace: str) -> str:
    return f"{hajk_base(hajk)}api/v2/proxy/geoserver/{workspace}/wms"


def layer_id(map_name: str) -> str:
    return f"{map_name}_plan"


def page_setup(layers: list[dict], workspace: str, hajk: str, map_name: str, projections: list[dict]) -> dict:
    """hajk.json för hajk.js: Hajks karta i iframen, lagret, ritordningen, tema (gruppen i plan.json) -> lagernamn,
    och kartans projektioner (textkartans OpenLayers känner bara till EPSG:3857 och EPSG:4326)."""
    themes: dict[str, list[str]] = {}
    for layer in layers:
        themes.setdefault(layer["grupp"], []).append(f"{workspace}:{layer['lager']}")
    return {
        "karta": f"{hajk_base(hajk)}?m={map_name}&clean=true",
        "lager": f"{workspace}:{boundary_of(layers)}",
        "ordning": [f"{workspace}:{l['lager']}" for l in layers],
        "teman": themes,
        "projektioner": [{"code": p["code"], "definition": p["definition"]} for p in projections
                         if p["code"] == PROJECTION],
    }


def hajk_layer(layers: list[dict], workspace: str, wms: str, map_name: str, title: str) -> dict:
    """Planens lager i Hajk (layers.json, wmslayers): ETT WMS-lager som en enda bild, där hajk.js byter lagerlistan
    (LAYERS) efter temat i texten. Ett lager per tabell som rutor ger ett tjugotal anrop per kartbild."""
    name = f"{workspace}:{boundary_of(layers)}"
    return {
        "id": layer_id(map_name), "caption": title, "url": wms, "owner": "", "date": "", "content": "",
        "legend": "", "projection": PROJECTION, "layers": [name],
        "layersInfo": [{"id": name, "caption": title, "legend": "", "infobox": "", "style": "", "queryable": False}],
        "searchFields": None, "displayFields": None, "visibleAtStart": True,
        "tiled": False, "singleTile": True, "opacity": 1, "imageFormat": "image/png", "serverType": "geoserver",
        "attribution": "", "searchUrl": "", "searchPropertyName": "", "searchDisplayName": "",
        "searchOutputFormat": "", "searchGeometryField": "", "infoVisible": False, "infoTitle": "", "infoText": "",
        "infoUrl": "", "infoUrlText": "", "infoOwner": "", "version": "1.3.0", "infoFormat": "application/json",
        "zIndex": None,
    }


def hajk_map(template: dict, map_name: str, title: str) -> dict:
    """Kartan i Hajk: SWEREF 99 TM, OpenStreetMap och planens lager, utan Hajks egna verktyg (textkartan har egen
    teckenförklaring, info och knappen Hela planen). Kartan visas i textkartans iframe med ``clean=true``."""
    config = copy.deepcopy(template)
    config["map"].update({
        "title": title, "projection": PROJECTION, "resolutions": RESOLUTIONS, "origin": ORIGIN, "extent": EXTENT,
        "center": [600000, 6900000], "zoom": 1, "minZoom": 0, "maxZoom": len(RESOLUTIONS) - 1,
        "mapselector": False, "mapcleaner": False, "mapresetter": False, "drawerVisible": False,
        "drawerPermanent": False, "drawerVisibleMobile": False, "showCookieNotice": False,
        "showCookieNoticeButton": False, "confirmOnWindowClose": False, "enableAppStateInHash": False,
        "showThemeToggler": False, "showRecentlyUsedPlugins": False, "introductionEnabled": False,
    })
    config["tools"] = [tool for tool in config["tools"] if tool["type"] == "layerswitcher"]
    options = config["tools"][0]["options"]
    options.update({
        "groups": [{
            "id": f"{map_name}-grupp", "type": "group", "name": title, "toggled": True, "expanded": True,
            "infogroupvisible": False, "infogrouptitle": "", "infogrouptext": "", "infogroupurl": "",
            "infogroupurltext": "", "infogroupopendatalink": "", "infogroupowner": "", "parent": "-1",
            # lågt i ritordningen: textkartans markering och namn (zIndex 100 och 101) ritas ovanpå
            "layers": [{"id": layer_id(map_name), "drawOrder": 1, "visibleAtStart": True, "infobox": ""}],
            "groups": [],
        }],
        "baselayers": [], "enableOSM": True, "OSMVisibleAtStart": True, "quickAccessPresets": [],
        "enableQuickAccessPresets": False, "showQuickAccess": False, "dropdownThemeMaps": False,
    })
    return config


def versioned(name: str) -> str:
    """Filens adress med en version ur innehållet (``hajk.js?v=1a2b3c4d``): webbläsaren hämtar filen igen när den har
    ändrats, i stället för att använda en gammal kopia ur sin cache."""
    return f"{name}?v={hashlib.sha1((HAJKMAP / name).read_bytes()).hexdigest()[:8]}"


def page(index_html: str) -> str:
    """Webbkartans index.html med Hajk i kartdelen. ``data-annan-karta`` gör att webbkartan inte startar sin egen
    karta; hajk.js startar textkartan med Hajks karta (i en iframe i #karta)."""
    replacements = [
        ('<html lang="sv">', '<html lang="sv" data-annan-karta>'),
        ('<link rel="stylesheet" href="textkarta.css">',
         f'<link rel="stylesheet" href="textkarta.css">\n  <link rel="stylesheet" href="{versioned("hajk.css")}">'),
        ('<script defer src="textkarta.js"></script>',
         f'<script defer src="{versioned("proj4.js")}"></script>\n  <script defer src="textkarta.js"></script>\n'
         f'  <script defer src="{versioned("hajk.js")}"></script>'),
    ]
    for old, new in replacements:
        if old not in index_html:
            raise ValueError(f"Webbkartans index.html ser inte ut som väntat (saknar {old!r}). "
                             "Är den skriven av Rita Översiktsplan 0.1.29 eller senare?")
        index_html = index_html.replace(old, new)
    return index_html


def install(app_data: Path, layer: dict, config: dict, map_name: str) -> None:
    """Lägger in lagret i Hajks layers.json (lagret med samma id byts ut) och skriver kartan."""
    layers_file = app_data / "layers.json"
    if not layers_file.is_file():
        raise FileNotFoundError(f"{layers_file} finns inte: --app-data ska vara Hajks App_Data")
    store = json.loads(layers_file.read_text(encoding="utf-8"))
    store["wmslayers"] = [l for l in store.get("wmslayers", []) if l.get("id") != layer["id"]] + [layer]
    layers_file.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    (app_data / f"{map_name}.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def build(webbkarta: Path, out: Path, hajk: str, map_name: str = "oversiktsplan", wms: str | None = None,
          workspace: str = "oversiktsplan", app_data: Path | None = None, postgis: bool = True) -> list[dict]:
    if not MAP_NAME.match(map_name):
        raise ValueError(f"Kartans namn {map_name!r} får bara ha bokstäver a–z, siffror, - och _")
    plan_file = webbkarta / "plan.json"
    if not plan_file.is_file():
        raise FileNotFoundError(f"{plan_file} finns inte: välj mappen som Rita Översiktsplan skrev webbkartan i")
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    layers = plan_layers(plan, postgis)
    if not layers:
        raise ValueError("Planen har inget innehåll med geometri")
    title = plan.get("titel") or "Översiktsplanen"
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    wms = wms or default_wms(hajk, workspace)

    if out.resolve() != webbkarta.resolve():
        shutil.copytree(webbkarta, out, dirs_exist_ok=True)
    (out / "index.html").write_text(page((webbkarta / "index.html").read_text(encoding="utf-8")), encoding="utf-8")
    setup = page_setup(layers, workspace, hajk, map_name, template["projections"])
    (out / "hajk.json").write_text(json.dumps(setup, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "geoserver-lager.json").write_text(json.dumps(layers, ensure_ascii=False, indent=1), encoding="utf-8")
    for name in PAGE_FILES:
        shutil.copy(HAJKMAP / name, out / name)

    layer = hajk_layer(layers, workspace, wms, map_name, title)
    config = hajk_map(template, map_name, title)
    (out / "hajk").mkdir(exist_ok=True)
    (out / "hajk" / f"{map_name}.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "hajk" / "lager.json").write_text(json.dumps(layer, ensure_ascii=False, indent=2), encoding="utf-8")
    if app_data is not None:
        install(app_data, layer, config, map_name)
    return layers


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--webbkarta", type=Path, required=True, help="mappen med webbkartan från Rita Översiktsplan")
    parser.add_argument("--hajk", required=True, help="adressen till Hajk sett från sidan, t.ex. /hajk/")
    parser.add_argument("--ut", type=Path, required=True, help="mappen där sidan skrivs")
    parser.add_argument("--karta", default="oversiktsplan", help="kartans namn i Hajk (standard oversiktsplan)")
    parser.add_argument("--wms", help="GeoServers WMS för arbetsytan sett från webbläsaren "
                                      "(standard: Hajks proxy, <hajk>api/v2/proxy/geoserver/<arbetsyta>/wms)")
    parser.add_argument("--arbetsyta", default="oversiktsplan", help="arbetsytan i GeoServer (standard oversiktsplan)")
    parser.add_argument("--app-data", type=Path, help="Hajks App_Data: lägg in kartan och lagret direkt")
    parser.add_argument("--tabellnamn", choices=("postgis", "geopackage"), default="postgis",
                        help="planen ligger i PostGIS (långa namn kortas som i pluginet) eller i en GeoPackage")
    args = parser.parse_args(argv)
    try:
        layers = build(args.webbkarta, args.ut, args.hajk, args.karta, args.wms, args.arbetsyta, args.app_data,
                       args.tabellnamn == "postgis")
    except (OSError, ValueError) as exc:
        print(f"Fel: {exc}", file=sys.stderr)
        return 1
    print(f"Skrev sidan i {args.ut} med {len(layers)} lager:")
    for layer in layers:
        print(f"  {layer['lager']} ({layer['antal']} objekt)")
    if args.app_data:
        print(f"Kartan {args.karta} och lagret {layer_id(args.karta)} ligger i {args.app_data}")
    else:
        print(f"Lägg in {args.ut / 'hajk'} i Hajk (se README), eller kör igen med --app-data")
    return 0


if __name__ == "__main__":
    sys.exit(main())
