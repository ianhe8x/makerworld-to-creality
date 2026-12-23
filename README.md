# makerworld-to-creality

A Claude Code skill that downloads MakerWorld (Bambu Handy) models and converts their 3MF projects to Creality printer settings (K2 Pro by default).

## Install

```bash
git clone https://github.com/ianhe8x/makerworld-to-creality
cp -R makerworld-to-creality/makerworld-to-creality ~/.claude/skills/
```

## Use the script alone

Requires Creality Print. Tested with 7.3.4 on macOS, K2 Pro 0.4 mm nozzle, PLA and PETG projects.

```bash
python3 -I makerworld-to-creality/scripts/convert_3mf.py --brim auto_brim model.3mf
```
