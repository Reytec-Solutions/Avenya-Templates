#!/usr/bin/env python3
"""Build/check the catalog using a read-only FieldFlow checkout."""

import argparse
import base64
from collections import Counter
import hashlib
from io import BytesIO
from importlib.machinery import ModuleSpec
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
GROUPS = ("Plumbing", "Electrical", "HVAC", "Property Management", "Other Field Services")
CREATED = "2026-12-09T00:00:00Z"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def load_fieldflow(path):
    """Expose the real pure codec without executing the Frappe app bootstrap."""
    sys.dont_write_bytecode = True
    backend = path / "apps/backend/fieldflow"
    sys.path[:0] = [str(backend), str(path / "services/websites")]
    namespace = ModuleType("fieldflow")
    namespace.__path__ = [str(backend)]
    namespace.__spec__ = ModuleSpec("fieldflow", loader=None, is_package=True)
    sys.modules[namespace.__name__] = namespace


def source_templates():
    templates = []
    for path in sorted((ROOT / "templates").glob("*/template.json")):
        meta = read_json(path)
        require(
            set(meta) == {"id", "name", "industry", "description", "group"},
            f"Unexpected source metadata at {path}",
        )
        slug = meta["id"]
        require(
            slug == path.parent.name and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug),
            f"Invalid template ID at {path}",
        )
        require(meta["group"] in GROUPS and all(meta.values()), f"Incomplete metadata for {slug}")
        templates.append((meta, path.parent))
    require(Counter(item["group"] for item, _ in templates) == dict.fromkeys(GROUPS, 6), "Expected six templates in each category")
    require(len({item["name"] for item, _ in templates}) == 30, "Duplicate template names")
    return sorted(templates, key=lambda item: (GROUPS.index(item[0]["group"]), item[0]["name"].casefold()))



def screenshot_metadata(template, folder="previews"):
    from PIL import Image

    slug = template["id"]
    thumbnail = f"{folder}/{slug}.webp"
    screenshots = []
    for device, expected_width, viewport_height in (("desktop", 1280, 900), ("mobile", 390, 844)):
        path = f"{folder}/{slug}/{device}.webp"
        with Image.open(ROOT / path, formats=["WEBP"]) as image:
            width, height = image.size
            require(
                image.n_frames == 1 and width == expected_width and height > viewport_height,
                f"{slug}: Invalid full-page {device} screenshot",
            )
            image.load()
        screenshots.append({
            "device": device,
            "path": path,
            "width": width,
            "height": height,
            "alt": f"{template['name']} website, full {device} page",
        })
    with Image.open(ROOT / thumbnail, formats=["WEBP"]) as image:
        require(image.n_frames == 1 and image.size == (768, 480), f"{slug}: Invalid thumbnail")
        image.load()
    return {"thumbnail": thumbnail, "screenshots": screenshots}


def verify_preview_catalog(entries, *, refresh=False):
    expected_paths = set()
    for entry in entries:
        metadata = screenshot_metadata(entry)
        if refresh:
            entry.update(metadata)
        else:
            require(
                all(entry.get(key) == value for key, value in metadata.items()),
                f"{entry['id']}: Preview metadata differs. Run scripts/catalog.py refresh-previews.",
            )
        expected_paths.add(ROOT / metadata["thumbnail"])
        expected_paths.update(ROOT / shot["path"] for shot in metadata["screenshots"])
    legacy_files = {path for path in (ROOT / "previews").rglob("*.webp")
                    if path.relative_to(ROOT / "previews").parts[0] != "multipage"}
    require(legacy_files == expected_paths, "Single-page preview files disagree with catalog")
    print(f"PASS {len(entries)} thumbnails and {2 * len(entries)} full-page screenshots")


def refresh_previews(templates):
    path = ROOT / "catalog.json"
    catalog = read_json(path)
    entries = catalog["templates"]
    require(
        [entry["id"] for entry in entries] == [meta["id"] for meta, _ in templates],
        "Catalog entries disagree with the source templates. Build the catalog first.",
    )
    verify_preview_catalog(entries, refresh=True)
    path.write_text(json_text(catalog), encoding="utf-8")


def reproducible_zip(raw):
    """Keep the native export members and compression, with a fixed ZIP timestamp."""
    buffer = BytesIO()
    with ZipFile(BytesIO(raw)) as source, ZipFile(buffer, "w") as archive:
        for entry in source.infolist():
            member = ZipInfo(entry.filename, date_time=(2026, 12, 9, 0, 0, 0))
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            archive.writestr(member, source.read(entry), compress_type=entry.compress_type)
    return buffer.getvalue()


def package_sources(templates, foundation):
    from fieldflow.website_version_package import export_package

    (ROOT / "packages").mkdir(exist_ok=True)
    catalog_path = ROOT / "catalog.json"
    previous = {entry["id"]: entry for entry in read_json(catalog_path)["templates"]} if catalog_path.exists() else {}
    entries = []
    for meta, folder in templates:
        photo = (folder / "hero.webp").read_bytes()
        path = f"/media/{digest(photo)}.webp"
        content = {
            **read_json(folder / "content.json"),
            "hero_image_url": path,
            "project": {
                "jsx": (folder / "Page.jsx").read_text(encoding="utf-8").strip(),
                "css": (foundation + "\n" + (folder / "design.css").read_text(encoding="utf-8")).strip(),
            },
        }
        raw = reproducible_zip(export_package(content, meta["name"], CREATED, {path: photo}.__getitem__))
        slug = meta["id"]
        package = f"packages/{slug}.zip"
        (ROOT / package).write_bytes(raw)
        entries.append({
            **meta,
            "package": package,
            "sha256": digest(raw),
            **screenshot_metadata(meta),
            **({"multipage": previous[slug]["multipage"]} if "multipage" in previous.get(slug, {}) else {}),
        })
    catalog = {"schema_version": 1, "templates": entries}
    (ROOT / "catalog.json").write_text(json_text(catalog), encoding="utf-8")


def verify_products(templates, foundation, fieldflow, render_dir):
    from fastapi.testclient import TestClient
    from fieldflow.website_contract import media_paths, validate_project_html, website_content
    from fieldflow.website_version_package import read_package, validate_references
    from websites.app import create_app
    from websites.config import Configuration, Tenant
    from websites.projects import build

    catalog = read_json(ROOT / "catalog.json")
    require(
        set(catalog) == {"schema_version", "templates"} and type(catalog["schema_version"]) is int
        and catalog["schema_version"] == 1, "Invalid catalog schema",
    )
    entries = catalog["templates"]
    require(
        [entry["id"] for entry in entries] == [meta["id"] for meta, _ in templates],
        "Catalog entries disagree with the source templates",
    )
    verify_preview_catalog(entries)
    require(len({entry["sha256"] for entry in entries}) == 30, "Duplicate package contents")
    require(set((ROOT / "packages").glob("*.zip")) == {ROOT / f"packages/{meta['id']}.zip" for meta, _ in templates}, "Package files disagree with catalog")

    if render_dir:
        render_dir.mkdir(parents=True, exist_ok=True)
        (render_dir / "media").mkdir(exist_ok=True)
    host = "catalog.example"
    tenant = Tenant("catalog", host, "p" * 32, "d" * 32, "https://upstream.example", "https://" + host)
    photos = set()
    with TemporaryDirectory(prefix="studio-catalog-") as directory:
        root = Path(directory)
        (root / "index.html").write_text("<!-- website metadata -->")
        config = Configuration({tenant.slug: tenant}, root / "publication.db", root, b"f" * 32)
        with TestClient(create_app(config), base_url=tenant.public_origin) as client:
            for revision, ((meta, folder), entry) in enumerate(zip(templates, entries, strict=True), 1):
                slug = meta["id"]
                require(all(entry[key] == value for key, value in meta.items()), f"{slug}: Catalog metadata drift")
                require(entry["package"] == f"packages/{slug}.zip", f"{slug}: Incorrect package path")
                raw = (ROOT / entry["package"]).read_bytes()
                require(digest(raw) == entry["sha256"], f"{slug}: SHA-256 mismatch")
                manifest, source, assets = read_package(raw)
                require(
                    manifest["version"] == 1 and manifest["design"] == "react"
                    and manifest["label"] == entry["name"] and manifest["external_assets"] == [],
                    f"{slug}: Unexpected package manifest",
                )
                photo = (folder / "hero.webp").read_bytes()
                photo_path = f"/media/{digest(photo)}.webp"
                photos.add(photo_path)
                require(assets == {photo_path: photo}, f"{slug}: Image differs from source")
                expected = read_json(folder / "content.json") | {"hero_image_url": photo_path}
                require({k: v for k, v in source.items() if k != "project"} == expected, f"{slug}: Business fields differ from source")
                require(
                    source["project"] == {
                        "jsx": (folder / "Page.jsx").read_text(encoding="utf-8").strip(),
                        "css": (foundation + "\n" + (folder / "design.css").read_text(encoding="utf-8")).strip(),
                        "html": "",
                    },
                    f"{slug}: Packaged editable source differs",
                )
                project = build(source)
                complete = website_content(source | {"project": project}, complete=True)
                validate_references(complete, manifest)
                require(set(assets) == media_paths(complete), f"{slug}: Publication image set differs")
                validate_project_html(project["html"])
                anchors = set(re.findall(r' id="([^"]+)"', project["html"]))
                require(project["html"].count('data-ff-booking="true"') == 1 and {"top", "main", "services", "guide", "booking"} <= anchors, f"{slug}: Booking or anchors missing")

                # Exercise the actual publication receiver, its independent compiler
                # invocation, public bootstrap and raw WebP delivery on local storage.
                response = client.put(
                    f"/v1/tenants/{tenant.slug}/publication",
                    headers={"Authorization": f"Bearer {tenant.publish_key}"},
                    json={"revision": revision, "content": complete, "media": {
                        path: base64.b64encode(blob).decode("ascii") for path, blob in assets.items()
                    }},
                )
                require(response.status_code == 200 and response.json()["revision"] == revision, f"{slug}: Publication rejected: {response.text}")
                home = client.get("/")
                require(home.status_code == 200 and "<title>" in home.text, f"{slug}: Published home failed")
                bootstrap = client.get("/api/site")
                require(bootstrap.status_code == 200, f"{slug}: Public bootstrap failed")
                public = bootstrap.json()["website"]
                require(public["brand_name"] == expected["brand_name"] and public["project"]["html"] == project["html"], f"{slug}: Published artifact differs")
                image = client.get(photo_path)
                require(image.status_code == 200 and image.content == photo, f"{slug}: Published image failed")

                # Prove the existing site bindings are live when edited through
                # Business content, and exercise an actual compiler visual edit.
                edited_services = [{**expected["services"][0], "name": "Catalog changed service"}, *expected["services"][1:]]
                edited_business = source | {
                    "headline": "Catalog changed headline", "phone": "(212) 555-0199",
                    "services": edited_services, "brand_name": "Catalog changed brand",
                }
                html = build(edited_business)["html"]
                require(all(marker in html for marker in (
                    "Catalog changed headline", "Catalog changed brand", "Catalog changed service", "tel:2125550199"
                )), f"{slug}: Business bindings did not re-render")
                edited = build(source, {"type": "text", "id": "headline", "text": "Catalog inline edit"})
                validate_project_html(edited["html"])
                require("Catalog inline edit" in edited["html"] and edited["html"].count('data-ff-booking="true"') == 1, f"{slug}: Studio visual edit failed")

                moved = build(source, {"type": "move", "id": "booking-section", "before": "hero"})
                moved_html = moved["html"]
                validate_project_html(moved_html)
                require(
                    moved_html.count('data-ff-booking="true"') == 1
                    and 0 <= moved_html.find('id="booking"') < moved_html.find('id="hero-title"'),
                    f"{slug}: Moving the editable booking section lost its slot or position",
                )

                if render_dir:
                    (render_dir / f"{slug}.json").write_text(json_text({"name": meta["name"], "project": project}), encoding="utf-8")
                    (render_dir / photo_path.removeprefix("/")).write_bytes(photo)
                print(f"PASS {slug}", flush=True)

    require(len(photos) == 30, "A hero image was reused")
    if render_dir:
        (render_dir / "catalog.json").write_text(json_text(catalog), encoding="utf-8")
    print(f"PASS 30/30 catalog paths and digests, v1 imports, native builds, manifests, complete publication and media, business and visual edits ({fieldflow})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("build", "check", "refresh-previews"))
    parser.add_argument("--fieldflow", type=Path, help="Checkout with installed compiler dependencies")
    parser.add_argument("--render-dir", type=Path, help="Write temporary artifacts for browser QA")
    args = parser.parse_args()
    templates = source_templates()
    if args.command == "refresh-previews":
        refresh_previews(templates)
        return
    if args.fieldflow is None:
        parser.error("--fieldflow is required for build and check")
    fieldflow = args.fieldflow.resolve()
    load_fieldflow(fieldflow)
    foundation = (ROOT / "templates/foundation.css").read_text(encoding="utf-8")
    if args.command == "build":
        package_sources(templates, foundation)
    verify_products(templates, foundation, fieldflow, args.render_dir)


if __name__ == "__main__":
    main()
