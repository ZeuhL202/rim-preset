"""Tests for the rimworld-mod-scaffold generator/validator.  Run: python3 -m unittest discover tests"""

import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".claude" / "skills" / "rimworld-mod-scaffold" / "scripts" / "rimmod.py"
spec = importlib.util.spec_from_file_location("rimmod", SCRIPT)
rimmod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rimmod)


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = rimmod.main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def new(self, *extra):
        out = self.tmp / "Mod"
        code, stdout, stderr = run("new", "--name", "Better Beds", "--author", "Zeuhl", "-o", out, "--json", *extra)
        self.assertEqual(code, 0, stderr)
        return out, json.loads(stdout)

    def test_xml_only_mod_is_valid(self):
        out, info = self.new()
        self.assertFalse(info["csharp"])
        self.assertEqual(info["packageId"], "Zeuhl.BetterBeds")
        self.assertFalse((out / "Source").exists())
        code, stdout, _ = run("validate", out, "--strict", "--json")
        self.assertEqual(code, 0, stdout)

    def test_full_mod(self):
        out, info = self.new("--harmony", "--settings", "--versions", "1.7", "1.6")
        self.assertTrue(info["csharp"])
        self.assertEqual(info["versions"], ["1.6", "1.7"])
        about = ET.parse(out / "About/About.xml").getroot()
        self.assertEqual(about.findtext("modDependencies/li/packageId"), "brrainz.harmony")
        lf = ET.parse(out / "LoadFolders.xml").getroot()
        self.assertEqual([c.tag for c in lf], ["v1.6", "v1.7"])
        csproj = (out / "Source/BetterBeds/BetterBeds.csproj").read_text(encoding="utf-8")
        self.assertIn("<RimWorldVersion Condition=\"'$(RimWorldVersion)' == ''\">1.7</RimWorldVersion>", csproj)
        self.assertIn("net10.0", csproj)
        self.assertIn('ExcludeAssets="runtime"', csproj)
        for f in ("BetterBedsMod.cs", "BetterBedsSettings.cs", "BetterBedsDefOf.cs", "HarmonyPatches/Game_FinalizeInit_Patch.cs"):
            self.assertTrue((out / "Source/BetterBeds" / f).exists(), f)
        self.assertTrue((out / "About/Preview.png").read_bytes().startswith(b"\x89PNG"))
        code, stdout, _ = run("validate", out, "--json")
        result = json.loads(stdout)
        self.assertEqual(result["errors"], [])

    def test_xml_escaping(self):
        out, _ = self.new("--description", "A <b> & \"c\"")
        about = ET.parse(out / "About/About.xml").getroot()
        self.assertEqual(about.findtext("description"), "A <b> & \"c\"")

    def test_rejects_bad_package_id(self):
        code, _, err = run("new", "--name", "X", "--author", "Y", "--package-id", "bad_id", "-o", self.tmp / "m")
        self.assertEqual(code, 2)
        self.assertIn("packageId", err)

    def test_requires_ascii_code_name_for_japanese_name(self):
        code, _, err = run("new", "--name", "快適なベッド", "--author", "Zeuhl", "-o", self.tmp / "m")
        self.assertEqual(code, 2)
        code, _, err = run("new", "--name", "快適なベッド", "--author", "Zeuhl", "--code-name", "ComfyBeds",
                           "-o", self.tmp / "m")
        self.assertEqual(code, 0, err)

    def test_bad_versions_give_an_error_not_a_crash(self):
        code, _, err = run("new", "--name", "X Mod", "--author", "A", "--versions", "1.7a", "-o", self.tmp / "m")
        self.assertEqual(code, 2)
        self.assertIn("1.7a", err)
        spec = self.tmp / "spec.json"
        spec.write_text(json.dumps({"name": "Y Mod", "author": "A", "versions": "1.6"}), encoding="utf-8")
        code, stdout, err = run("new", "--spec", spec, "-o", self.tmp / "m2", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(stdout)["versions"], ["1.6"])

    def test_refuses_non_empty_output(self):
        self.new()
        code, _, _ = run("new", "--name", "Better Beds", "--author", "Zeuhl", "-o", self.tmp / "Mod")
        self.assertEqual(code, 2)


class DefcheckHelperTests(unittest.TestCase):
    def test_pick_ref_version_prefers_latest_stable(self):
        avail = ["1.6.4633", "1.6.4871", "1.7.5028", "1.7.5041-unstable", "1.7.5041", "1.7.999-unstable", "1.70.1"]
        self.assertEqual(rimmod.pick_ref_version(avail, "1.7"), "1.7.5041")
        self.assertEqual(rimmod.pick_ref_version(avail, "1.6"), "1.6.4871")
        self.assertIsNone(rimmod.pick_ref_version(avail, "1.5"))

    def test_load_folders_from_loadfolders_xml(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            code, _, err = run("new", "--name", "X Mod", "--author", "Me", "--versions", "1.6", "1.7", "-o", tmp / "m")
            self.assertEqual(code, 0, err)
            self.assertEqual(rimmod.load_folders_for(tmp / "m", "1.6"), ["/", "Common", "1.6"])
            (tmp / "m/LoadFolders.xml").unlink()
            self.assertEqual(rimmod.load_folders_for(tmp / "m", "1.7"), ["/", "Common", "1.7"])
            self.assertEqual(rimmod.load_folders_for(tmp / "m", "1.5"), ["/", "Common"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class GameRefHelperTests(unittest.TestCase):
    def test_find_game_dir_and_version(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            self.assertIsNone(rimmod.find_game_dir(str(tmp)))
            mac = tmp / "RimWorldMac.app"
            (mac / "Data/Core/Defs").mkdir(parents=True)
            (tmp / "Version.txt").write_text("1.7.5041 rev1\n", encoding="utf-8")
            self.assertEqual(rimmod.find_game_dir(str(tmp)), mac)
            self.assertEqual(rimmod.game_version(mac), "1.7")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class GameRefSafetyTests(unittest.TestCase):
    def test_refuses_non_empty_folder_and_keeps_its_gitignore(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / ".gitignore").write_text("bin/\n", encoding="utf-8")
            code, _, err = run("gameref", "-o", tmp)
            self.assertEqual(code, 2)
            self.assertIn("空ではありません", err)
            self.assertEqual((tmp / ".gitignore").read_text(encoding="utf-8"), "bin/\n")
            self.assertEqual(sorted(p.name for p in tmp.iterdir()), [".gitignore"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_copies_vanilla_defs_from_a_game_install(self):
        tmp = Path(tempfile.mkdtemp())
        orig = rimmod.decompile
        try:
            game = tmp / "RimWorld"
            (game / "Data/Core/Defs/Items").mkdir(parents=True)
            (game / "Data/Core/Defs/Items/A.xml").write_text("<Defs/>", encoding="utf-8")
            (game / "Data/Odyssey/Patches").mkdir(parents=True)
            (game / "Data/Core/Languages").mkdir()
            (game / "Version.txt").write_text("1.7.5041 rev1", encoding="utf-8")
            (game / "RimWorldWin64_Data/Managed").mkdir(parents=True)
            (game / "RimWorldWin64_Data/Managed/Assembly-CSharp.dll").write_bytes(b"")
            seen = []

            def fake_decompile(dll, out, log):
                seen.append(dll)
                out.mkdir(parents=True, exist_ok=True)
                (out / "X.cs").write_text("", encoding="utf-8")
            rimmod.decompile = fake_decompile
            code, _, err = run("gameref", "--game-dir", game, "-o", tmp / "out")
            self.assertEqual(code, 0, err)
            dest = tmp / "out/1.7"
            self.assertTrue((dest / "Data/Core/Defs/Items/A.xml").is_file())
            self.assertTrue((dest / "Data/Odyssey/Patches").is_dir())
            self.assertFalse((dest / "Data/Core/Languages").exists())
            self.assertEqual(seen, [game / "RimWorldWin64_Data/Managed/Assembly-CSharp.dll"])
            self.assertEqual((tmp / "out/.gitignore").read_text(encoding="utf-8"), "*\n")
            code, _, err = run("gameref", "--game-dir", game, "-o", tmp / "out")  # rerun into its own folder
            self.assertEqual(code, 0, err)
        finally:
            rimmod.decompile = orig
            shutil.rmtree(tmp, ignore_errors=True)

    def test_default_output_is_outside_the_mod(self):
        old = os.environ.get("RIMMOD_CACHE")
        os.environ["RIMMOD_CACHE"] = "/x/cache"
        try:
            self.assertEqual(rimmod.gameref_dir(), Path("/x/cache/gameref"))
        finally:
            if old is None:
                del os.environ["RIMMOD_CACHE"]
            else:
                os.environ["RIMMOD_CACHE"] = old


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.mod = self.tmp / "Mod"
        code, _, err = run("new", "--name", "Test Mod", "--author", "Me", "--harmony", "-o", self.mod)
        self.assertEqual(code, 0, err)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def errors(self):
        _, stdout, _ = run("validate", self.mod, "--json")
        return json.loads(stdout)["errors"]

    def test_duplicate_defname(self):
        p = self.mod / "Common/Defs/Dup.xml"
        p.write_text('<Defs><ThingDef ParentName="ResourceBase"><defName>TestMod_ExampleResource</defName>'
                     '<label>x</label></ThingDef></Defs>', encoding="utf-8")
        self.assertTrue(any("重複" in e for e in self.errors()))

    def test_broken_xml(self):
        (self.mod / "Common/Defs/Broken.xml").write_text("<Defs><ThingDef></Defs>", encoding="utf-8")
        self.assertTrue(any("XML 構文エラー" in e for e in self.errors()))

    def test_missing_harmony_dependency(self):
        about = self.mod / "About/About.xml"
        tree = ET.parse(about)
        root = tree.getroot()
        root.remove(root.find("modDependencies"))
        tree.write(about, encoding="utf-8")
        self.assertTrue(any("brrainz.harmony" in e for e in self.errors()))

    def test_shipped_0harmony(self):
        (self.mod / "1.7/Assemblies/0Harmony.dll").write_bytes(b"x")
        self.assertTrue(any("0Harmony.dll" in e for e in self.errors()))

    def test_patch_without_xpath(self):
        (self.mod / "Common/Patches/Bad.xml").write_text(
            '<Patch><Operation Class="PatchOperationAdd"><value/></Operation></Patch>', encoding="utf-8")
        self.assertTrue(any("xpath" in e for e in self.errors()))

    def test_thoughtdef_with_stage_labels_needs_no_label(self):
        (self.mod / "Common/Defs/Thoughts.xml").write_text(
            '<Defs><ThoughtDef><defName>TestMod_T</defName><stages><li><label>x</label>'
            '<baseMoodEffect>1</baseMoodEffect></li></stages></ThoughtDef></Defs>', encoding="utf-8")
        _, stdout, _ = run("validate", self.mod, "--json")
        self.assertFalse(any("TestMod_T" in w for w in json.loads(stdout)["warnings"]))

    def test_nested_patch_operation_without_xpath(self):
        (self.mod / "Common/Patches/Seq.xml").write_text(
            '<Patch><Operation Class="PatchOperationSequence"><operations>'
            '<li Class="PatchOperationAdd"><value/></li></operations></Operation></Patch>', encoding="utf-8")
        self.assertTrue(any("PatchOperationAdd に <xpath>" in e for e in self.errors()))

    def test_duplicate_between_common_and_version_folder(self):
        dup = ('<Defs><ThingDef ParentName="ResourceBase"><defName>TestMod_ExampleResource</defName>'
               '<label>x</label></ThingDef></Defs>')
        (self.mod / "1.7/Defs/Dup.xml").write_text(dup, encoding="utf-8")
        self.assertTrue(any("重複" in e for e in self.errors()))

    def test_same_def_in_two_version_folders_is_fine(self):
        code, _, err = run("new", "--name", "Two Mod", "--author", "Me", "--versions", "1.6", "1.7",
                           "--no-examples", "-o", self.tmp / "two")
        self.assertEqual(code, 0, err)
        d = '<Defs><ThingDef><defName>TwoMod_X</defName><label>x</label></ThingDef></Defs>'
        for v in ("1.6", "1.7"):
            (self.tmp / "two" / v / "Defs/X.xml").write_text(d, encoding="utf-8")
        _, stdout, _ = run("validate", self.tmp / "two", "--json")
        self.assertEqual(json.loads(stdout)["errors"], [])

    def test_missing_texture_is_warning(self):
        (self.mod / "Common/Textures/TestMod/Things/ExampleResource.png").unlink()
        _, stdout, _ = run("validate", self.mod, "--json")
        result = json.loads(stdout)
        self.assertTrue(any("テクスチャ" in w for w in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
