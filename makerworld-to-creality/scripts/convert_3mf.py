#!/usr/bin/env python3
"""Convert Bambu Lab 3MF projects to Creality printer presets.

Writes <name>_<printer>.3mf next to each source file. Sources are never modified.
"""
import argparse
import json
import math
import re
import zipfile
from pathlib import Path

DEFAULT_PROFILES = "/Applications/Creality Print.app/Contents/Resources/profiles/Creality"
PLATE_GAP = 1.2  # plate grid stride = bed size * 1.2 (OrcaSlicer family)
SETTINGS = "Metadata/project_settings.config"
META_KEYS = {"type", "name", "from", "instantiation", "inherits", "setting_id", "filament_id",
             "compatible_printers", "compatible_prints", "include", "version", "is_custom_defined"}
# Design intent that may come from a Bambu preset default, so it is not listed as an override.
ALWAYS_KEEP = ("enable_support", "support_type")


def load_presets(folder):
    presets = {}
    for path in folder.rglob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        presets[data.get("name", path.stem)] = data
    return presets


def resolve(presets, name):
    """Flatten a preset's inheritance chain."""
    if name not in presets:
        raise SystemExit(f"Preset not found: {name}")
    preset = presets[name]
    merged = resolve(presets, preset["inherits"]) if preset.get("inherits") else {}
    for include in preset.get("include", []):
        merged.update(presets[include])
    merged.update(preset)
    return merged


def bed_width(area):
    points = area.split(",") if isinstance(area, str) else area
    xs = [float(point.split("x")[0]) for point in points]
    return max(xs) - min(xs)


def grid_columns(plates):
    root = math.sqrt(plates)
    return round(root) + (1 if root > round(root) else 0)


def build_settings(old, args):
    suffix = f"@{args.printer} {args.nozzle} nozzle"
    printer = f"{args.printer} {args.nozzle} nozzle"
    process_name = f"{args.process} {suffix}"
    filament_presets = load_presets(args.profiles / "filament")
    filament_names = [f"Generic {kind} {suffix}" for kind in old["filament_type"]]
    filaments = [resolve(filament_presets, name) for name in filament_names]
    machine = resolve(load_presets(args.profiles / "machine"), printer)
    process = resolve(load_presets(args.profiles / "process"), process_name)

    new = {k: v for k, v in {**machine, **process}.items() if k not in META_KEYS}
    for key in set().union(*filaments) - META_KEYS:
        values = []
        for preset in filaments:
            value = preset.get(key, old.get(key, ""))
            values.append(value[0] if isinstance(value, list) else value)
        new[key] = values

    overrides = {k for k in old["different_settings_to_system"][0].split(";") if k}
    overrides |= {k for k in ALWAYS_KEEP if k in old and old[k] != new.get(k)}
    for key in overrides:
        new[key] = old[key]
    if args.brim:
        new["brim_type"] = args.brim
        overrides.discard("brim_type")
        if args.brim != process.get("brim_type"):
            overrides.add("brim_type")

    for key in ("filament_colour", "flush_volumes_matrix", "flush_volumes_vector",
                "flush_multiplier", "enable_prime_tower"):
        if key in old:
            new[key] = old[key]
    new["curr_bed_type"] = args.bed_type
    new.update({
        "name": "project_settings",
        "from": "project",
        "version": old.get("version", ""),
        "printer_model": args.printer,
        "printer_settings_id": printer,
        "print_settings_id": process_name,
        "filament_settings_id": filament_names,
        "nozzle_diameter": machine["nozzle_diameter"],
        "different_settings_to_system": [";".join(sorted(overrides))] + [""] * (len(filament_names) + 1),
        "inherits_group": [""] * (len(filament_names) + 2),
    })
    return new, sorted(overrides)


def convert(source, args):
    target = source.with_name(f"{source.stem}_{args.printer.split(' ', 1)[-1].replace(' ', '')}.3mf")
    if target.exists() and not args.force:
        raise SystemExit(f"{target.name} already exists; pass --force to replace it")

    with zipfile.ZipFile(source) as zin:
        old = json.loads(zin.read(SETTINGS))
        new, overrides = build_settings(old, args)
        old_bed, new_bed = bed_width(old["printable_area"]), bed_width(new["printable_area"])
        shift = (new_bed - old_bed) / 2
        for key in ("wipe_tower_x", "wipe_tower_y"):
            if key in old:
                new[key] = [str(float(v) + shift) for v in old[key]]
        plates = zin.read("Metadata/model_settings.config").decode().count("<plate>")
        columns = grid_columns(plates)

        def move(match):
            values = match.group(2).split()
            x, y = float(values[9]), float(values[10])
            column = math.floor(x / (old_bed * PLATE_GAP))
            row = -math.floor(y / (old_bed * PLATE_GAP))
            if not (0 <= column < columns and row >= 0):
                raise SystemExit(f"{source.name}: object outside the plate grid at ({x}, {y})")
            values[9] = f"{x + column * (new_bed - old_bed) * PLATE_GAP + shift:.9g}"
            values[10] = f"{y - row * (new_bed - old_bed) * PLATE_GAP + shift:.9g}"
            return match.group(1) + " ".join(values) + '"'

        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                name, data = info.filename, zin.read(info)
                # Drop Bambu slicing results and embedded Bambu presets.
                if name == "Metadata/slice_info.config" or re.match(r"Metadata/\w+_settings_\d+\.config", name):
                    continue
                if name == SETTINGS:
                    data = json.dumps(new, indent=4, ensure_ascii=False).encode()
                elif name == "Metadata/model_settings.config":
                    # The app remembers a bed type per printer, so set it on every plate.
                    text = re.sub(r'\s*<metadata key="bed_type" value="[^"]*"/>', "", data.decode())
                    tag = f'<plate>\n    <metadata key="bed_type" value="{args.bed_type}"/>'
                    data = text.replace("<plate>", tag).encode()
                elif name == "3D/3dmodel.model":
                    head, sep, build = data.decode().partition("<build")
                    build = re.sub(r'(<item [^>]*?transform=")([^"]+)"', move, build)
                    data = (head + sep + build).encode()
                zout.writestr(name, data)

    print(f"{target.name}: {old.get('printer_model')} -> {args.printer}, "
          f"filament {old['filament_type']}, plates {plates}")
    print("  kept from source:", {k: new[k] for k in overrides})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--printer", default="Creality K2 Pro")
    parser.add_argument("--nozzle", default="0.4")
    parser.add_argument("--process", default="0.20mm Standard")
    parser.add_argument("--bed-type", default="Textured PEI Plate")
    parser.add_argument("--brim", help="override brim_type, e.g. auto_brim")
    parser.add_argument("--profiles", type=Path, default=Path(DEFAULT_PROFILES))
    parser.add_argument("--force", action="store_true", help="replace existing output")
    args = parser.parse_args()
    for source in args.files:
        convert(source, args)


if __name__ == "__main__":
    main()
