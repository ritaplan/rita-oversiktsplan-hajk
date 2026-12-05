"""Verktygen utan server: sidan och Hajks konfiguration som skapa_sida.py bygger, och stilen utan etiketter.
Ren Python.

    python -m unittest discover tests
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verktyg"))

import konfigurera_geoserver as kg  # noqa: E402
import skapa_sida  # noqa: E402

INDEX = """<!doctype html>
<html lang="sv">
<head>
  <link rel="stylesheet" href="vendor/ol.css">
  <link rel="stylesheet" href="textkarta.css">
  <script src="vendor/ol.js"></script>
  <script defer src="plan.js"></script>
  <script defer src="textkarta.js"></script>
</head>
<body><section id="kartdel"><div id="karta"></div></section></body>
</html>
"""
LONG = "sarskiltvardefullabyggnadsverkallmannaplatserochbebyggelseomraden"


def feature(group, geometry, name="Gruppen"):
    return {"type": "Feature", "geometry": None,
            "properties": {"id": f"{group}-{geometry}", "grupp": group, "gruppnamn": name, "geometri": geometry}}


PLAN = {"titel": "Översiktsplan 2045", "objekt": {"type": "FeatureCollection", "features": [
    feature("utvecklingsinriktning", "punkt", "Utvecklingsinriktning"),
    feature("plangeometri", "yta", "Plangeometri"),
    feature("markochvattenanvandning", "yta", "Mark- och vattenanvändning"),
    feature("markochvattenanvandning", "yta", "Mark- och vattenanvändning"),
    feature("utvecklingsinriktning", "linje", "Utvecklingsinriktning"),
    feature(LONG, "yta", "Särskilt värdefull kulturmiljö"),
    feature("omrade", "yta", "Område"),
]}}


class PageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.web = self.tmp / "webbkarta"
        self.web.mkdir()
        (self.web / "index.html").write_text(INDEX, encoding="utf-8")
        (self.web / "plan.json").write_text(json.dumps(PLAN), encoding="utf-8")
        self.out = self.tmp / "sida"
        self.layers = skapa_sida.build(self.web, self.out, "/hajk", "op2045", workspace="op")

    def read(self, name):
        return json.loads((self.out / name).read_text(encoding="utf-8"))

    def test_layers_are_drawn_areas_first_and_the_plan_boundary_on_top(self):
        names = [l["lager"] for l in self.layers]
        self.assertEqual(names[-1], "innehall_op_plangeometri")
        self.assertLess(names.index("innehall_op_markochvattenanvandning_polygon"),
                        names.index("innehall_op_utvecklingsinriktning_line"))
        self.assertLess(names.index("innehall_op_utvecklingsinriktning_line"),
                        names.index("innehall_op_utvecklingsinriktning_point"))
        self.assertEqual(next(l["antal"] for l in self.layers if l["grupp"] == "markochvattenanvandning"), 2)

    def test_long_table_names_are_shortened_like_the_plugin_does_for_postgis(self):
        layer = next(l for l in self.layers if l["grupp"] == LONG)
        self.assertEqual(layer["tabell"], f"innehall_op_{LONG}_polygon")
        self.assertEqual(layer["lager"], "innehall_op_sarskiltvardefullkulturmiljo_polygon")
        self.assertEqual(skapa_sida.db_name(layer["tabell"], postgis=False), layer["tabell"])

    def test_the_page_setup_maps_the_text_groups_to_geoserver_layers(self):
        setup = self.read("hajk.json")
        self.assertEqual(setup["karta"], "/hajk/?m=op2045&clean=true")
        self.assertEqual(setup["lager"], "op:innehall_op_plangeometri")
        self.assertEqual(setup["teman"]["utvecklingsinriktning"],
                         ["op:innehall_op_utvecklingsinriktning_line", "op:innehall_op_utvecklingsinriktning_point"])
        self.assertEqual(setup["teman"][LONG], ["op:innehall_op_sarskiltvardefullkulturmiljo_polygon"])
        self.assertEqual(setup["ordning"][-1], "op:innehall_op_plangeometri")

    def test_the_page_gets_the_map_projection_for_the_text_map(self):
        setup = self.read("hajk.json")
        self.assertEqual([p["code"] for p in setup["projektioner"]], ["EPSG:3006"])
        self.assertIn("+proj=utm +zone=33", setup["projektioner"][0]["definition"])

    def test_hajk_gets_one_image_layer_through_its_geoserver_proxy(self):
        layer = self.read("hajk/lager.json")
        self.assertEqual(layer["id"], "op2045_plan")
        self.assertEqual(layer["url"], "/hajk/api/v2/proxy/geoserver/op/wms")
        self.assertEqual(layer["layers"], ["op:innehall_op_plangeometri"])
        self.assertTrue(layer["singleTile"])
        self.assertFalse(layer["tiled"])

    def test_a_wms_address_can_be_given(self):
        skapa_sida.build(self.web, self.out, "/hajk/", "op2045", wms="/geoserver/op/wms", workspace="op")
        self.assertEqual(self.read("hajk/lager.json")["url"], "/geoserver/op/wms")

    def test_the_hajk_map_shows_only_the_plan_layer_and_openstreetmap_in_sweref(self):
        config = self.read("hajk/op2045.json")
        self.assertEqual(config["map"]["projection"], "EPSG:3006")
        self.assertEqual(config["map"]["title"], "Översiktsplan 2045")
        self.assertEqual([t["type"] for t in config["tools"]], ["layerswitcher"])
        options = config["tools"][0]["options"]
        self.assertTrue(options["enableOSM"])
        self.assertEqual(options["baselayers"], [])
        self.assertEqual([l["id"] for g in options["groups"] for l in g["layers"]], ["op2045_plan"])
        # under textkartans markering och namn (zIndex 100 och 101)
        self.assertLess(options["groups"][0]["layers"][0]["drawOrder"], 100)

    def test_the_page_starts_hajk_instead_of_the_web_maps_own_map(self):
        html = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("data-annan-karta", html)
        self.assertLess(html.index('src="proj4.js?v='), html.index('src="textkarta.js"'))
        self.assertLess(html.index('src="textkarta.js"'), html.index('src="hajk.js?v='))
        self.assertIn('href="hajk.css?v=', html)
        self.assertIn('src="vendor/ol.js"', html)  # textkartan ritar med webbkartans OpenLayers
        for name in ("hajk.js", "hajk.css", "proj4.js", "geoserver-lager.json"):
            self.assertTrue((self.out / name).is_file(), name)

    def test_the_page_files_carry_a_version_so_browsers_fetch_changes(self):
        html = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'src="{skapa_sida.versioned("hajk.js")}"', html)
        self.assertRegex(skapa_sida.versioned("hajk.js"), r"^hajk\.js\?v=[0-9a-f]{8}$")

    def test_the_map_and_layer_can_be_installed_in_hajk_and_installed_again(self):
        app_data = self.tmp / "App_Data"
        app_data.mkdir()
        other = {"id": "annat", "caption": "Annat lager"}
        (app_data / "layers.json").write_text(json.dumps({"wmslayers": [other], "wfslayers": []}), encoding="utf-8")
        for _ in range(2):
            skapa_sida.build(self.web, self.out, "/hajk", "op2045", workspace="op", app_data=app_data)
        store = json.loads((app_data / "layers.json").read_text(encoding="utf-8"))
        self.assertEqual([l["id"] for l in store["wmslayers"]], ["annat", "op2045_plan"])
        self.assertEqual(store["wfslayers"], [])
        self.assertTrue((app_data / "op2045.json").is_file())

    def test_a_folder_that_is_not_hajk_app_data_is_refused(self):
        with self.assertRaises(FileNotFoundError):
            skapa_sida.build(self.web, self.tmp / "annan", "/hajk", app_data=self.tmp)

    def test_a_map_name_that_hajk_cannot_use_is_refused(self):
        with self.assertRaises(ValueError):
            skapa_sida.build(self.web, self.tmp / "annan", "/hajk", "../karta")

    def test_an_unexpected_page_is_refused(self):
        (self.web / "index.html").write_text("<html></html>", encoding="utf-8")
        with self.assertRaises(ValueError):
            skapa_sida.build(self.web, self.tmp / "annan", "/hajk")


class StyleTests(unittest.TestCase):
    SLD = b"""<StyledLayerDescriptor version="1.1.0"><se:FeatureTypeStyle>
    <se:Rule><se:Name>Yta</se:Name><se:PolygonSymbolizer><se:Fill/></se:PolygonSymbolizer></se:Rule>
    <se:Rule><se:MaxScaleDenominator>100000</se:MaxScaleDenominator>
     <se:TextSymbolizer><se:Label><ogc:PropertyName>namn</ogc:PropertyName></se:Label></se:TextSymbolizer>
    </se:Rule>
    <se:Rule><se:LineSymbolizer/><se:TextSymbolizer><se:Label>x</se:Label></se:TextSymbolizer></se:Rule>
    </se:FeatureTypeStyle></StyledLayerDescriptor>"""

    def test_labels_and_rules_that_only_had_labels_are_removed(self):
        plain = kg.without_labels(self.SLD)
        self.assertNotIn(b"TextSymbolizer", plain)
        self.assertEqual(plain.count(b"<se:Rule>"), 2)
        self.assertIn(b"PolygonSymbolizer", plain)
        self.assertIn(b"LineSymbolizer", plain)

    def test_qgis_styles_are_sent_as_symbology_encoding(self):
        self.assertEqual(kg.style_kind(self.SLD), "application/vnd.ogc.se+xml")
        self.assertEqual(kg.style_kind(b'<StyledLayerDescriptor version="1.0.0">'), "application/vnd.ogc.sld+xml")


if __name__ == "__main__":
    unittest.main()
