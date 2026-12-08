"""Classify all 948 symbols (engine/symbols/div*.js, read via extract_meta.js -> meta_all.json) into
physical (one product, needs a spec sheet), assembly (several products or a system), or not_physical
(annotation, work area, run or area measured on plan). Rules are applied in order. Each record keeps the rule
that decided it so Gabriel can override any line. Output: classification.json."""
import json, re, collections
M = json.load(open("/tmp/symbols-pilot/src/meta_all.json"))
ASSEMBLY = re.compile(r"\b(system|switchgear|switchboard|substation|panelboard|panel|motor control|bank|array|stair|"
    r"partition|compartment|falsework|shelving unit|workstation|lunch|welfare|site toilet|kitchen hood|pump set|"
    r"air handling|chiller|cooling tower|rooftop unit|make-up air|condensing unit|vrf outdoor|generator|generating set|"
    r"ups|transfer|manhole|catch basin|vault|headwall|equipment rack|video wall|storage tank|door assembly|elevator|"
    r"lift|escalator|moving walk|controller cabinet|station|structure|frame|tower|pedestal|docking)\b", re.I)
# Single products whose names hit the assembly words: access panel, pull station, eyewash station, intercom station,
# patch panel, thermostat, first-aid kit, pushbutton station, CT and terminal cabinets, lighting control panel,
# transfer switches and packaged generator (one catalogue number each).
SINGLE = {"08-accesspanel", "28-pull", "22-eyewash", "27-intercom", "27-patchpanel", "25-tstat", "01-firstaid",
          "26-pbstation", "26-elevdisc", "26-shorepower", "26-gendock", "26-ctcab", "26-termcab", "26-lcp", "26-ats", "26-mts", "26-genencl"}
FORCE_ASSEMBLY = {"26-isopanel", "26-unitsub", "26-mcc", "21-sprinrack"}
out = {}
for k, v in M.items():
    bk, m, nm = v.get("buyKind"), v.get("m"), v.get("name", "")
    if m == "ann" or bk == "notation": c, why = "not_physical", "annotation or notation (m=ann or buyKind=notation)"
    elif bk == "work": c, why = "not_physical", "work activity or area mark (buyKind=work)"
    elif m in ("ln", "ar"): c, why = "not_physical", ("run" if m == "ln" else "area") + f" measured on plan (m={m}), a material sample render is possible later"
    elif k in FORCE_ASSEMBLY: c, why = "assembly", "named system of several products (manual list)"
    elif k in SINGLE: c, why = "physical", "single catalogue product despite an assembly word in the name (manual list)"
    elif bk == "plant": c, why = "assembly", "plant item (buyKind=plant)"
    elif ASSEMBLY.search(nm): c, why = "assembly", "name names a system or multi-product assembly"
    else: c, why = "physical", "point product (m=pt, buyKind=product)"
    out[k] = {"div": v["div"], "name": nm, "class": c, "rule": why, "m": m, "buyKind": bk, "group": v.get("group")}
counts = collections.defaultdict(collections.Counter)
for k, r in out.items(): counts[r["div"]][r["class"]] += 1
tot = collections.Counter(r["class"] for r in out.values())
res = {"_doc": __doc__, "_counts_total": dict(tot), "_counts_by_division": {d: dict(c) for d, c in sorted(counts.items())},
       "not_physical_list": sorted(k for k, r in out.items() if r["class"] == "not_physical"), "symbols": out}
json.dump(res, open("/tmp/symbols-pilot/src/classification.json", "w"), indent=1)
print(len(out), dict(tot))
print(" ".join(f"{d}:{c['physical']}/{c['assembly']}/{c['not_physical']}" for d, c in sorted(counts.items())))
