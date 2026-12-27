#!/usr/bin/env python3
"""Build a browser tool using Python's standard library; no network required."""
from html import escape
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import urlsplit

import funding
from shifts import shift_card
import alberta_archive
import alberta_inspections
import boarding_stops
import ontario_phones
from communities import anchor, build_guides, joined_names, province_name, province_sources
from search_metadata import add_search_metadata

ROOT = Path(__file__).resolve().parents[1]
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def metadata(root=ROOT):
    tool = json.loads((root / "tool.json").read_text(encoding="utf-8"))
    required = {"id", "title", "description", "category", "tags", "icon", "url", "source", "hosting", "access", "data_info"}
    if not isinstance(tool, dict) or set(tool) != required | {"result_directory"}:
        raise ValueError("tool.json has missing or unknown fields")
    for key in required - {"tags", "data_info"}:
        if not isinstance(tool[key], str) or not tool[key].strip():
            raise ValueError(f"tool.json: {key} must be a nonempty string")
    if not SLUG.fullmatch(tool["id"]) or tool["url"] != f'/{tool["id"]}/' or tool["hosting"] != "project":
        raise ValueError("Use a lowercase tool ID, matching /id/ URL and project hosting")
    if not isinstance(tool["tags"], list) or not all(isinstance(t, str) and t.strip() for t in tool["tags"]):
        raise ValueError("tags must be an array of nonempty strings")
    if tool["access"] != "browser":
        raise ValueError("This starter produces an immediately usable browser tool; use access: browser")
    info = tool["data_info"]
    if (not isinstance(info, dict) or info.get("mode") not in ("snapshot", "live", "local", "reference", "mixed")
            or not isinstance(info.get("detail"), str) or not info["detail"].strip()):
        raise ValueError("Describe the tool's inputs for its homepage card in data_info")
    guide = (root / "README.md").read_text(encoding="utf-8")
    begin, end = "<!-- coolcode:guide -->", "<!-- /coolcode:guide -->"
    if guide.count(begin) != 1 or guide.count(end) != 1 or not guide.partition(begin)[2].partition(end)[0].strip() or guide.index(begin) > guide.index(end):
        raise ValueError("Include a practical README note between the coolcode:guide markers")
    source = urlsplit(tool["source"])
    if source.scheme != "https" or not source.hostname or source.username is not None or any(c.isspace() for c in tool["source"]) or "\\" in tool["source"]:
        raise ValueError("source must be an HTTPS URL without credentials or whitespace")
    return tool



def version_assets(stage):
    """Give the whole local asset graph one deterministic cache version."""
    digest = hashlib.sha256()
    for path in sorted(stage.rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(stage).as_posix().encode())
            digest.update(b"\0")
            digest.update(path.read_bytes())
    version = digest.hexdigest()[:16]

    def local_reference(match):
        quote, relative = match.group(1), match.group(2)
        target = path.parent / relative.removeprefix("./")
        if target.is_file() and target.suffix in {".mjs", ".css", ".json"}:
            return f"{quote}{relative}?v={version}{quote}"
        return match.group(0)

    # Version imports and config fetches together, so an updated app never imports
    # a still-fresh cached module from the previous release.
    references = re.compile(r"([\"'])(\./[^\"'?]+)\1")
    for path in [stage / alberta_archive.PATH / "index.html", *(stage / alberta_archive.PATH).glob("*.mjs"),
                 stage / "index.html", *stage.glob("*.mjs"), *(stage / funding.PATH).glob("*.mjs"), stage / funding.PATH / "index.html"]:
        path.write_text(references.sub(local_reference, path.read_text(encoding="utf-8")), encoding="utf-8")
    return version


def publish_contacts(stage):
    main = stage / "data/latest.json"
    raw = main.read_bytes()
    capture = json.loads(raw)
    alberta_inspections.validate(capture)
    alberta_archive.attach_links(capture, stage / alberta_archive.PATH / "data")
    capture["base_capture_sha256"] = hashlib.sha256(raw).hexdigest()
    for row in capture["facilities"]:
        if row.get("source") != "mb":
            continue
        # The finder can put the country prefix inside the area code. Preserve
        # all ten national digits. Never guess at missing or surplus digits.
        match = re.fullmatch(r"\((\d+)\) (\d{3}-\d{4})", row.get("phone") or "")
        if match:
            area = match[1].removeprefix("1")
            row["phone"] = f"({area}) {match[2]}" if re.fullmatch(r"[2-9]\d{2}", area) else ""
    ontario_phones.publish(stage, capture)
    main.write_text(json.dumps(capture, ensure_ascii=False, separators=(",", ":")))


def build(root=ROOT):
    tool = metadata(root)
    output = root / "dist"
    if output.is_symlink():
        raise ValueError("dist must not be a symlink")
    web = root / "web"
    if web.is_symlink() or any(p.is_symlink() for p in web.rglob("*")):
        raise ValueError("web/ must not contain symlinks")
    with tempfile.TemporaryDirectory(prefix="coolcode-tool-") as temporary:
        stage = Path(temporary) / "site"
        shutil.copytree(web, stage)
        index = stage / "index.html"
        page = index.read_text(encoding="utf-8")
        for token, key in {"TITLE": "title", "DESCRIPTION": "description", "TOOL_ID": "id", "SOURCE_URL": "source"}.items():
            placeholder = "{{" + token + "}}"
            if placeholder not in page:
                raise ValueError(f"Missing template placeholder: {placeholder}")
            page = page.replace(placeholder, escape(tool[key], quote=True))
        slug = tool["id"]
        on_coolcode = (
            slug != "coolcode-tool-template"
            and tool["source"].rstrip("/") == f"https://github.com/jsdyer/{slug}"
        )
        reporting = {
            "{{VISIT_COUNTER}}": '<script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script>',
            "{{ISSUE_LINK}}": f'<a href="https://coolcode.ca/report/?tool={slug}" referrerpolicy="no-referrer">Report an issue</a>',
        }
        for placeholder, markup in reporting.items():
            if placeholder not in page:
                raise ValueError(f"Missing template placeholder: {placeholder}")
            page = page.replace(placeholder, markup if on_coolcode else "")
        funding.publish(stage, "https://coolcode.ca" + tool["url"], on_coolcode)
        boarding_stops.validate(json.loads((stage / "data/boarding-stops.json").read_text()))
        publish_contacts(stage)
        options = build_guides(stage, tool, on_coolcode, extra_paths=[funding.PATH, alberta_archive.PATH])
        page = page.replace("{{COMMUNITY_OPTIONS}}", options)
        capture = json.loads((stage / "data/latest.json").read_text(encoding="utf-8"))
        sources = province_sources(capture)
        names = {code: province_name(code, source) for code, source in sources.items()}
        page = page.replace("{{PROVINCE_NAMES}}", escape(joined_names(names.values())))
        page = page.replace("{{PROVINCE_OPTIONS}}", "".join(
            f'<option value="{escape(code, quote=True)}">{escape(name)}</option>' for code, name in names.items()))
        page = page.replace("{{SOURCE_LINKS}}", "".join(
            "<p>" + anchor(source["url"], source["name"]) +
            (". " + escape(source["coverage"]) if source.get("coverage") else "") +
            (" " + escape(source["attribution"]) + " " + anchor(source["licence_url"], source["licence"]) if source.get("attribution") else "") +
            (" " + escape(source["phone_note"]) + " " + anchor(source["phone_url"], "Find Licensed Child Care") +
             " · " + anchor(source["phone_terms"], "Phone source reuse terms") if source.get("phone_note") else "") +
            "</p>" for source in sources.values()))
        config = json.loads((stage / "config.json").read_text(encoding="utf-8"))
        page = page.replace("{{SHIFT_CARD}}", shift_card(capture, config.get("default_shift", "overnight")))
        lists = []
        directories = config.get("official_directories", [])
        for covered, label in [(False, "Look up child care directly"), (True, "Confirm a listing with the province or territory")]:
            items = [entry for entry in directories if (entry["province"] in sources) == covered]
            if items:
                links = "".join("<li>" + anchor(entry["url"], entry["name"]) +
                                (" · " + escape(entry["note"]) if entry.get("note") else "") + "</li>" for entry in items)
                lists.append("<h3>" + label + "</h3><ul>" + links + "</ul>")
        page = page.replace("{{LOOKUP_LINKS}}", "".join(lists))
        if re.search(r"\{\{[A-Z_]+\}\}", page):
            raise ValueError("Unresolved template placeholder in web/index.html")
        creators = {entry["id"].upper(): entry["creator"] for entry in config["sources"] if entry.get("creator")}
        datasets = []
        for code, source in sources.items():
            dataset = {"@type": "Dataset", "@id": source["url"], "url": source["url"],
                       "name": source["name"], "spatialCoverage": names[code] + ", Canada",
                       "description": source.get("coverage", source["name"])}
            if code in creators:
                dataset["creator"] = {"@type": "Organization", "name": creators[code]}
            if source.get("licence_url") and source.get("open_licence") is not False:
                dataset["license"] = source["licence_url"]
            if source.get("source_updated"):
                dataset["dateModified"] = source["source_updated"][:10]
            datasets.append(dataset)
        page = add_search_metadata(page, tool, datasets=datasets)
        index.write_text(page, encoding="utf-8")
        from browser_copy import publish
        publish(stage)
        version_assets(stage)
        (stage / ".nojekyll").touch()
        if output.exists():
            shutil.rmtree(output)
        shutil.copytree(stage, output)
    print(f'Built dist/ for {tool["id"]}')


if __name__ == "__main__":
    try:
        build()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Build failed: {exc}")
