"""Ställer in GeoServer för sidan (Hajk eller Origo) via GeoServers REST-gränssnitt: arbetsyta, koppling till planens PostGIS-schema,
ett lager per tabell som planen har innehåll i, med stilen ur Rita Översiktsplan och samma stil utan etiketter
(``<lager>_utan_text``: textkartan skriver namnen själv, annars blir de dubbla). Kan köras om.

    python konfigurera_geoserver.py --lager geoserver-lager.json --stilar <mapp> [--env-fil .env]

Samma skript som i rita-oversiktsplan-origomap. ``--lager`` är lagerlistan ``geoserver-lager.json``: ``skapa_sida.py``
skriver den (i Rita Översiktsplans Origo-paket ligger den i mappen ``geoserver/`` tillsammans med stilarna, SLD). ``--stilar`` är mappen med
stilarna: i Origo-paketet samma mapp, annars där pluginet sparade dem (*Spara stilar för GeoServer (SLD)…*). Uppgifterna om servrarna läses ur miljövariabler, eller ur en fil
med rader ``NAMN=värde`` (``--env-fil``); lösenorden skrivs aldrig ut:

    GEOSERVER_URL        GeoServer, t.ex. http://127.0.0.1:8080/geoserver
    GEOSERVER_ANVANDARE  standard admin
    GEOSERVER_LOSENORD
    GEOSERVER_ARBETSYTA  standard oversiktsplan
    PG_VARD, PG_PORT, PG_DATABAS, PG_SCHEMA   planens databas och schema (som i pluginet)
    PG_ANVANDARE, PG_LOSENORD                 gärna en användare som bara får läsa
    PG_SSL               DISABLE, ALLOW, PREFER (standard), REQUIRE, VERIFY_CA eller VERIFY_FULL

Ren Python (3.9 eller senare), inget annat behövs."""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

GEOMETRY_TITLE = {"polygon": "ytor", "line": "linjer", "point": "punkter"}


def read_env_file(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip().strip("'\"")
    return values


def without_labels(sld: bytes) -> bytes:
    """Stilen utan etiketter: TextSymbolizer tas bort, och regler som då inte ritar något tas bort helt."""
    plain = re.sub(rb"\s*<(\w+:)?TextSymbolizer\b.*?</(\w+:)?TextSymbolizer>", b"", sld, flags=re.S)
    return re.sub(rb"\s*<(\w+:)?Rule>(?:(?!</(?:\w+:)?Rule>).)*?</(\w+:)?Rule>",
                  lambda m: m.group(0) if b"Symbolizer" in m.group(0) else b"", plain, flags=re.S)


def style_kind(sld: bytes) -> str:
    """QGIS skriver SLD 1.1 (Symbology Encoding): den måste skickas som se+xml, annars läses den som SLD 1.0 och
    GeoServer ritar med sin grå standardstil."""
    return "application/vnd.ogc.se+xml" if b'version="1.1.0"' in sld[:600] else "application/vnd.ogc.sld+xml"


class GeoServer:
    def __init__(self, url: str, user: str, password: str):
        self.base = url.rstrip("/") + "/rest"
        self.auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()

    def call(self, method, path, body=None, content_type="application/json", accept="application/json"):
        data = body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else None)
        request = urllib.request.Request(self.base + path, data=data, method=method,
                                         headers={"Authorization": self.auth, "Content-Type": content_type,
                                                  "Accept": accept})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.status, response.read().decode()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode(errors="replace")[:300]

    def exists(self, path) -> bool:
        return self.call("GET", path)[0] == 200


def step(text, result, ok=(200, 201)):
    code, answer = result
    print(f"{text}: {'ok' if code in ok else f'FEL {code}: {answer}'}")
    if code not in ok:
        sys.exit(1)


def find_style(folder: Path, layer: dict) -> Path:
    """Stilfilen heter som tabellen i pluginet (det långa namnet) eller som lagret i GeoServer."""
    for name in (layer["tabell"], layer["lager"]):
        path = folder / f"{name}.sld"
        if path.is_file():
            return path
    raise FileNotFoundError(f"Ingen stilfil för {layer['lager']} i {folder} ({layer['tabell']}.sld)")


def configure(server: GeoServer, env: dict, layers: list[dict], styles: Path) -> None:
    workspace = env.get("GEOSERVER_ARBETSYTA", "oversiktsplan")
    store = env.get("GEOSERVER_KOPPLING", "plan")
    step("GeoServer svarar", server.call("GET", "/about/version.json"))
    if not server.exists(f"/workspaces/{workspace}.json"):
        step("arbetsyta", server.call("POST", "/workspaces", {"workspace": {"name": workspace}}))
    parameters = {"host": env["PG_VARD"], "port": env.get("PG_PORT", "5432"), "database": env["PG_DATABAS"],
                  "schema": env["PG_SCHEMA"], "dbtype": "postgis", "user": env["PG_ANVANDARE"],
                  "passwd": env["PG_LOSENORD"], "SSL mode": env.get("PG_SSL", "PREFER"),
                  "Expose primary keys": "true", "validate connections": "true", "Loose bbox": "true",
                  "min connections": "1", "max connections": "4"}
    datastore = {"dataStore": {"name": store, "connectionParameters": {
        "entry": [{"@key": k, "$": v} for k, v in parameters.items()]}}}
    if server.exists(f"/workspaces/{workspace}/datastores/{store}.json"):
        step("databaskoppling (uppdaterad)", server.call("PUT", f"/workspaces/{workspace}/datastores/{store}", datastore))
    else:
        step("databaskoppling", server.call("POST", f"/workspaces/{workspace}/datastores", datastore))

    # planens egna punktsymboler (rita_….svg) ska ligga bredvid stilarna i GeoServer
    for svg in sorted(styles.glob("rita_*.svg")):
        step(f"{svg.name}: symbol", server.call("PUT", f"/resource/workspaces/{workspace}/styles/{svg.name}",
                                                svg.read_bytes(), "image/svg+xml"))

    epsg = env.get("PG_EPSG", "EPSG:3006")
    for layer in layers:
        name = layer["lager"]
        title = layer["titel"] if layer["grupp"] in ("plangeometri", "omrade") else \
            f"{layer['titel']}, {GEOMETRY_TITLE.get(layer['geometri'], layer['geometri'])}"
        path = f"/workspaces/{workspace}/datastores/{store}/featuretypes"
        if not server.exists(f"{path}/{name}.json"):
            feature_type = {"featureType": {"name": name, "nativeName": name, "title": title, "srs": epsg,
                                            "projectionPolicy": "FORCE_DECLARED", "enabled": True}}
            step(f"{name}: lager", server.call("POST", path, feature_type))
        step(f"{name}: utbredning", server.call("PUT", f"{path}/{name}?recalculate=nativebbox,latlonbbox",
                                                 {"featureType": {"name": name, "title": title}}))
        sld = find_style(styles, layer).read_bytes()
        for style_name, text in ((name, sld), (f"{name}_utan_text", without_labels(sld))):
            if server.exists(f"/workspaces/{workspace}/styles/{style_name}.json"):  # tas bort så att formatet blir rätt
                step(f"{style_name}: gammal stil borttagen", server.call(
                    "DELETE", f"/workspaces/{workspace}/styles/{style_name}?purge=true&recurse=true"))
            step(f"{style_name}: stil", server.call(
                "POST", f"/workspaces/{workspace}/styles?name={urllib.parse.quote(style_name)}", text, style_kind(text)))
        step(f"{name}: standardstil", server.call("PUT", f"/layers/{workspace}:{name}",
                                                  {"layer": {"defaultStyle": {"name": f"{workspace}:{name}"}}}))
        step(f"{name}_utan_text: kopplad till lagret", server.call(
            "POST", f"/layers/{workspace}:{name}/styles", {"style": {"name": f"{workspace}:{name}_utan_text"}},
            accept="text/plain"))
    print(f"klart: {len(layers)} lager i arbetsytan {workspace}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--lager", type=Path, required=True, help="geoserver-lager.json från skapa_sida.py")
    parser.add_argument("--stilar", type=Path, required=True, help="mappen med stilfilerna (SLD) från pluginet")
    parser.add_argument("--env-fil", type=Path, help="fil med NAMN=värde (annars miljövariablerna)")
    args = parser.parse_args(argv)
    env = dict(os.environ)
    if args.env_fil:
        env.update(read_env_file(args.env_fil))
    missing = [key for key in ("GEOSERVER_URL", "GEOSERVER_LOSENORD", "PG_VARD", "PG_DATABAS", "PG_SCHEMA",
                               "PG_ANVANDARE", "PG_LOSENORD") if not env.get(key)]
    if missing:
        print("Fel: saknar " + ", ".join(missing) + " (se --help)", file=sys.stderr)
        return 1
    layers = json.loads(args.lager.read_text(encoding="utf-8"))
    server = GeoServer(env["GEOSERVER_URL"], env.get("GEOSERVER_ANVANDARE", "admin"), env["GEOSERVER_LOSENORD"])
    configure(server, env, layers, args.stilar)
    return 0


if __name__ == "__main__":
    sys.exit(main())
