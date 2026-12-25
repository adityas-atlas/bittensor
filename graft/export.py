"""Turn a surviving patch into something a user can install and an auditor can replay."""
import base64
import csv
import hashlib
import io
import json
import zipfile

from .judge import check_fix
from .protocol import to_edits

LOCAL = "graft.1"  # PEP 440 local version: sorts after the original, never shadows an upstream release


def build_wheel(slot, files, out):
    """Rebuild the pinned wheel with patched modules, a local version and a fresh RECORD (PEP 427)."""
    info = next(slot.old.glob("*.dist-info"))
    name, version = info.name.removesuffix(".dist-info").rsplit("-", 1)
    new_version = f"{version}+{LOCAL}"
    new_info = f"{name}-{new_version}.dist-info"
    tag = next(line.split(": ")[1] for line in (info / "WHEEL").read_text().splitlines() if line.startswith("Tag: "))
    tag = "py3-none-any" if tag.endswith("-none-any") else tag
    path = out / f"{name}-{new_version}-{tag}.whl"
    rows = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        def add(arcname, data):
            # Fixed timestamp, so the same patch always gives the same bytes.
            entry = zipfile.ZipInfo(arcname, (1980, 1, 1, 0, 0, 0))
            entry.external_attr, entry.compress_type = 0o644 << 16, zipfile.ZIP_DEFLATED
            z.writestr(entry, data)
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            rows.append((arcname, f"sha256={digest}", len(data)))

        for source in sorted(p for p in slot.old.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
            rel = str(source.relative_to(slot.old))
            data = files[rel].encode() if rel in files else source.read_bytes()
            if rel.startswith(info.name + "/"):
                rel = new_info + rel.removeprefix(info.name)
                if rel.endswith("/METADATA"):
                    data = data.replace(f"\nVersion: {version}".encode(), f"\nVersion: {new_version}".encode(), 1)
                if rel.rsplit("/", 1)[1] in ("RECORD", "RECORD.jws", "RECORD.p7s"):
                    continue
            add(rel, data)
        text = io.StringIO()
        csv.writer(text, lineterminator="\n").writerows([*rows, (f"{new_info}/RECORD", "", "")])
        z.writestr(zipfile.ZipInfo(f"{new_info}/RECORD", (1980, 1, 1, 0, 0, 0)), text.getvalue())
    return path


def write_pack(slot, files, out):
    """Wheel plus evidence.json. The gate runs again first, so nothing unjudged can be exported."""
    info = check_fix(slot, files)
    out.mkdir(parents=True, exist_ok=True)
    wheel = build_wheel(slot, files, out)
    evidence = {
        "slot": slot.id, "advisory": slot.meta["advisory"], "edits": to_edits(slot, files),
        "cost": info["cost"], "authored_lines": info["authored"],
        "wheel": wheel.name, "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
        "gate": {"seed_blocked": True, "benign_inputs_unchanged": len(slot.benign)},
        "replay": f"graft check {wheel.name}.evidence.json",
        "claim": "Passed this gate. Not a statement that the package is free of vulnerabilities."}
    target = out / f"{wheel.name}.evidence.json"
    target.write_text(json.dumps(evidence, indent=1) + "\n")
    return wheel
