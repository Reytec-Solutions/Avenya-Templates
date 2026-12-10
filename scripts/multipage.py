#!/usr/bin/env python3
"""Build native multipage editions alongside the original single-page catalog."""

import argparse
import base64
from copy import deepcopy
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory

from catalog import CREATED, ROOT, digest, json_text, load_fieldflow, read_json, reproducible_zip, require, screenshot_metadata, source_templates

SHARED = ROOT / "templates/multipage"
PREVIEWS = "previews/multipage"
GUIDE_ARTICLE = '<article><h2>{"{{item.heading}}"}</h2><p>{"{{item.body}}"}</p></article>'
GUIDE_QUESTION = '<details><summary>{"{{item.heading}}"}</summary><p>{"{{item.body}}"}</p></details>'


def website_source(meta, folder, photo_path):
    recipe = read_json(folder / "multipage.json")
    services, guide = recipe["services"], recipe["guide"]
    css = "\n".join(path.read_text().strip() for path in [
        ROOT / "templates/foundation.css", folder / "design.css", SHARED / "site.css",
    ])

    def project(name):
        jsx = (SHARED / (name + ".jsx")).read_text().strip()
        require(services["style"] in {"grid-services", "list-services", "strip-services", "table-services"}, "Unknown service style")
        require(guide["style"] in {"guide-essay", "guide-steps", "guide-check", "guide-quote", "guide-matrix", "guide-qa"}, "Unknown guide style")
        jsx = jsx.replace("__THEME__", meta["id"]).replace("__SERVICE_LAYOUT__", services["style"]).replace("__GUIDE_LAYOUT__", guide["style"])
        jsx = jsx.replace("__GUIDE_ITEM__", GUIDE_QUESTION if guide["style"] == "guide-qa" else GUIDE_ARTICLE)
        return {"jsx": jsx, "css": css, "html": ""}

    def shared_section(identifier, name, background, foreground, columns):
        return [{"id": identifier, "name": name, "background": background, "foreground": foreground,
                 "spacing": "compact", "columns": columns, "ratio": "wide-right"}]

    design = {
        "pages": [
            {"id": "services", "slug": services["slug"], "title": services["page"], "project": project("Services")},
            {"id": "guide", "slug": guide["slug"], "title": guide["page"], "project": project("Guide")},
        ],
        "header": shared_section("masthead", "Shared header", recipe["paper"], recipe["ink"], [
            [{"id": "masthead-brand", "kind": "brand"}], [{"id": "main-menu", "kind": "navigation", "align": "right"}],
        ]),
        "footer": shared_section("colophon", "Shared footer", recipe["ink"], recipe["paper"], [
            [{"id": "footer-brand", "kind": "brand"}], [{"id": "contact-details", "kind": "contact", "align": "right"}],
        ]),
        "navigation": [
            {"id": "our-services", "label": services["page"], "url": "#ff-page=services"},
            {"id": "visit-guide", "label": guide["page"], "url": "#ff-page=guide"},
            {"id": "request", "label": recipe["booking_nav"], "url": "#ff-page=home&section=booking"},
        ],
    }
    fields = {
        "services_heading": {"label": "Services heading", "value": services["heading"]},
        "services_intro": {"label": "Services introduction", "value": services["introduction"]},
        "guide_heading": {"label": "Visit guide heading", "value": guide["heading"]},
        "guide_intro": {"label": "Visit guide introduction", "value": guide["introduction"]},
        "request_label": {"label": "Booking call to action", "value": recipe["booking_action"]},
    }
    guide_field = {
        "label": "Visit guide entries",
        "schema": {"type": "list", "item": {"type": "group", "fields": {
            "heading": {"label": "Heading", "schema": {"type": "text"}},
            "body": {"label": "Details", "schema": {"type": "text"}},
        }}},
        "value": [{"id": item["id"], "value": {"heading": item["heading"], "body": item["body"]}} for item in guide["items"]],
    }
    return {
        **read_json(folder / "content.json"), "hero_image_url": photo_path, "project": project("Home"),
        "site_design": design, "content_fields": fields, "structured_content": {"visit_guide": guide_field},
        "content_field_defaults": {"services": {"label": services["page"]}, "about": {"label": "Booking introduction"}},
    }


def check_site(meta, source, assets, manifest, client, tenant, revision, render_dir):
    from fieldflow.website_contract import render_structured_project, website_content
    from fieldflow.website_version_package import validate_references
    from websites.projects import build

    slug = meta["id"]
    site = deepcopy(source)
    site["project"] = build(site)
    for page in site["site_design"]["pages"]:
        page["project"] = build(site, page_id=page["id"])
    complete = website_content(site, complete=True)
    validate_references(complete, manifest)
    response = client.put(f"/v1/tenants/{tenant.slug}/publication",
        headers={"Authorization": f"Bearer {tenant.publish_key}"},
        json={"revision": revision, "content": complete, "media": {path: base64.b64encode(raw).decode() for path, raw in assets.items()}},
    )
    require(response.status_code == 200, f"{slug}: publication rejected: {response.text}")
    directory = render_dir / slug if render_dir else None
    if directory:
        directory.mkdir(parents=True, exist_ok=True)
    pages = [("home", "/", complete["headline"])] + [
        (page["id"], "/" + page["slug"], complete["content_fields"][key]["value"])
        for page, key in zip(complete["site_design"]["pages"], ("services_heading", "guide_heading"), strict=True)
    ]
    for page_id, path, heading in pages:
        require(client.get(path).status_code == 200, f"{slug}: missing route {path}")
        result = client.get("/api/site", params={"path": path})
        require(result.status_code == 200, f"{slug}: cannot read {path}")
        payload = result.json()
        design = payload["site_design"]
        require(design["routes"][page_id] == path and design["navigation"] == complete["site_design"]["navigation"], f"{slug}: route or menu drift")
        require(all(design[part] == complete["site_design"][part] for part in ("header", "footer")), f"{slug}: shared layout drift")
        markup = unescape(payload["website"]["project"]["html"])
        require(heading in markup and "{{" not in markup and 'data-ff-repeat="content.' not in markup, f"{slug}{path}: unresolved business content")
        require(markup.count('data-ff-booking="true"') == int(page_id == "home"), f"{slug}{path}: booking slot")
        if page_id == "services":
            require(all(item["name"] in markup for item in complete["services"]), f"{slug}: service list")
        if page_id == "guide":
            require(all(item["value"]["heading"] in markup for item in complete["structured_content"]["visit_guide"]["value"]), f"{slug}: visit guide")
        if directory:
            payload.pop("challenge", None)
            (directory / (page_id + ".json")).write_text(json_text(payload))

    changed = deepcopy(complete)
    changed["services"] = [{"name": "Edited service", "description": "Replaced in Business content", "icon": "heater"}]
    changed["content_fields"]["services_heading"]["value"] = "Updated service menu"
    entries = changed["structured_content"]["visit_guide"]["value"]
    entries[:] = [{"id": "new-note", "value": {"heading": "Added in Studio", "body": "Bring a site drawing"}}, entries[0]]
    service, guide = changed["site_design"]["pages"]
    service_html = render_structured_project(service["project"], changed, strict=True)["html"]
    guide_html = unescape(render_structured_project(guide["project"], changed, strict=True)["html"])
    require("Updated service menu" in service_html and "Edited service" in service_html and complete["services"][0]["name"] not in service_html, f"{slug}: edited services")
    added = ">Added in Studio<"
    kept = f'>{entries[1]["value"]["heading"]}<'
    removed = f'>{complete["structured_content"]["visit_guide"]["value"][1]["value"]["heading"]}<'
    require(added in guide_html and kept in guide_html and guide_html.index(added) < guide_html.index(kept) and removed not in guide_html,
            f"{slug}: guide insert, reorder and removal")
    visual = build(source, {"type": "text", "id": "service-title", "text": "Visual edit"}, page_id="services")
    require("Visual edit" in visual["html"], f"{slug}: editable service page")
    for path, raw in assets.items():
        require(client.get(path).content == raw, f"{slug}: published media bytes")
        if render_dir:
            asset = render_dir / path.lstrip("/")
            asset.parent.mkdir(exist_ok=True)
            asset.write_bytes(raw)


def run(args):
    load_fieldflow(args.fieldflow.resolve())
    from fastapi.testclient import TestClient
    from fieldflow.website_version_package import export_package, read_package
    from websites.app import create_app
    from websites.config import Configuration, Tenant

    templates = source_templates()
    catalog_path = ROOT / "catalog.json"
    catalog = read_json(catalog_path)
    entries = {item["id"]: item for item in catalog["templates"]}
    require(len(entries) == len(catalog["templates"]) == len(templates), "Catalog count disagrees with sources")
    folder = ROOT / "packages/multipage"
    if args.command == "build":
        folder.mkdir(exist_ok=True)
    tenant = Tenant("editions", "templates.example", "p" * 32, "d" * 32, "https://upstream.example", "https://templates.example")
    with TemporaryDirectory(prefix="multipage-templates-") as directory:
        root = Path(directory)
        (root / "index.html").write_text("<!-- website metadata -->")
        config = Configuration({tenant.slug: tenant}, root / "publication.db", root, b"f" * 32)
        with TestClient(create_app(config), base_url=tenant.public_origin) as client:
            if args.render_dir:
                args.render_dir.mkdir(parents=True, exist_ok=True)
                frame = client.get("/website-design.html")
                frame.raise_for_status()
                (args.render_dir / "website-design.html").write_bytes(frame.content)
                (args.render_dir / "frame-policy.txt").write_text(frame.headers["Content-Security-Policy"])
            for index, (meta, source_folder) in enumerate(templates, 1):
                slug = meta["id"]
                entry = entries[slug]
                require(digest((ROOT / entry["package"]).read_bytes()) == entry["sha256"], f"{slug}: single-page digest")
                photo = (source_folder / "hero.webp").read_bytes()
                photo_path = f"/media/{digest(photo)}.webp"
                expected = website_source(meta, source_folder, photo_path)
                filename = folder / (slug + ".zip")
                exported = reproducible_zip(export_package(expected, meta["name"] + " (multipage)", CREATED, {photo_path: photo}.__getitem__))
                if args.command == "build":
                    filename.write_bytes(exported)
                raw = filename.read_bytes()
                require(raw == exported, f"{slug}: packaged source drift")
                manifest, source, assets = read_package(raw)
                require(manifest["version"] == 4 and source == expected and assets == {photo_path: photo}, f"{slug}: expected v4 source and media")
                edition = {"version": 4, "package": filename.relative_to(ROOT).as_posix(), "sha256": digest(raw)}
                if args.command == "check" or (ROOT / PREVIEWS / slug / "mobile.webp").exists():
                    edition.update(screenshot_metadata(meta, PREVIEWS))
                if args.command == "build":
                    entry["multipage"] = edition
                else:
                    require(entry.get("multipage") == edition, f"{slug}: multipage catalog metadata drift")
                check_site(meta, source, assets, manifest, client, tenant, index, args.render_dir)
                print(f"PASS {slug}: 3 pages, shared layout, business and visual edits", flush=True)
    require({path.stem for path in folder.glob("*.zip")} == set(entries), "Unexpected multipage package set")
    if args.command == "build":
        catalog_path.write_text(json_text(catalog))
    if args.render_dir:
        (args.render_dir / "catalog.json").write_text(json_text(catalog))
    print("PASS 30 native v4 imports, 90 published pages, shared layouts and business content, 30 original ZIP digests")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "check"])
    parser.add_argument("--fieldflow", type=Path, required=True, help="Checkout with the native v4 importer and Websites compiler")
    parser.add_argument("--render-dir", type=Path, help="Write public page data and media for browser checks")
    run(parser.parse_args())
