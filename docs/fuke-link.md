# Weight-only link for Fuke's recognition

Runs on the station PC, offline. Fuke's program sends the part number it recognised; this answers with a
verdict from the sheet's part number, the CAD weight and the scale. The outline check joins when the LED panel arrives.

## Start (station PC, in `kimuraphase2`)

```
.venv\Scripts\python -m cadcheck.cli link --cad-dir C:\kimura\levelB\cad --step-g 10
```
Add `--scale-port COM3` when the scale is on USB (A&D-style serial), `--lan` if Fuke's program runs on another PC.
Check: open http://localhost:8770/health

## Call it from Fuke's program (Python, no extra packages)

```python
import json, urllib.request

def cad_check(sheet_pn, recognized_pn, weight_g=None):
    body = {"sheet": sheet_pn, "recognized": recognized_pn}
    if weight_g is not None:
        body["weight_g"] = weight_g          # leave out when the scale is connected to the link
    req = urllib.request.Request("http://localhost:8770/check", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=5))

r = cad_check("SH-101", "SH-101", 401.9)
print(r["verdict"], r["reasons"])          # OK / HOLD / STOP and why
```

## Answer

`verdict` OK / HOLD / STOP, `reasons` (text), `expected_g`, `tolerance_g`, `deviation_g`, `also_fits` (other parts
whose CAD weight also fits). Rules and tolerance: see the top of `src/cadcheck/link.py`.
Every call is logged to `out/link_log.csv` on the station PC.

## Without coding

```
.venv\Scripts\python -m cadcheck.cli weigh --cad-dir C:\kimura\levelB\cad --sheet <sheet PN> --recognized <Fuke's PN> --weight <g>
```
