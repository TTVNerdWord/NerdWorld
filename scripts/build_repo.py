#!/usr/bin/env python3
"""Build the static NerdWorld repository from the files in ipas/, debs/, and dylibs/.

Only the Python standard library and dpkg-deb are required.
"""

from __future__ import annotations

import argparse
import bz2
import gzip
import hashlib
import json
import lzma
import math
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote


ALLOWED_CATEGORIES = {
    "developer",
    "entertainment",
    "games",
    "lifestyle",
    "other",
    "photo-video",
    "social",
    "utilities",
}
MACHO_MAGICS = {
    b"\xcf\xfa\xed\xfe",
    b"\xfe\xed\xfa\xcf",
    b"\xce\xfa\xed\xfe",
    b"\xfe\xed\xfa\xce",
    b"\xca\xfe\xba\xbe",
    b"\xbe\xba\xfe\xca",
}


class BuildError(Exception):
    """An error that should be shown to the person running the build."""


def info(message: str) -> None:
    print(f"[nerdworld] {message}")


def warning(message: str) -> None:
    print(f"[nerdworld] WARNING: {message}", file=sys.stderr)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_file(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_digests(path: Path) -> dict[str, str]:
    return {
        "md5": hash_file(path, "md5"),
        "sha1": hash_file(path, "sha1"),
        "sha256": hash_file(path, "sha256"),
        "sha512": hash_file(path, "sha512"),
    }


def natural_key(value: str) -> tuple[tuple[int, Any], ...]:
    parts: list[tuple[int, Any]] = []
    for token in re.findall(r"\d+|[A-Za-z]+|[^A-Za-z0-9]+", value or ""):
        if token.isdigit():
            parts.append((0, int(token)))
        elif token.isalpha():
            parts.append((1, token.lower()))
        else:
            parts.append((2, token))
    return tuple(parts)


def url_for(base_url: str, relative_path: str) -> str:
    return base_url.rstrip("/") + "/" + quote(relative_path.lstrip("/"), safe="/")


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def read_json_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BuildError(f"Could not read {label} ({path}): {exc}") from exc
    if not isinstance(value, dict):
        raise BuildError(f"{label} ({path}) must contain a JSON object.")
    return value


def optional_sidecar(path: Path) -> dict[str, Any]:
    sidecar = path.with_suffix(".json")
    if not sidecar.exists():
        return {}
    return read_json_object(sidecar, "metadata sidecar")


def _string_list(value: Any, label: str) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if value is None:
        return []
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise BuildError(f"{label} must be a list of non-empty strings.")
    return [item.strip() for item in value]


def _safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._+-]+", "-", value).strip(".-")
    return cleaned or "item"


def _asset_bytes(root: Path, relative: str, label: str) -> bytes:
    path = (root / relative).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as exc:
        raise BuildError(f"{label} must stay inside the repository.") from exc
    if not path.is_file():
        raise BuildError(f"{label} was not found: {relative}")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise BuildError(f"Could not read {label} ({relative}): {exc}") from exc


def resolve_base_url(root: Path, config: dict[str, Any], override: str | None) -> str:
    value = override or os.environ.get("NERDWORLD_BASE_URL") or config.get("baseUrl")
    if not value and os.environ.get("GITHUB_REPOSITORY"):
        owner, repo = os.environ["GITHUB_REPOSITORY"].split("/", 1)
        if repo.lower() == f"{owner.lower()}.github.io":
            value = f"https://{owner.lower()}.github.io"
        else:
            value = f"https://{owner.lower()}.github.io/{repo}"
    if not value:
        raise BuildError("No base URL. Add baseUrl to repo.json or pass --base-url.")
    return str(value).rstrip("/")


def load_config(root: Path, base_url_override: str | None = None) -> dict[str, Any]:
    config_path = root / "repo.json"
    if not config_path.is_file():
        raise BuildError(f"repo.json was not found in {root}")
    config = read_json_object(config_path, "repo.json")
    for key in ("name", "identifier", "author", "maintainer"):
        if not isinstance(config.get(key), str) or not config[key].strip():
            raise BuildError(f"repo.json is missing a non-empty {key!r} value.")
    config["baseUrl"] = resolve_base_url(root, config, base_url_override)
    for asset_key in ("icon", "header"):
        if config.get(asset_key):
            _asset_bytes(root, str(config[asset_key]), asset_key)
    return config


def clean_output(output: Path, root: Path) -> None:
    output = output.resolve()
    root = root.resolve()
    if output == root or output in root.parents:
        raise BuildError("Refusing to use the project root or one of its parents as output.")
    if output.parent == root and output.name in {
        "ipas",
        "debs",
        "dylibs",
        "scripts",
        "web",
        "assets",
        ".git",
        ".github",
    }:
        raise BuildError(f"Refusing to overwrite the source directory {output.name}.")
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)


def copy_static(root: Path, output: Path) -> None:
    web_dir = root / "web"
    if not web_dir.is_dir():
        raise BuildError("The web/ directory is missing.")
    for path in sorted(web_dir.iterdir()):
        if path.is_file():
            shutil.copy2(path, output / path.name)
    assets_dir = root / "assets"
    if assets_dir.is_dir():
        shutil.copytree(assets_dir, output / "assets", dirs_exist_ok=True)
    (output / ".nojekyll").write_text("", encoding="utf-8")


def source_date(root: Path, path: Path) -> str:
    relative = path.relative_to(root).as_posix()
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "log", "-1", "--format=%cs", "--", relative],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip().splitlines()[0]
    except FileNotFoundError:
        pass
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime(
        "%Y-%m-%d"
    )


def _list_value(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value if isinstance(item, (str, int, float))]
    return []


def _pick_ipa_icon(
    archive: zipfile.ZipFile, info_plist: dict[str, Any], app_dir: str
) -> bytes | None:
    candidates: list[str] = []
    for key in ("CFBundleIcons", "CFBundleIcons~ipad"):
        icons = info_plist.get(key)
        if not isinstance(icons, dict):
            continue
        primary = icons.get("CFBundlePrimaryIcon")
        if isinstance(primary, dict):
            candidates.extend(_list_value(primary.get("CFBundleIconFiles")))
    candidates.extend(_list_value(info_plist.get("CFBundleIconFiles")))
    icon_name = info_plist.get("CFBundleIconName")
    if isinstance(icon_name, str):
        candidates.append(icon_name)
    candidates = [item for item in dict.fromkeys(candidates) if item.strip()]

    prefix = app_dir + "/"
    candidates_by_score: list[tuple[int, int, str]] = []
    for item in archive.infolist():
        if item.is_dir() or not item.filename.startswith(prefix):
            continue
        rest = item.filename[len(prefix) :]
        if "/" in rest or not rest.lower().endswith((".png", ".jpg", ".jpeg")):
            continue
        base = rest.rsplit(".", 1)[0]
        scale_match = re.search(r"@(\d+)x", rest, re.IGNORECASE)
        scale = int(scale_match.group(1)) * 10 if scale_match else 0
        score = 0
        for candidate in candidates:
            if rest.startswith(candidate) or base == candidate:
                score = max(score, 100 + scale)
        if score == 0 and re.search(
            r"(?i)(?:^|[-_])(appicon|icon)", base
        ):
            score = 10 + scale
        if score:
            candidates_by_score.append((score, item.file_size, item.filename))
    if not candidates_by_score:
        return None
    _, _, best_name = max(candidates_by_score)
    try:
        return archive.read(best_name)
    except (OSError, RuntimeError, zipfile.BadZipFile):
        return None


def _extract_entitlements(archive: zipfile.ZipFile, app_dir: str) -> list[str]:
    profile_name = app_dir + "/embedded.mobileprovision"
    try:
        data = archive.read(profile_name)
    except (KeyError, OSError, RuntimeError, zipfile.BadZipFile):
        return []
    start = data.find(b"<?xml")
    end = data.find(b"</plist>", start + 1 if start >= 0 else 0)
    if start < 0 or end < 0:
        return []
    try:
        profile = plistlib.loads(data[start : end + len(b"</plist>")])
    except Exception:
        return []
    entitlements = profile.get("Entitlements") if isinstance(profile, dict) else None
    if not isinstance(entitlements, dict):
        return []
    ignored = {
        "application-identifier",
        "com.apple.developer.team-identifier",
        "get-task-allow",
    }
    return sorted(
        str(key)
        for key in entitlements
        if isinstance(key, str) and key not in ignored
    )


def read_ipa(root: Path, path: Path, config: dict[str, Any]) -> dict[str, Any]:
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise BuildError(f"{path.name} is not a valid IPA/ZIP archive: {exc}") from exc
    with archive:
        info_names = sorted(
            name
            for name in archive.namelist()
            if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", name)
        )
        if not info_names:
            raise BuildError(
                f"{path.name} has no Payload/<App>.app/Info.plist. Is it a real IPA?"
            )
        info_name = info_names[0]
        app_dir = info_name.rsplit("/", 1)[0]
        try:
            info_plist = plistlib.loads(archive.read(info_name))
        except Exception as exc:
            raise BuildError(f"Could not read Info.plist in {path.name}: {exc}") from exc
        if not isinstance(info_plist, dict):
            raise BuildError(f"Info.plist in {path.name} is not a dictionary.")
        bundle_id = info_plist.get("CFBundleIdentifier")
        if not isinstance(bundle_id, str) or not bundle_id.strip():
            raise BuildError(f"{path.name} is missing CFBundleIdentifier.")
        bundle_id = bundle_id.strip()
        version = str(
            info_plist.get("CFBundleShortVersionString")
            or info_plist.get("CFBundleVersion")
            or ""
        ).strip()
        build_version = str(info_plist.get("CFBundleVersion") or version).strip()
        if not version:
            raise BuildError(
                f"{path.name} has no CFBundleShortVersionString or CFBundleVersion."
            )
        app_folder_name = app_dir.rsplit("/", 1)[-1]
        if app_folder_name.lower().endswith(".app"):
            app_folder_name = app_folder_name[:-4]
        display_name = str(
            info_plist.get("CFBundleDisplayName")
            or info_plist.get("CFBundleName")
            or app_folder_name
        ).strip()
        min_os = info_plist.get("MinimumOSVersion")
        minimum_os = str(min_os).strip() if min_os else ""
        privacy = {
            str(key): str(value)
            for key, value in info_plist.items()
            if isinstance(key, str)
            and key.endswith("UsageDescription")
            and isinstance(value, str)
            and value.strip()
        }
        entitlements = _extract_entitlements(archive, app_dir)
        icon_bytes = _pick_ipa_icon(archive, info_plist, app_dir)

    meta = optional_sidecar(path)
    name = str(meta.get("name") or display_name).strip()
    developer = str(
        meta.get("developerName")
        or config.get("developerName")
        or config.get("author")
        or "NerdWord"
    ).strip()
    description = str(
        meta.get("localizedDescription")
        or meta.get("description")
        or (
            f"{name} is an iOS app distributed through {config['name']}. "
            f"This is version {version} (build {build_version})."
        )
    ).strip()
    subtitle = str(meta.get("subtitle") or "").strip()
    category = str(meta.get("category") or "").strip().lower()
    if category and category not in ALLOWED_CATEGORIES:
        warning(
            f"{path.name}: category {category!r} is not supported by AltStore; ignoring it."
        )
        category = ""
    tint = str(meta.get("tintColor") or "").strip()
    if tint and not re.fullmatch(r"#?[0-9a-fA-F]{6}", tint):
        warning(f"{path.name}: tintColor {tint!r} is not a hex color; ignoring it.")
        tint = ""
    if meta.get("icon"):
        icon_bytes = _asset_bytes(root, str(meta["icon"]), f"icon for {path.name}")
    if isinstance(meta.get("privacy"), dict):
        privacy = {
            str(key): str(value)
            for key, value in meta["privacy"].items()
            if isinstance(value, str)
        }
    if isinstance(meta.get("entitlements"), list):
        entitlements = sorted(
            str(item) for item in meta["entitlements"] if isinstance(item, str)
        )

    return {
        "source": path.name,
        "name": name,
        "bundleIdentifier": bundle_id,
        "version": version,
        "buildVersion": build_version,
        "displayVersion": version,
        "developerName": developer,
        "description": description,
        "subtitle": subtitle,
        "category": category,
        "tintColor": tint,
        "minOSVersion": minimum_os,
        "privacy": privacy,
        "entitlements": entitlements,
        "iconBytes": icon_bytes,
        "size": path.stat().st_size,
        "sha256": hash_file(path, "sha256"),
        "date": source_date(root, path),
    }


def build_app_catalog(
    root: Path, output: Path, config: dict[str, Any]
) -> list[dict[str, Any]]:
    base = config["baseUrl"]
    ipa_dir = root / "ipas"
    ipa_dir.mkdir(exist_ok=True)
    ipa_output = output / "ipas"
    ipa_output.mkdir(exist_ok=True)
    icon_output = output / "icons"
    icon_output.mkdir(exist_ok=True)

    records: list[dict[str, Any]] = []
    for path in sorted(ipa_dir.iterdir(), key=lambda item: item.name.casefold()):
        if not path.is_file() or path.suffix.lower() != ".ipa" or path.name.startswith("."):
            continue
        record = read_ipa(root, path, config)
        output_name = f"{_safe_name(path.stem)}-{record['sha256'][:8]}.ipa"
        shutil.copyfile(path, ipa_output / output_name)
        record["relativeURL"] = f"ipas/{output_name}"
        record["downloadURL"] = url_for(base, record["relativeURL"])
        if record["iconBytes"]:
            icon_name = f"{record['sha256'][:16]}-{sha256_bytes(record['iconBytes'])[:16]}.png"
            (icon_output / icon_name).write_bytes(record["iconBytes"])
            record["iconURL"] = url_for(base, f"icons/{icon_name}")
        else:
            record["iconURL"] = url_for(base, config.get("icon", "assets/icon.png"))
        records.append(record)
        info(f"IPA: {record['name']} {record['version']} ({record['bundleIdentifier']})")

    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        grouped.setdefault(record["bundleIdentifier"], []).append(record)

    apps: list[dict[str, Any]] = []
    for bundle_id, versions in grouped.items():
        versions.sort(
            key=lambda item: (
                natural_key(item["version"]),
                natural_key(item["buildVersion"]),
                item["date"],
                item["source"],
            ),
            reverse=True,
        )
        seen: dict[tuple[str, str], dict[str, Any]] = {}
        unique_versions: list[dict[str, Any]] = []
        for version in versions:
            key = (version["version"], version["buildVersion"])
            if key in seen:
                if seen[key]["sha256"] == version["sha256"]:
                    warning(
                        f"{version['source']} duplicates {seen[key]['source']}; ignoring the duplicate."
                    )
                    continue
                raise BuildError(
                    f"{version['source']} and {seen[key]['source']} both claim "
                    f"{bundle_id} {version['version']} ({version['buildVersion']}) "
                    "with different contents. Give one a different version."
                )
            seen[key] = version
            unique_versions.append(version)

        latest = unique_versions[0]
        versions_json: list[dict[str, Any]] = []
        for record in unique_versions:
            version_json: dict[str, Any] = {
                "version": record["version"],
                "buildVersion": record["buildVersion"],
                "date": record["date"],
                "localizedDescription": record["description"],
                "downloadURL": record["downloadURL"],
                "size": record["size"],
            }
            if record["minOSVersion"]:
                version_json["minOSVersion"] = record["minOSVersion"]
            versions_json.append(version_json)

        app: dict[str, Any] = {
            "name": latest["name"],
            "bundleIdentifier": bundle_id,
            "developerName": latest["developerName"],
            "localizedDescription": latest["description"],
            "iconURL": latest["iconURL"],
            "versions": versions_json,
            "appPermissions": {
                "entitlements": latest["entitlements"],
                "privacy": latest["privacy"],
            },
        }
        if latest["subtitle"]:
            app["subtitle"] = latest["subtitle"]
        if latest["category"]:
            app["category"] = latest["category"]
        if latest["tintColor"]:
            app["tintColor"] = latest["tintColor"]
        apps.append(app)

    apps.sort(key=lambda app: (app["name"].casefold(), app["bundleIdentifier"].casefold()))
    return apps


def build_app_sources(
    apps: list[dict[str, Any]], config: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    base = config["baseUrl"]
    icon_url = url_for(base, config.get("icon", "assets/icon.png"))
    header_url = (
        url_for(base, config["header"]) if config.get("header") else icon_url
    )
    apps_url = url_for(base, "apps.json")
    esign_url = url_for(base, "esign.json")
    featured = [app["bundleIdentifier"] for app in apps[:5]]
    altstore: dict[str, Any] = {
        "name": config["name"],
        "identifier": config["identifier"],
        "subtitle": config.get("subtitle", ""),
        "description": config.get("description", ""),
        "iconURL": icon_url,
        "headerURL": header_url,
        "website": config.get("website", config["baseUrl"]),
        "tintColor": config.get("tintColor", "#7C5CFF"),
        "nsfw": False,
        "featuredApps": featured,
        "apps": apps,
        "news": [],
    }

    esign_apps: list[dict[str, Any]] = []
    feather_apps: list[dict[str, Any]] = []
    scarlet_apps: list[dict[str, Any]] = []
    gbox_apps: list[dict[str, Any]] = []
    for app in apps:
        latest = app["versions"][0]
        esign_apps.append(
            {
                "name": app["name"],
                "bundleIdentifier": app["bundleIdentifier"],
                "developerName": app["developerName"],
                "localizedDescription": latest["localizedDescription"],
                "downloadURL": latest["downloadURL"],
                "iconURL": app["iconURL"],
                "version": latest["version"],
                "versionDate": latest["date"],
                "size": latest["size"],
            }
        )
        feather_app: dict[str, Any] = {
            "name": app["name"],
            "bundleIdentifier": app["bundleIdentifier"],
            "developerName": app["developerName"],
            "localizedDescription": latest["localizedDescription"],
            "downloadURL": latest["downloadURL"],
            "iconURL": app["iconURL"],
            "version": latest["version"],
            "size": latest["size"],
        }
        if app.get("subtitle"):
            feather_app["subtitle"] = app["subtitle"]
        feather_apps.append(feather_app)
        scarlet_apps.append(
            {
                "name": app["name"],
                "dev": app["developerName"],
                "version": latest["version"],
                "icon": app["iconURL"],
                "down": latest["downloadURL"],
                "description": latest["localizedDescription"],
                "bundleID": app["bundleIdentifier"],
            }
        )
        gbox_apps.append(
            {
                "appType": "SELF_SIGN",
                "appUpdateTime": latest["date"],
                "appName": app["name"],
                "appVersion": latest["version"],
                "appDescription": app["localizedDescription"],
                "appImage": app["iconURL"],
                "appPackage": latest["downloadURL"],
            }
        )

    esign = {
        "name": config["name"],
        "identifier": config["identifier"],
        "sourceURL": esign_url,
        "iconURL": icon_url,
        "author": config["author"],
        "apps": esign_apps,
    }
    feather = {
        "name": config["name"],
        "identifier": config["identifier"],
        "iconURL": icon_url,
        "apps": feather_apps,
    }
    scarlet = {
        "META": {"repoName": config["name"], "repoIcon": icon_url},
        "Tweaked": scarlet_apps,
    }
    gbox = {
        "version": "1.0",
        "sourceName": config["name"],
        "sourceImage": icon_url,
        "sourceDescription": config.get("description", ""),
        "appRepositories": gbox_apps,
    }
    return {
        "apps.json": altstore,
        "esign.json": esign,
        "feather.json": feather,
        "scarlet.json": scarlet,
        "gbox.json": gbox,
    }


def parse_control_text(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    last_key: str | None = None
    for raw_line in text.replace("\r\n", "\n").split("\n"):
        if not raw_line:
            continue
        if raw_line[0] in " \t" and last_key:
            fields[last_key] += "\n" + raw_line[1:]
        elif ":" in raw_line:
            key, value = raw_line.split(":", 1)
            last_key = key.strip()
            fields[last_key] = value.lstrip()
    return fields


def format_control(fields: dict[str, str]) -> str:
    lines: list[str] = []
    for key, value in fields.items():
        parts = str(value).split("\n")
        lines.append(f"{key}: {parts[0]}")
        lines.extend(" " + part for part in parts[1:])
    return "\n".join(lines) + "\n"


def read_deb_control(path: Path) -> dict[str, str]:
    try:
        result = subprocess.run(
            ["dpkg-deb", "-f", str(path)],
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )
    except FileNotFoundError as exc:
        raise BuildError("dpkg-deb is required. Install the dpkg package and retry.") from exc
    if result.returncode != 0:
        raise BuildError(f"Invalid .deb file {path.name}: {result.stderr.strip()}")
    fields = parse_control_text(result.stdout)
    for key in ("Package", "Version", "Architecture", "Description"):
        if not fields.get(key, "").strip():
            raise BuildError(f"{path.name} is missing required control field {key}.")
    return fields


def _macho_header_ok(path: Path) -> bool:
    if path.stat().st_size < 32:
        return False
    with path.open("rb") as handle:
        return handle.read(4) in MACHO_MAGICS


def _dylib_spec(root: Path, path: Path, config: dict[str, Any]) -> dict[str, Any]:
    if not _macho_header_ok(path):
        raise BuildError(
            f"{path.name} does not look like a Mach-O dylib (bad magic or too small)."
        )
    meta = optional_sidecar(path)
    name = str(meta.get("name") or path.stem).strip()
    slug = re.sub(r"[^a-z0-9+.-]+", "-", path.stem.lower()).strip("-.")
    if not slug:
        slug = "tweak"
    package = str(meta.get("package") or f"com.nerdworld.tweak.{slug}").strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", package):
        raise BuildError(f"{path.name}: invalid Debian package name {package!r}.")
    version = str(meta.get("version") or "1.0.0").strip()
    if not re.fullmatch(r"[0-9][A-Za-z0-9.+:~-]*", version):
        raise BuildError(f"{path.name}: invalid version {version!r}.")
    description = str(
        meta.get("description")
        or f"{name}, packaged from a raw dylib by {config['name']}."
    ).strip()
    author = str(meta.get("author") or config["author"]).strip()
    maintainer = str(meta.get("maintainer") or config["maintainer"]).strip()
    depends = str(meta.get("depends") or "mobilesubstrate | ellekit").strip()
    section = str(meta.get("section") or "Tweaks").strip()

    plist_path = path.with_suffix(".plist")
    filter_bytes: bytes | None = None
    if plist_path.is_file():
        try:
            filter_bytes = plist_path.read_bytes()
            filter_data = plistlib.loads(filter_bytes)
        except Exception as exc:
            raise BuildError(f"Invalid filter plist {plist_path.name}: {exc}") from exc
        if not isinstance(filter_data, dict) or not isinstance(
            filter_data.get("Filter"), dict
        ):
            raise BuildError(
                f"{plist_path.name} must be a plist with a Filter dictionary."
            )
    else:
        filter_dict: dict[str, list[str]] = {}
        for plist_key, meta_key in (
            ("Bundles", "bundles"),
            ("Classes", "classes"),
            ("Executables", "executables"),
        ):
            values = _string_list(meta.get(meta_key), f"{path.name}: {meta_key}")
            if values:
                filter_dict[plist_key] = values
        if filter_dict:
            filter_bytes = plistlib.dumps(
                {"Filter": filter_dict}, fmt=plistlib.FMT_XML, sort_keys=False
            )
    return {
        "path": path,
        "name": name,
        "package": package,
        "version": version,
        "description": description,
        "author": author,
        "maintainer": maintainer,
        "depends": depends,
        "section": section,
        "filterBytes": filter_bytes,
        "hasFilter": filter_bytes is not None,
    }


def _build_dylib_deb(
    spec: dict[str, Any], payload_stem: str, build_dir: Path, config: dict[str, Any]
) -> Path:
    root = build_dir / f"root-{payload_stem}"
    libraries = root / "var/jb/Library/MobileSubstrate/DynamicLibraries"
    libraries.mkdir(parents=True)
    debian = root / "DEBIAN"
    debian.mkdir()
    dylib_target = libraries / f"{payload_stem}.dylib"
    shutil.copyfile(spec["path"], dylib_target)
    dylib_target.chmod(0o755)
    installed_files = [dylib_target]
    if spec["filterBytes"] is not None:
        plist_target = libraries / f"{payload_stem}.plist"
        plist_target.write_bytes(spec["filterBytes"])
        plist_target.chmod(0o644)
        installed_files.append(plist_target)
    installed_size = max(
        1, math.ceil(sum(item.stat().st_size for item in installed_files) / 1024)
    )
    fields = {
        "Package": spec["package"],
        "Name": spec["name"],
        "Version": spec["version"],
        "Architecture": "iphoneos-arm64",
        "Author": spec["author"],
        "Maintainer": spec["maintainer"],
        "Section": spec["section"],
        "Depends": spec["depends"],
        "Installed-Size": str(installed_size),
        "Homepage": config.get("website", config["baseUrl"]),
        "Description": spec["description"],
    }
    (debian / "control").write_text(format_control(fields), encoding="utf-8")
    deb_path = build_dir / f"generated-{payload_stem}.deb"
    result = subprocess.run(
        ["dpkg-deb", "--root-owner-group", "--build", str(root), str(deb_path)],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if result.returncode != 0 or not deb_path.is_file():
        raise BuildError(
            f"dpkg-deb could not build a package for {spec['path'].name}: "
            f"{result.stderr.strip() or result.stdout.strip()}"
        )
    return deb_path


def process_dylibs(
    root: Path,
    output: Path,
    config: dict[str, Any],
    temp_dir: Path,
) -> tuple[list[dict[str, Any]], list[tuple[Path, str]]]:
    dylib_dir = root / "dylibs"
    dylib_dir.mkdir(exist_ok=True)
    raw_output = output / "dylibs"
    raw_output.mkdir(exist_ok=True)
    base = config["baseUrl"]
    tweaks: list[dict[str, Any]] = []
    generated: list[tuple[Path, str]] = []
    used_stems: set[str] = set()

    for path in sorted(dylib_dir.iterdir(), key=lambda item: item.name.casefold()):
        if not path.is_file() or path.suffix.lower() != ".dylib" or path.name.startswith("."):
            continue
        spec = _dylib_spec(root, path, config)
        digest = hash_file(path, "sha256")
        output_name = f"{_safe_name(path.stem)}-{digest[:8]}.dylib"
        shutil.copyfile(path, raw_output / output_name)
        payload_stem = _safe_name(path.stem)
        if payload_stem in used_stems:
            payload_stem = f"{payload_stem}-{digest[:8]}"
        used_stems.add(payload_stem)
        item: dict[str, Any] = {
            "name": spec["name"],
            "package": spec["package"],
            "version": spec["version"],
            "description": spec["description"],
            "author": spec["author"],
            "downloadURL": url_for(base, f"dylibs/{output_name}"),
            "size": path.stat().st_size,
            "sha256": digest,
            "date": source_date(root, path),
            "hasFilter": spec["hasFilter"],
            "packageURL": None,
        }
        if spec["hasFilter"]:
            deb_path = _build_dylib_deb(spec, payload_stem, temp_dir, config)
            generated.append((deb_path, "dylib"))
            item["packageURL"] = url_for(
                base,
                f"pool/main/{spec['package']}_{_safe_name(spec['version'])}_iphoneos-arm64.deb",
            )
            info(f"dylib: {path.name} -> {spec['package']} {spec['version']} + .deb")
        else:
            warning(
                f"{path.name} has no matching .plist filter or bundle/executable metadata. "
                "It is published as a raw dylib for LiveContainer import, but no .deb was made."
            )
            info(f"dylib: {path.name} (raw download only; no injection filter)")
        tweaks.append(item)

    return tweaks, generated


def _save_deb_and_index(
    source: Path,
    origin: str,
    output: Path,
    packages_dir: Path,
    seen: dict[tuple[str, str, str], dict[str, Any]],
    config: dict[str, Any],
) -> dict[str, Any] | None:
    control = read_deb_control(source)
    package = control["Package"].strip()
    version = control["Version"].strip()
    architecture = control["Architecture"].strip()
    identity = (package, version, architecture)
    digest = hash_file(source, "sha256")
    if identity in seen:
        previous = seen[identity]
        if previous["sha256"] == digest:
            warning(f"{source.name} duplicates {previous['filename']}; ignoring it.")
            return None
        raise BuildError(
            f"Two different .deb files claim {package} {version} ({architecture}): "
            f"{source.name} and {previous['filename']}."
        )
    dest_name = (
        f"{_safe_name(package)}_{_safe_name(version)}_{_safe_name(architecture)}.deb"
    )
    dest = packages_dir / dest_name
    if dest.exists():
        if hash_file(dest, "sha256") == digest:
            warning(f"{source.name} duplicates {dest_name}; ignoring it.")
            return None
        raise BuildError(
            f"Two different .deb files produce the pool filename {dest_name}."
        )
    shutil.copyfile(source, dest)
    digests = file_digests(dest)
    relative = dest.relative_to(output).as_posix()
    fields = dict(control)
    icon_url: str | None = None
    meta = optional_sidecar(source) if origin == "deb" else {}
    icon = meta.get("icon")
    if icon is not None:
        if not isinstance(icon, str) or not icon.strip():
            raise BuildError(f"{source.name}: icon must be a non-empty asset path.")
        icon = icon.strip()
        asset_dir = (Path(config["_root"]) / "assets").resolve()
        icon_path = (Path(config["_root"]) / icon).resolve()
        try:
            icon_path.relative_to(asset_dir)
        except ValueError as exc:
            raise BuildError(f"{source.name}: icon must be inside assets/.") from exc
        _asset_bytes(Path(config["_root"]), icon, f"icon for {source.name}")
        icon_url = url_for(config["baseUrl"], icon)
        fields["Icon"] = icon_url
    for generated_field in (
        "Filename",
        "Size",
        "MD5sum",
        "SHA1",
        "SHA256",
        "SHA512",
    ):
        fields.pop(generated_field, None)
    fields["Filename"] = relative
    fields["Size"] = str(dest.stat().st_size)
    fields["MD5sum"] = digests["md5"]
    fields["SHA1"] = digests["sha1"]
    fields["SHA256"] = digests["sha256"]
    fields["SHA512"] = digests["sha512"]
    first_description = control["Description"].split("\n", 1)[0].strip()
    record = {
        "package": package,
        "name": control.get("Name", package).strip(),
        "version": version,
        "architecture": architecture,
        "section": control.get("Section", "").strip(),
        "description": first_description,
        "filename": dest_name,
        "size": dest.stat().st_size,
        "sha256": digests["sha256"],
        "iconURL": icon_url,
        "relativeURL": relative,
        "fields": fields,
        "origin": origin,
    }
    seen[identity] = record
    info(f"APT: {package} {version} ({architecture})")
    return record


def build_apt_repository(
    output: Path,
    config: dict[str, Any],
    generated_debs: Iterable[tuple[Path, str]],
) -> list[dict[str, Any]]:
    base = config["baseUrl"]
    pool = output / "pool/main"
    pool.mkdir(parents=True, exist_ok=True)
    seen: dict[tuple[str, str, str], dict[str, Any]] = {}
    records: list[dict[str, Any]] = []
    candidates: list[tuple[Path, str]] = list(generated_debs)
    deb_dir = Path(config["_root"]) / "debs"
    deb_dir.mkdir(exist_ok=True)
    for path in sorted(deb_dir.iterdir(), key=lambda item: item.name.casefold()):
        if path.is_file() and path.suffix.lower() == ".deb" and not path.name.startswith("."):
            candidates.append((path, "deb"))
    for source, origin in candidates:
        record = _save_deb_and_index(source, origin, output, pool, seen, config)
        if record is None:
            continue
        record["downloadURL"] = url_for(base, record.pop("relativeURL"))
        records.append(record)

    records.sort(
        key=lambda item: (
            item["package"].casefold(),
            natural_key(item["version"]),
            item["architecture"],
        )
    )
    packages_text = "\n".join(
        format_control(record["fields"]).rstrip("\n") for record in records
    )
    if packages_text:
        packages_text += "\n\n"
    packages_bytes = packages_text.encode("utf-8")
    index_files = {
        "Packages": packages_bytes,
        "Packages.gz": gzip.compress(packages_bytes, compresslevel=9, mtime=0),
        "Packages.bz2": bz2.compress(packages_bytes, compresslevel=9),
        "Packages.xz": lzma.compress(packages_bytes, preset=6),
    }
    for name, data in index_files.items():
        (output / name).write_bytes(data)

    architectures = sorted({record["architecture"] for record in records})
    if not architectures:
        architectures = ["iphoneos-arm64", "iphoneos-arm"]
    timestamp = _build_datetime(config)
    release_lines = [
        f"Origin: {config['name']}",
        f"Label: {config['name']}",
        "Suite: stable",
        "Codename: ios",
        "Version: 1.0",
        "Components: main",
        "Architectures: " + " ".join(architectures),
        f"Description: {config.get('description', config['name'])}",
        "Date: " + format_datetime(timestamp, usegmt=True),
    ]
    for label, algorithm in (
        ("MD5Sum", "md5"),
        ("SHA1", "sha1"),
        ("SHA256", "sha256"),
        ("SHA512", "sha512"),
    ):
        release_lines.append(f"{label}:")
        for name, data in index_files.items():
            digest = hashlib.new(algorithm, data).hexdigest()
            release_lines.append(f" {digest} {len(data)} {name}")
    (output / "Release").write_text(
        "\n".join(release_lines) + "\n", encoding="utf-8"
    )
    return [
        {key: value for key, value in record.items() if key != "fields"}
        for record in records
    ]


def _build_datetime(config: dict[str, Any]) -> datetime:
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch and epoch.isdigit():
        return datetime.fromtimestamp(int(epoch), timezone.utc)
    if config.get("_timestamp"):
        return config["_timestamp"]
    return datetime.now(timezone.utc)


def build_repository(
    root: Path | str, output: Path | str, base_url_override: str | None = None
) -> dict[str, Any]:
    root = Path(root).resolve()
    output = Path(output).resolve()
    config = load_config(root, base_url_override)
    config["_root"] = str(root)
    config["_timestamp"] = datetime.now(timezone.utc)
    clean_output(output, root)
    copy_static(root, output)
    if config.get("icon"):
        # Sileo and Zebra use this well-known root filename for the repo icon.
        shutil.copyfile(root / str(config["icon"]), output / "CydiaIcon.png")
    apps = build_app_catalog(root, output, config)
    app_sources = build_app_sources(apps, config)
    with tempfile.TemporaryDirectory(prefix="nerdworld-") as temp_name:
        temp_dir = Path(temp_name)
        tweaks, generated = process_dylibs(root, output, config, temp_dir)
        package_records = build_apt_repository(output, config, generated)

    for filename, value in app_sources.items():
        write_json(output / filename, value)
    generated_at = config["_timestamp"].strftime("%Y-%m-%dT%H:%M:%SZ")
    write_json(output / "tweaks.json", {"generatedAt": generated_at, "tweaks": tweaks})
    write_json(
        output / "packages.json",
        {"generatedAt": generated_at, "packages": package_records},
    )
    write_json(
        output / "site-info.json",
        {
            "name": config["name"],
            "baseUrl": config["baseUrl"],
            "website": config.get("website", ""),
            "updatedAt": generated_at,
            "sources": {
                "apt": config["baseUrl"] + "/",
                "apps": url_for(config["baseUrl"], "apps.json"),
                "esign": url_for(config["baseUrl"], "esign.json"),
                "feather": url_for(config["baseUrl"], "feather.json"),
                "scarlet": url_for(config["baseUrl"], "scarlet.json"),
                "gbox": url_for(config["baseUrl"], "gbox.json"),
                "tweaks": url_for(config["baseUrl"], "tweaks.json"),
            },
        },
    )

    info(
        f"Built {len(apps)} app(s), {len(package_records)} package(s), "
        f"and {len(tweaks)} raw dylib(s) into {output}"
    )
    return {
        "apps": len(apps),
        "packages": len(package_records),
        "dylibs": len(tweaks),
        "output": str(output),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        default=str(Path(__file__).resolve().parent.parent),
        help="Project directory containing ipas/, debs/, dylibs/, and repo.json.",
    )
    parser.add_argument(
        "--output",
        "-o",
        default="_site",
        help="Directory to write the generated site into (default: _site).",
    )
    parser.add_argument("--base-url", help="Public URL of the generated site.")
    args = parser.parse_args(argv)
    try:
        result = build_repository(args.root, args.output, args.base_url)
    except BuildError as exc:
        print(f"[nerdworld] ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
