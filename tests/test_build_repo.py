from __future__ import annotations

import bz2
import gzip
import hashlib
import io
import json
import lzma
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_repo  # noqa: E402


def write_ipa(
    path: Path,
    *,
    bundle: str = "com.example.demo",
    version: str = "1.0",
    build: str = "1",
    name: str = "Demo App",
    privacy: dict[str, str] | None = None,
    entitlements: bool = False,
    icon: bytes | None = None,
    description: str | None = None,
) -> None:
    app_dir = "Payload/Demo.app"
    info: dict[str, object] = {
        "CFBundleIdentifier": bundle,
        "CFBundleShortVersionString": version,
        "CFBundleVersion": build,
        "CFBundleDisplayName": name,
        "CFBundleName": name,
        "CFBundleIconFiles": ["AppIcon60x60"],
        "MinimumOSVersion": "15.0",
    }
    if privacy:
        info.update(privacy)
    if description:
        info["CFBundleGetInfoString"] = description
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            f"{app_dir}/Info.plist", plistlib.dumps(info, fmt=plistlib.FMT_BINARY)
        )
        if icon is not None:
            archive.writestr(
                f"{app_dir}/AppIcon60x60@2x.png",
                icon,
            )
        if entitlements:
            profile = plistlib.dumps(
                {
                    "Entitlements": {
                        "application-identifier": "TEAMID.com.example.demo",
                        "com.apple.developer.team-identifier": "TEAMID",
                        "get-task-allow": True,
                        "aps-environment": "development",
                        "com.apple.security.application-groups": ["group.example.demo"],
                    }
                }
            )
            archive.writestr(
                f"{app_dir}/embedded.mobileprovision",
                b"fake CMS header\n" + profile + b"\nfake CMS trailer",
            )


def write_deb(path: Path, package: str, version: str, name: str | None = None) -> None:
    build_root = path.parent / (".deb-root-" + package)
    if build_root.exists():
        shutil.rmtree(build_root)
    debian = build_root / "DEBIAN"
    payload = build_root / "var/jb/usr/local/share/nerdworld-test"
    debian.mkdir(parents=True)
    payload.mkdir(parents=True)
    (payload / "hello.txt").write_text("hello from a synthetic package\n", encoding="utf-8")
    control = {
        "Package": package,
        "Name": name or package.title(),
        "Version": version,
        "Architecture": "iphoneos-arm64",
        "Author": "NerdWorld tests",
        "Maintainer": "NerdWorld <test@example.invalid>",
        "Section": "Tweaks",
        "Description": f"{name or package} test package\n A longer description for the generated package.",
    }
    (debian / "control").write_text(build_repo.format_control(control), encoding="utf-8")
    result = subprocess.run(
        ["dpkg-deb", "--root-owner-group", "--build", str(build_root), str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    shutil.rmtree(build_root)
    if result.returncode != 0:
        raise AssertionError(f"test deb build failed: {result.stderr}")


def fake_dylib(path: Path) -> None:
    # A minimal Mach-O magic is enough for the generator's format check.
    path.write_bytes(b"\xcf\xfa\xed\xfe" + b"\x00" * 60)


class NerdWorldBuildTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "project"
        self.output = self.base / "site"
        shutil.copytree(ROOT / "web", self.root / "web")
        shutil.copytree(ROOT / "assets", self.root / "assets")
        shutil.copyfile(ROOT / "repo.json", self.root / "repo.json")
        for name in ("ipas", "debs", "dylibs"):
            (self.root / name).mkdir(parents=True)
        self.base_url = "https://example.test/NerdWorld"
        if not shutil.which("dpkg-deb"):
            self.skipTest("dpkg-deb is required for these tests")

    def build(self):
        return build_repo.build_repository(self.root, self.output, self.base_url)

    def load(self, name: str):
        return json.loads((self.output / name).read_text(encoding="utf-8"))

    def test_empty_repo_is_valid(self):
        result = self.build()
        self.assertEqual((result["apps"], result["packages"], result["dylibs"]), (0, 0, 0))
        self.assertTrue((self.output / "index.html").is_file())
        self.assertTrue((self.output / ".nojekyll").is_file())
        self.assertEqual(
            (self.output / "CydiaIcon.png").read_bytes(),
            (self.root / "assets/icon.png").read_bytes(),
        )
        self.assertEqual((self.output / "Packages").read_bytes(), b"")
        self.assertEqual(json.loads((self.output / "apps.json").read_text())["apps"], [])
        self.assertEqual(json.loads((self.output / "tweaks.json").read_text())["tweaks"], [])
        site = self.load("site-info.json")
        self.assertEqual(site["baseUrl"], self.base_url)
        self.assertEqual(site["sources"]["apps"], self.base_url + "/apps.json")
        self.assertEqual(site["sources"]["apt"], self.base_url + "/")
        release = (self.output / "Release").read_text()
        self.assertIn("Architectures: iphoneos-arm64 iphoneos-arm", release)
        self.assertIn("MD5Sum:", release)
        self.assertEqual(gzip.decompress((self.output / "Packages.gz").read_bytes()), b"")
        self.assertEqual(bz2.decompress((self.output / "Packages.bz2").read_bytes()), b"")
        self.assertEqual(lzma.decompress((self.output / "Packages.xz").read_bytes()), b"")

    def test_ipa_versions_are_grouped_and_exports_are_generated(self):
        icon = b"\x89PNG\r\n\x1a\n" + b"demo-icon"
        write_ipa(
            self.root / "ipas/Demo 1.0.ipa",
            version="1.0",
            build="10",
            privacy={"NSCameraUsageDescription": "Camera is used for the demo."},
            icon=icon,
        )
        write_ipa(
            self.root / "ipas/Demo 1.1.ipa",
            version="1.1",
            build="11",
            privacy={"NSPhotoLibraryUsageDescription": "Photos are used for the demo."},
            entitlements=True,
            icon=icon + b"v2",
        )
        result = self.build()
        self.assertEqual(result["apps"], 1)
        source = self.load("apps.json")
        self.assertEqual(len(source["apps"]), 1)
        app = source["apps"][0]
        self.assertEqual(app["bundleIdentifier"], "com.example.demo")
        self.assertEqual([v["version"] for v in app["versions"]], ["1.1", "1.0"])
        self.assertEqual([v["buildVersion"] for v in app["versions"]], ["11", "10"])
        self.assertNotEqual(
            app["versions"][0]["downloadURL"], app["versions"][1]["downloadURL"]
        )
        for version in app["versions"]:
            relative = version["downloadURL"].split(self.base_url + "/", 1)[1]
            self.assertTrue((self.output / relative).is_file())
        self.assertEqual(
            app["appPermissions"]["privacy"],
            {"NSPhotoLibraryUsageDescription": "Photos are used for the demo."},
        )
        self.assertEqual(
            app["appPermissions"]["entitlements"],
            ["aps-environment", "com.apple.security.application-groups"],
        )
        icon_path = self.output / app["iconURL"].split(self.base_url + "/", 1)[1]
        self.assertTrue(icon_path.is_file())
        self.assertEqual(icon_path.read_bytes(), icon + b"v2")

        esign = self.load("esign.json")
        self.assertEqual(esign["apps"][0]["version"], "1.1")
        self.assertIn("versionDate", esign["apps"][0])
        self.assertEqual(len(esign["apps"]), 1)
        self.assertEqual(self.load("feather.json")["apps"][0]["version"], "1.1")
        self.assertEqual(len(self.load("scarlet.json")["Tweaked"]), 1)
        self.assertEqual(len(self.load("gbox.json")["appRepositories"]), 1)
        self.assertEqual(source["featuredApps"], ["com.example.demo"])

    def test_ipa_sidecar_overrides_pretty_metadata(self):
        write_ipa(self.root / "ipas/Plain.ipa")
        (self.root / "ipas/Plain.json").write_text(
            json.dumps(
                {
                    "name": "Pretty Name",
                    "developerName": "Example Dev",
                    "subtitle": "Tiny subtitle",
                    "localizedDescription": "A custom description.",
                    "category": "utilities",
                    "tintColor": "#112233",
                }
            ),
            encoding="utf-8",
        )
        self.build()
        app = self.load("apps.json")["apps"][0]
        self.assertEqual(app["name"], "Pretty Name")
        self.assertEqual(app["developerName"], "Example Dev")
        self.assertEqual(app["subtitle"], "Tiny subtitle")
        self.assertEqual(app["localizedDescription"], "A custom description.")
        self.assertEqual(app["category"], "utilities")
        self.assertEqual(app["tintColor"], "#112233")
        self.assertEqual(self.load("esign.json")["apps"][0]["name"], "Pretty Name")

    def test_manual_deb_gets_apt_metadata_and_checksums(self):
        source = self.root / "debs/TestTweak_1.2.3_iphoneos-arm64.deb"
        write_deb(source, "com.example.testtweak", "1.2.3", "Test Tweak")
        result = self.build()
        self.assertEqual(result["packages"], 1)
        packages = (self.output / "Packages").read_text(encoding="utf-8")
        self.assertIn("Package: com.example.testtweak\n", packages)
        self.assertIn("Version: 1.2.3\n", packages)
        self.assertIn("Filename: pool/main/", packages)
        self.assertIn("SHA256: ", packages)
        record = self.load("packages.json")["packages"][0]
        deb_file = self.output / record["downloadURL"].split(self.base_url + "/", 1)[1]
        self.assertTrue(deb_file.is_file())
        self.assertEqual(hashlib.sha256(deb_file.read_bytes()).hexdigest(), record["sha256"])
        self.assertEqual(record["description"], "Test Tweak test package")
        for name in ("Packages.gz", "Packages.bz2", "Packages.xz"):
            compressed = (self.output / name).read_bytes()
            if name.endswith(".gz"):
                plain = gzip.decompress(compressed)
            elif name.endswith(".bz2"):
                plain = bz2.decompress(compressed)
            else:
                plain = lzma.decompress(compressed)
            self.assertEqual(plain, (self.output / "Packages").read_bytes())
            digest = hashlib.sha256(compressed).hexdigest()
            self.assertIn(f" {digest} {len(compressed)} {name}", (self.output / "Release").read_text())

    def test_deb_sidecar_adds_icon_to_apt_and_package_listing(self):
        source = self.root / "debs/TestTweak_1.2.3_iphoneos-arm64.deb"
        write_deb(source, "com.example.testtweak", "1.2.3", "Test Tweak")
        source.with_suffix(".json").write_text(
            json.dumps({"icon": "assets/nettools.png"}), encoding="utf-8"
        )
        self.build()
        icon_url = self.base_url + "/assets/nettools.png"
        packages = (self.output / "Packages").read_text(encoding="utf-8")
        self.assertIn("Icon: " + icon_url + "\n", packages)
        record = self.load("packages.json")["packages"][0]
        self.assertEqual(record["iconURL"], icon_url)
        self.assertTrue((self.output / "assets/nettools.png").is_file())

    def test_dylib_sidecar_metadata_builds_installable_rootless_deb(self):
        source = self.root / "dylibs/My Tweak.dylib"
        fake_dylib(source)
        (self.root / "dylibs/My Tweak.json").write_text(
            json.dumps(
                {
                    "package": "com.example.mytweak",
                    "name": "My Tweak",
                    "version": "2.0.0",
                    "author": "Example Dev",
                    "description": "A test tweak.",
                    "bundles": ["com.apple.springboard"],
                    "executables": ["SpringBoard"],
                }
            ),
            encoding="utf-8",
        )
        result = self.build()
        self.assertEqual((result["packages"], result["dylibs"]), (1, 1))
        tweak = self.load("tweaks.json")["tweaks"][0]
        self.assertTrue(tweak["hasFilter"])
        self.assertIsNotNone(tweak["packageURL"])
        raw_file = self.output / tweak["downloadURL"].split(self.base_url + "/", 1)[1]
        self.assertEqual(raw_file.read_bytes(), source.read_bytes())
        deb_file = self.output / tweak["packageURL"].split(self.base_url + "/", 1)[1]
        self.assertTrue(deb_file.is_file())
        fields = build_repo.read_deb_control(deb_file)
        self.assertEqual(fields["Package"], "com.example.mytweak")
        self.assertEqual(fields["Version"], "2.0.0")
        self.assertEqual(fields["Architecture"], "iphoneos-arm64")
        self.assertEqual(fields["Author"], "Example Dev")
        self.assertIn("ellekit", fields["Depends"])
        extracted = self.base / "extracted-deb"
        subprocess.run(["dpkg-deb", "-x", str(deb_file), str(extracted)], check=True)
        libraries = extracted / "var/jb/Library/MobileSubstrate/DynamicLibraries"
        self.assertEqual((libraries / "My-Tweak.dylib").read_bytes(), source.read_bytes())
        filter_data = plistlib.loads((libraries / "My-Tweak.plist").read_bytes())
        self.assertEqual(
            filter_data,
            {
                "Filter": {
                    "Bundles": ["com.apple.springboard"],
                    "Executables": ["SpringBoard"],
                }
            },
        )
        packages_text = (self.output / "Packages").read_text()
        self.assertIn("Package: com.example.mytweak\n", packages_text)
        self.assertIn("Version: 2.0.0\n", packages_text)

    def test_dylib_plist_is_used_and_unfiltered_dylib_stays_raw_only(self):
        filtered = self.root / "dylibs/Filtered.dylib"
        fake_dylib(filtered)
        original_plist = plistlib.dumps(
            {"Filter": {"Bundles": ["com.apple.Preferences"]}},
            fmt=plistlib.FMT_BINARY,
        )
        (self.root / "dylibs/Filtered.plist").write_bytes(original_plist)
        raw_only = self.root / "dylibs/Raw Only.dylib"
        raw_only.write_bytes(b"\xcf\xfa\xed\xfe" + b"\x01" * 60)
        result = self.build()
        self.assertEqual((result["packages"], result["dylibs"]), (1, 2))
        items = {item["name"]: item for item in self.load("tweaks.json")["tweaks"]}
        self.assertTrue(items["Filtered"]["hasFilter"])
        self.assertIsNotNone(items["Filtered"]["packageURL"])
        self.assertEqual(items["Filtered"]["package"], "com.nerdworld.tweak.filtered")
        self.assertFalse(items["Raw Only"]["hasFilter"])
        self.assertIsNone(items["Raw Only"]["packageURL"])
        deb_file = self.output / items["Filtered"]["packageURL"].split(self.base_url + "/", 1)[1]
        extracted = self.base / "extracted-filtered"
        subprocess.run(["dpkg-deb", "-x", str(deb_file), str(extracted)], check=True)
        plist_path = (
            extracted
            / "var/jb/Library/MobileSubstrate/DynamicLibraries/Filtered.plist"
        )
        self.assertEqual(plist_path.read_bytes(), original_plist)
        self.assertEqual(
            len(self.load("packages.json")["packages"]),
            1,
        )

    def test_conflicting_ipa_versions_fail(self):
        write_ipa(self.root / "ipas/One.ipa", version="1.0", build="1")
        write_ipa(
            self.root / "ipas/Two.ipa",
            version="1.0",
            build="1",
            name="Different bytes",
        )
        with self.assertRaisesRegex(build_repo.BuildError, "both claim"):
            self.build()

    def test_bad_ipa_fails_with_clear_error(self):
        (self.root / "ipas/Bad.ipa").write_bytes(b"this is not a zip")
        with self.assertRaisesRegex(build_repo.BuildError, "not a valid IPA/ZIP"):
            self.build()


if __name__ == "__main__":
    unittest.main()
