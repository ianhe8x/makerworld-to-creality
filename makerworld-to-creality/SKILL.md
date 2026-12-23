---
name: makerworld-to-creality
description: Download models from MakerWorld / Bambu Handy share links and convert Bambu Lab 3MF projects to Creality printer settings (K2 Pro by default). Use when the user gives a makerworld.com link to download, or wants a Bambu 3MF adapted for a Creality printer or Creality Print.
---

# MakerWorld to Creality

## 1. Download the 3MF

Bambu Handy share links look like `https://makerworld.com/models/<id>?appSharePlatform=copy`.

1. Open the link in a browser. Downloading requires a MakerWorld login: ask the user to sign in themselves.
2. A model can have several print profiles. Take the default (most printed) one unless the user's printer calls for another, and tell the user what you skipped.
3. Click **Download 3MF**. The file usually lands in the Downloads folder; check there before clicking again.
4. Verify with `unzip -tq <file>`.

## 2. Convert

Requires Creality Print installed (its bundled presets are used).

```bash
python3 -I scripts/convert_3mf.py --brim auto_brim ~/Downloads/model.3mf
```

Run `--help` for `--printer`, `--nozzle`, `--process`, `--bed-type` and `--profiles` (needed outside macOS). Output is a new `<name>_<printer>.3mf`; the source stays untouched. Drop `--brim` to keep the designer's brim.

The script swaps in Creality machine, process and `Generic <type>` filament presets, keeps the designer's overrides, colours and support type, moves objects to the new bed size, and sets the bed type on every plate.

## 3. Check with the user

- Filament type in the file may differ from the one shown on the model page. Say which one the file uses.
- Some designer values are Bambu preset defaults rather than overrides (top/bottom layers, support angle and gap) and now follow Creality defaults.
- A brim override replaces designer-painted brim ears.
- Ask the user to open the file in Creality Print and slice. Command-line slicing produced no output in testing.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| "Cool plate is not recommended for PETG" | The app remembers a bed type per printer and overrides the project | Per-plate `bed_type` (done by the script), or change the plate type in the app |
| Tree supports became normal | Tree was a Bambu preset default, not listed as an override | The script always carries `support_type` |
| Objects off their plate | Plate grid stride depends on bed size | The script re-positions every object |

## Optional: print schedule

Read per-plate times from the model page (`__NEXT_DATA__` → `design.instances[].plates[].prediction`, in seconds) or from the user's slicer. Put the longest plates overnight and group plates by filament to reduce swaps. MakerWorld times are Bambu estimates; say so.
