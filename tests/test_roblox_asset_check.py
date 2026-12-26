import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "scripts" / "roblox_asset_check.py"
SPEC = importlib.util.spec_from_file_location("roblox_asset_check", SCRIPT)
CHECKER = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(CHECKER)


class AssetCheckerTests(unittest.TestCase):
    def test_documented_animation_id_is_detected_without_warning(self):
        # Mirrors the official Creator Docs Animator:LoadAnimation example pattern.
        source = '''local kickAnimation = Instance.new("Animation")
kickAnimation.AnimationId = "rbxassetid://2515090838"
local track = animator:LoadAnimation(kickAnimation)
track:Play()
'''
        result = CHECKER.analyze_text(source, "official-pattern.lua")
        self.assertEqual(["2515090838"], [item["asset_id"] for item in result["references"]])
        self.assertEqual("animation (AnimationId)", result["references"][0]["usage"])
        self.assertEqual([], result["warnings"])

    def test_multiple_asset_types_are_inventoried(self):
        source = '''sound.SoundId = "rbxassetid://12345"
local image = "rbxassetid://67890"
part.MeshId = "rbxassetid://24680"
'''
        result = CHECKER.analyze_text(source, "assets.luau")
        self.assertEqual(["12345", "67890", "24680"], [item["asset_id"] for item in result["references"]])
        self.assertEqual("audio (SoundId)", result["references"][0]["usage"])
        self.assertEqual("mesh (MeshId)", result["references"][2]["usage"])

    def test_numeric_asset_property_without_uri_prefix_warns(self):
        source = 'sound.SoundId = "12345"\nanim.AnimationId = 54321\n'
        result = CHECKER.analyze_text(source, "bad.lua")
        self.assertEqual(
            ["missing-rbxassetid-prefix", "missing-rbxassetid-prefix"],
            [item["code"] for item in result["warnings"]],
        )

    def test_empty_and_zero_ids_warn(self):
        result = CHECKER.analyze_text(
            'a.SoundId = "rbxassetid://"\nb.AnimationId = "rbxassetid://0"\n', "placeholder.lua"
        )
        self.assertEqual({"empty-asset-id", "zero-asset-id"}, {item["code"] for item in result["warnings"]})

    def test_dynamic_id_is_outside_static_scanner_scope(self):
        result = CHECKER.analyze_text('sound.SoundId = "rbxassetid://" .. id\n', "dynamic.lua")
        self.assertEqual([], result["references"])
        self.assertEqual([], result["warnings"])

    def codes(self, source, bucket="warnings"):
        return [item["code"] for item in CHECKER.analyze_text(source)[bucket]]

    def ids(self, source):
        return [item["asset_id"] for item in CHECKER.analyze_text(source)["references"]]

    def test_comments_are_ignored(self):
        source = """-- a.SoundId = "rbxassetid://"
--[[ a.SoundId = "123"
b.SoundId = "rbxassetid://5" ]]
--[==[ ]] c.AnimationId = 9 ]==]
s.SoundId = "rbxassetid://77" -- was "rbxassetid://66"
"""
        result = CHECKER.analyze_text(source)
        self.assertEqual([("77", 5)], [(r["asset_id"], r["line"]) for r in result["references"]])
        self.assertEqual(([], []), (result["warnings"], result["unresolved"]))

    def test_comment_marker_inside_string_is_not_a_comment(self):
        self.assertEqual(["8"], self.ids('local t = "a -- b"; s.SoundId = "rbxassetid://8"'))
        self.assertEqual(["8"], self.ids("local t = 'it\\'s --[['; s.SoundId = 'rbxassetid://8'"))

    def test_long_strings(self):
        self.assertEqual(["55"], self.ids("s.SoundId = [[rbxassetid://55]]"))
        self.assertEqual(["56"], self.ids("s.SoundId = [==[rbxassetid://56]==]"))
        self.assertEqual([], self.codes('local doc = [[\ns.SoundId = "123"\n]]'))

    def test_concatenated_literal_is_resolved(self):
        self.assertEqual(["123"], self.ids('s.SoundId = "rbxassetid://" .. 123'))
        self.assertEqual(["124"], self.ids('s.SoundId = "rbxassetid://" .. "124"'))
        self.assertEqual([], self.ids('s.SoundId = "rbxassetid://" .. 1 .. x'))

    def test_runtime_ids_are_leads_not_warnings(self):
        for source in (
            's.SoundId = "rbxassetid://" .. id',
            's.SoundId = "rbxassetid://"\n  .. id',
            's.SoundId = ("rbxassetid://%d"):format(id)',
            's.SoundId = `rbxassetid://{id}`',
        ):
            with self.subTest(source):
                self.assertEqual([], self.codes(source))
                self.assertEqual([], self.ids(source))
                self.assertEqual(["dynamic-id"], self.codes(source, "unresolved"))

    def test_prefix_constant_is_not_an_empty_id(self):
        source = 'local PREFIX = "rbxassetid://"\ns.SoundId = PREFIX .. id'
        self.assertEqual([], self.codes(source))
        self.assertEqual(["prefix-only"], self.codes(source, "unresolved"))

    def test_malformed_uris_warn(self):
        for uri in ("rbxassetid://12a4", "rbxassetid:// 123", "rbxassetid://YOUR_ID", "rbxasset://123",
                    "rbxassetid:/123", "rbxassetid//123", "rbxassetid://{id}"):
            with self.subTest(uri):
                source = 's.SoundId = "%s"' % uri
                self.assertEqual(["malformed-asset-id"], self.codes(source))
                self.assertEqual([], self.ids(source))

    def test_other_documented_uri_schemes_do_not_warn(self):
        for uri in ("rbxasset://textures/face.png", "rbxgameasset://Images/MyImage",
                    "rbxthumb://type=Asset&id=1&w=150&h=150"):
            with self.subTest(uri):
                self.assertEqual([], self.codes('s.Image = "%s"' % uri))

    def test_web_links(self):
        self.assertEqual(["99"], self.ids('s.SoundId = "http://www.roblox.com/asset/?id=99"'))
        self.assertEqual(["web-page-link"], self.codes('s.SoundId = "https://create.roblox.com/store/asset/99/Boom"'))

    def test_numeric_assignment_forms(self):
        for source in ("a.AnimationId = 123", 'a["AnimationId"] = 123', 'a.SoundId =\n  "777"'):
            with self.subTest(source):
                self.assertEqual(["missing-rbxassetid-prefix"], self.codes(source))
        self.assertEqual(["zero-asset-id"], self.codes("a.AnimationId = 0"))

    def test_numbers_that_are_not_asset_assignments(self):
        for source in ("local hasAsset = 5", "local BigImage = 3", 'if s.SoundId == "123" then end',
                       "a.AnimationId = 123 + x", "local soundId = 5", "a.AnimationId = 123 .. y"):
            with self.subTest(source):
                self.assertEqual([], self.codes(source))
                self.assertEqual([], self.codes(source, "unresolved"))

    def test_config_table_number_is_a_lead(self):
        source = 'local Config = { SoundId = 123, ["AnimationId"] = 4 }'
        self.assertEqual([], self.codes(source))
        self.assertEqual(["bare-number", "bare-number"], self.codes(source, "unresolved"))

    def test_usage_inferred_for_conditional_and_multiline(self):
        source = 's.SoundId = if loud then "rbxassetid://1" else "rbxassetid://2"\na.AnimationId =\n "rbxassetid://3"'
        usage = [r["usage"] for r in CHECKER.analyze_text(source)["references"]]
        self.assertEqual(["audio (SoundId)"] * 2 + ["animation (AnimationId)"], usage)

    def test_project_under_folder_named_build_is_scanned(self):
        with tempfile.TemporaryDirectory() as root:
            project = Path(root) / "build" / "src"
            (project / "node_modules").mkdir(parents=True)
            (project / "a.luau").write_text('\ufefflocal x = "rbxassetid://1"', encoding="utf-8")
            (project / "node_modules" / "b.lua").write_text("", encoding="utf-8")
            self.assertEqual(["a.luau"], [p.name for p in CHECKER.iter_source_files([project])])

    def test_hidden_folders_are_skipped_unless_named(self):
        with tempfile.TemporaryDirectory() as root:
            skill = Path(root) / ".claude" / "skills"
            skill.mkdir(parents=True)
            (skill / "fixture.lua").write_text("", encoding="utf-8")
            (Path(root) / "a.luau").write_text("", encoding="utf-8")
            self.assertEqual(["a.luau"], [p.name for p in CHECKER.iter_source_files([Path(root)])])
            self.assertEqual(["fixture.lua"], [p.name for p in CHECKER.iter_source_files([skill])])

    def test_missing_path_is_an_error_even_with_valid_paths(self):
        process = subprocess.run(
            [sys.executable, str(SCRIPT), str(PACKAGE / "tests" / "fixtures"), "no-such-folder"],
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(2, process.returncode)
        self.assertIn("no-such-folder", process.stdout)

    def test_cli_json_and_fail_on_warning(self):
        process = subprocess.run(
            [sys.executable, str(SCRIPT), "--json", "--fail-on-warning", str(PACKAGE / "tests" / "fixtures")],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(1, process.returncode, process.stderr)
        payload = json.loads(process.stdout)
        self.assertEqual(2, payload["files_scanned"])
        self.assertEqual(1, len(payload["warnings"]))
        self.assertEqual("missing-rbxassetid-prefix", payload["warnings"][0]["code"])


if __name__ == "__main__":
    unittest.main()
