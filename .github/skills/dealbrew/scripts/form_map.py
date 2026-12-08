#!/usr/bin/env python3
"""Map a partner's CRM fields to the Unifyr Register Deal form.

The Unifyr form is captured from the live portal (labels, required flags, control
types, dropdown options) and saved in config.json under portal.form. Nothing here
invents Unifyr fields: until the form is captured, every command except
`capture` reports that the map is not ready.

Commands:
  check    show the mapping table and block if a required Unifyr field has no source or default
  capture  merge a captured form (JSON list) into config, keeping existing mappings
  diff     compare a fresh capture with the saved form; exit 3 if labels or options changed
  fill     turn extracted deals into per-deal form values (runs check first)
  preview  like fill, but print every Unifyr field and its value for each deal as tables

Captured form file: a JSON list, in form order, of
  {"label": "...", "required": true, "control": "text|textarea|date|number|select|search_select|radio|checkboxes",
   "options": ["..."], "constraints": {"minlength": 5, "maxlength": 100}}

portal.new_account_form holds the Request New Account modal the same way (fields with the same
mapping keys). fill produces its values for every deal; they are used only when the account
search finds no match and the partner confirms the request.

Mapping keys per form field (besides the captured label, required, control, options):
  source          normalized field or extra field_maps key that feeds the field
  multi, sources  checkbox groups: fields whose text is scanned with keyword_map
  keyword_map     {"phrase": "option"}; whole-word, case-insensitive, longest phrase first
  transform       "", upper, lower, integer, or date:<format>. The format uses the portal's
                  data-date-format tokens (yyyy, yy, MMMM, MMM, MM, M, dd, d; English month names),
                  or strftime codes when it contains "%"
  constraints     captured from the DOM: minlength, maxlength, pattern, min, max, date_format.
                  fill reports any value that breaks one, so the portal never has to reject it
  expand          {"CTO": "Chief Technology Officer"}: whole-word expansions applied only when the
                  value breaks a length constraint; the preview shows them for the partner to confirm
  offset_months   add N months to a YYYY-MM-DD value (agreement end = close date + N)
  value_map       {"crm value": "option"}
  default         used when the source is empty
  optional_fill   true: fill only when a value exists; an empty value does not block the deal even
                  if the portal marks the field required (used for # of Seats on Services deals)
  match           option_contains: pick the portal option that contains the value (an email);
                  search: type the value into a searchable select, pick only one confident match;
                  fill lists the search terms in order (name, name without legal suffixes, domain)
  options_from_portal  options are live portal data (user names); never saved, never diffed
  require_currency     money fields: block deals whose currency differs

Usage:
  python3 form_map.py check   --config config.json [--source salesforce]
  python3 form_map.py capture --config config.json --captured out/form.json [--write]
  python3 form_map.py diff    --config config.json --captured out/form.json
  python3 form_map.py fill    --config config.json --deals out/deals.json --out out/form_values.json
  python3 form_map.py preview --config config.json --deals out/deals.json [--out out/preview.md]
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_deals import NORMALIZED_FIELDS, field_map_for, load_config  # noqa: E402

PLACEHOLDER = "TO BE CAPTURED"
CAPTURED_KEYS = ("label", "required", "control", "options", "constraints")
LEGAL_SUFFIXES = {"incorporated", "inc", "llc", "ltd", "limited", "gmbh", "corp", "corporation", "co",
                  "company", "plc", "ag", "sa", "bv", "nv", "pty", "srl", "sas", "oy", "ab", "kk", "llp", "lp"}
DATE_TOKENS = re.compile(r"yyyy|yy|MMMM|MMM|MM|M|dd|d")
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]
TRANSFORMS = ("", "upper", "lower", "integer")
MATCHES = ("", "option_contains", "search")
PLACEHOLDER_OPTIONS = ("Please Select...",)


def form_of(cfg):
    return (cfg.get("portal") or {}).get("form") or {}


def is_captured(form):
    fields = form.get("fields") or []
    return bool(form.get("captured")) and bool(fields) and not any(
        not f.get("label") or f["label"].startswith(PLACEHOLDER) for f in fields)


def crm_field(cfg, source, key):
    if not key:
        return ""
    if key in ("source", "source_id"):
        return key
    return field_map_for(cfg, source).get(key, "")


def check(cfg, source):
    """Return (rows, errors, warnings). rows describe the mapping table."""
    form = form_of(cfg)
    errors, warnings, rows = [], [], []
    if not is_captured(form):
        errors.append("The Unifyr Register Deal form has not been captured yet. Run the capture step "
                      "(test-data/README.md) before mapping or filling.")
        return rows, errors, warnings
    _check_fields(form["fields"], cfg, source, "", rows, errors, warnings)
    acct = (cfg.get("portal") or {}).get("new_account_form") or {}
    if acct.get("fields"):
        _check_fields(acct["fields"], cfg, source, "Request New Account > ", rows, errors, warnings)
    else:
        warnings.append("portal.new_account_form is not set; a deal whose account is not found cannot be "
                        "requested as a new account")
    return rows, errors, warnings


def _check_fields(fields, cfg, source, prefix, rows, errors, warnings):
    defaults = cfg.get("defaults") or {}
    seen = set()
    for f in fields:
        label = prefix + f["label"]
        if label in seen:
            errors.append(f'"{label}": label appears twice in portal.form.fields')
        seen.add(label)
        default = f.get("default", "")
        keys = list(f.get("sources") or []) if f.get("multi") else [f["source"]] if f.get("source") else []
        key = ", ".join(keys)
        transform = f.get("transform", "")
        options = f.get("options") or []
        fmap = field_map_for(cfg, source)
        crms = []
        for k in keys:
            known = k in NORMALIZED_FIELDS or k in ("source", "source_id") or k in fmap
            crm = crm_field(cfg, source, k)
            if not known and f.get("optional_fill"):
                warnings.append(f'"{label}": optional; source "{k}" is not mapped, so the field is left blank')
            elif not known:
                errors.append(f'"{label}": source "{k}" is not a normalized field and is not in field_maps.{source}')
            elif not crm and default == "" and k not in defaults and not f.get("multi"):
                (errors if blocks_when_empty(f) and not f.get("multi") else warnings).append(
                    f'"{label}": source "{k}" has no {source} field in field_maps.{source} and no default')
            if crm:
                crms.append(crm)
        crm = ", ".join(crms)
        if f.get("multi") and keys and not crms and blocks_when_empty(f):
            errors.append(f'"{label}": none of {keys} is mapped in field_maps.{source}')
        if f.get("multi") and keys and not f.get("keyword_map"):
            errors.append(f'"{label}": checkbox group needs a keyword_map from CRM text to options')
        if f.get("match", "") not in MATCHES:
            errors.append(f'"{label}": unknown match "{f.get("match")}"')
        if blocks_when_empty(f) and not keys and default == "":
            errors.append(f'"{label}": required by Unifyr but has no source and no default')
        if transform and transform not in TRANSFORMS and not transform.startswith("date:"):
            errors.append(f'"{label}": unknown transform "{transform}"')
        portal_fmt = (f.get("constraints") or {}).get("date_format")
        if portal_fmt and transform != "date:" + portal_fmt:
            errors.append(f'"{label}": the portal expects dates as "{portal_fmt}"; set transform to "date:{portal_fmt}"')
        if options:
            mapped = list((f.get("value_map") or {}).values()) + list((f.get("keyword_map") or {}).values())
            bad = [v for v in mapped + ([default] if default else []) if v not in options]
            if bad:
                errors.append(f'"{label}": {bad} not among the captured options')
        if f.get("control") == "select" and key and not f.get("value_map") and not f.get("match"):
            warnings.append(f'"{label}": dropdown with no value_map; CRM values must match an option exactly')
        how = []
        if transform:
            how.append(f"transform {transform}")
        if f.get("value_map"):
            how.append(f"value map ({len(f['value_map'])})")
        if f.get("keyword_map"):
            how.append(f"keywords ({len(f['keyword_map'])})")
        if f.get("offset_months"):
            how.append(f"+{f['offset_months']} months")
        if f.get("match") == "option_contains":
            how.append("pick the portal user whose option contains it")
        elif f.get("match") == "search":
            how.append("search, select one confident match")
        if default != "":
            how.append(f"default {default!r}")
        rows.append({"label": label, "required": bool(f.get("required")), "control": f.get("control", ""),
                     "source": key, "crm_field": crm or ("(default)" if default != "" else "(none)"),
                     "how": ", ".join(how)})


def render(rows):
    out = ["| Unifyr field | Required | Normalized field | Your CRM field | Transform / default |",
           "|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['label']} | {'yes' if r['required'] else 'no'} | {r['source'] or '-'} | "
                   f"{r['crm_field']} | {r['how'] or '-'} |")
    return "\n".join(out)


def _validate_captured(captured):
    if not isinstance(captured, list) or not captured:
        raise ValueError("captured form must be a non-empty JSON list")
    for f in captured:
        if not isinstance(f, dict) or not f.get("label"):
            raise ValueError("every captured field needs a label")
    empty = {"options": [], "control": "", "constraints": {}}
    return [{k: f.get(k) or empty.get(k) if k in empty else f.get(k) for k in CAPTURED_KEYS}
            for f in captured]


def capture(cfg, captured, today=None):
    """Merge a captured form into cfg. Keeps mappings for labels that still exist."""
    captured = _validate_captured(captured)
    form = form_of(cfg)
    old = {f.get("label"): f for f in form.get("fields") or [] if f.get("label")
           and not f["label"].startswith(PLACEHOLDER)}
    fields = []
    for c in captured:
        prev = old.get(c["label"], {})
        mapping = {k: v for k, v in prev.items() if k not in CAPTURED_KEYS}
        mapping = mapping or {"source": "", "transform": "", "value_map": {}, "default": ""}
        if mapping.get("options_from_portal"):
            c["options"] = []
        fields.append({**c, **mapping})
    removed = sorted(set(old) - {c["label"] for c in captured})
    cfg.setdefault("portal", {})["form"] = {
        "captured": True, "captured_on": today or datetime.now().strftime("%Y-%m-%d"), "fields": fields}
    return cfg, removed


def diff(cfg, captured):
    captured = _validate_captured(captured)
    saved = {f["label"]: f for f in form_of(cfg).get("fields") or [] if f.get("label")}
    fresh = {f["label"]: f for f in captured}
    changes = [f'added: "{k}"' for k in fresh if k not in saved]
    changes += [f'removed: "{k}"' for k in saved if k not in fresh]
    for k in fresh.keys() & saved.keys():
        for attr in ("required", "control", "options", "constraints"):
            a, b = saved[k].get(attr), fresh[k].get(attr)
            if attr == "constraints":
                a, b = a or {}, b or {}
            if attr == "options":
                if saved[k].get("options_from_portal"):
                    continue
                a, b = sorted(a or []), sorted(b or [])
            if a != b:
                changes.append(f'changed: "{k}" {attr} {a!r} -> {b!r}')
    return changes


def _add_months(iso, months):
    d = datetime.strptime(iso, "%Y-%m-%d")
    y, m = divmod(d.month - 1 + int(months), 12)
    for day in (d.day, 30, 29, 28):
        try:
            return d.replace(year=d.year + y, month=m + 1, day=day).strftime("%Y-%m-%d")
        except ValueError:
            continue


def _keywords(f, deal):
    text = " ".join(str(deal.get(k) or "") for k in f.get("sources") or []).lower()
    picked = []
    for phrase, option in sorted((f.get("keyword_map") or {}).items(), key=lambda kv: -len(kv[0])):
        pattern = r"(?<![a-z0-9])" + re.escape(phrase.lower()) + r"(?![a-z0-9])"
        if re.search(pattern, text):
            text = re.sub(pattern, " | ", text)
            if option not in picked:
                picked.append(option)
    options = f.get("options") or []
    return sorted(picked, key=lambda o: options.index(o) if o in options else len(options))


def format_date(iso, fmt):
    """Format a YYYY-MM-DD value with portal tokens (MMM d, yyyy) or, if fmt has "%", strftime."""
    d = datetime.strptime(iso, "%Y-%m-%d")
    if "%" in fmt:
        return d.strftime(fmt)
    parts = {"yyyy": f"{d.year:04d}", "yy": f"{d.year % 100:02d}", "MMMM": MONTHS[d.month - 1],
             "MMM": MONTHS[d.month - 1][:3], "MM": f"{d.month:02d}", "M": str(d.month),
             "dd": f"{d.day:02d}", "d": str(d.day)}
    return DATE_TOKENS.sub(lambda m: parts[m.group(0)], fmt)


def account_search_terms(name, domain=""):
    """Ordered, de-duplicated search terms for the portal's account search, which matches a
    substring of the saved name and treats capitalization unreliably. In order: the name, the
    name in UPPERCASE, the name without legal suffixes, that in UPPERCASE, the name without any
    punctuation, that in UPPERCASE, its first two distinctive words, then the bare website domain.
    The skill stops at the first term that finds the account."""
    terms = []
    name = (name or "").strip()
    if name:
        words = re.sub(r"[^\w\s&-]", " ", name).split()
        while words and words[-1].lower().strip(".") in LEGAL_SUFFIXES:
            words.pop()
        stripped = " ".join(words)
        bare = " ".join(re.sub(r"[^\w\s]", " ", stripped).split())
        lead = [w for w in bare.split() if w.lower() not in {"the", "a", "an"}][:2]
        terms += [name, name.upper(), stripped, stripped.upper(), bare, bare.upper()]
        if len(lead) == 2 and len(bare.split()) > 2:
            terms.append(" ".join(lead))
    host = re.sub(r"^[a-z]+://", "", (domain or "").strip().lower()).split("/")[0]
    host = host[4:] if host.startswith("www.") else host
    if host:
        terms.append(host)
    out = []
    for t in terms:
        if t and t not in out:
            out.append(t)
    return out


def constraint_problems(label, value, constraints):
    c = constraints or {}
    if value in ("", []) or isinstance(value, list):
        return []
    v, out = str(value), []
    lo, hi = c.get("minlength"), c.get("maxlength")
    if lo is not None and len(v) < int(lo) or hi is not None and len(v) > int(hi):
        out.append(f'"{label}": "{v}" must be {lo or 0} to {hi or "any"} characters')
    if c.get("pattern") and not re.fullmatch(c["pattern"], v):
        out.append(f'"{label}": "{v}" does not match the portal pattern {c["pattern"]}')
    for bound, ok in (("min", lambda x, b: x >= b), ("max", lambda x, b: x <= b)):
        if c.get(bound) is not None:
            try:
                if not ok(float(v), float(c[bound])):
                    out.append(f'"{label}": {v} is outside the portal {bound} {c[bound]}')
            except ValueError:
                out.append(f'"{label}": "{v}" is not a number')
    return out


def _expand(f, value):
    """Expand abbreviations (CTO) only when the value breaks a length constraint."""
    c = f.get("constraints") or {}
    if not value or not f.get("expand") or not constraint_problems("", value, {k: c.get(k) for k in
                                                                                ("minlength", "maxlength")}):
        return value
    for short, long_ in sorted(f["expand"].items(), key=lambda kv: -len(kv[0])):
        value = re.sub(r"(?<![A-Za-z0-9])" + re.escape(short) + r"(?![A-Za-z0-9])", long_, value,
                       flags=re.IGNORECASE)
    return value


def _apply(f, deal):
    if f.get("multi"):
        return _keywords(f, deal) or ([f["default"]] if f.get("default") else [])
    key = f.get("source", "")
    value = str(deal.get(key) or "" if key else "").strip()
    vmap = {str(k).lower(): v for k, v in (f.get("value_map") or {}).items()}
    if value and value.lower() in vmap:
        value = vmap[value.lower()]
    if value in PLACEHOLDER_OPTIONS:
        value = ""
    if value == "":
        value = str(f.get("default", ""))
    if value and f.get("offset_months"):
        value = _add_months(value, f["offset_months"])
    t = f.get("transform", "")
    if value and t == "upper":
        value = value.upper()
    elif value and t == "lower":
        value = value.lower()
    elif value and t == "integer":
        value = str(int(round(float(value.replace(",", "")))))
    elif value and t.startswith("date:"):
        value = format_date(value, t[5:])
    return _expand(f, value)


def blocks_when_empty(f):
    return bool(f.get("required")) and not f.get("optional_fill")


def _fill_fields(fields, deal, problems):
    values = []
    for f in fields:
        try:
            value = _apply(f, deal)
        except ValueError as exc:
            value = ""
            problems.append(f'"{f["label"]}": could not transform: {exc}')
        if blocks_when_empty(f) and value in ("", []):
            problems.append(f'"{f["label"]}": required but empty')
        for v in value if isinstance(value, list) else [value] if value else []:
            if f.get("options") and v not in f["options"]:
                problems.append(f'"{f["label"]}": "{v}" is not an option; add it to value_map')
        problems.extend(constraint_problems(f["label"], value, f.get("constraints")))
        cur = f.get("require_currency")
        if cur and str(deal.get("currency") or cur).upper() != cur.upper():
            problems.append(f'"{f["label"]}": deal currency is {deal.get("currency")}, the form wants {cur}; '
                            "convert the amount with the partner")
        entry = {"label": f["label"], "control": f.get("control", ""), "value": value,
                 "required": bool(f.get("required")), "optional_fill": bool(f.get("optional_fill")),
                 "match": f.get("match", "")}
        raw = str(deal.get(f.get("source", "")) or "").strip()
        if f.get("expand") and raw and value != raw and raw.lower() not in {
                str(k).lower() for k in (f.get("value_map") or {})}:
            entry["expanded_from"] = raw
        if f.get("match") == "search":
            entry["search_terms"] = account_search_terms(value, deal.get("customer_domain", ""))
        values.append(entry)
    return values


def fill(cfg, deals):
    form = form_of(cfg)
    acct = ((cfg.get("portal") or {}).get("new_account_form") or {}).get("fields") or []
    out = []
    for deal in deals:
        problems, acct_problems = [], []
        values = _fill_fields(form["fields"], deal, problems)
        item = {"source_id": deal.get("source_id"), "deal_name": deal.get("deal_name"),
                "github_flag": deal.get("github_flag"), "fields": values, "problems": problems}
        if acct:
            item["new_account"] = {"fields": _fill_fields(acct, deal, acct_problems),
                                   "problems": acct_problems}
        out.append(item)
    return out


def new_account_problems(item, account_class):
    """Request New Account gaps that matter for this deal.

    The preview never blocks on account fields. Only after the account lookup classifies the deal as
    "new account" do its missing or invalid Request New Account values need the partner's input.
    """
    if account_class != "new account":
        return []
    return list((item.get("new_account") or {}).get("problems") or [])


def render_preview(result):
    """Markdown: one table per deal listing every Unifyr field and the value that would be entered."""
    notes = {"option_contains": "select the portal user whose option contains this",
             "search": "search; select only one confident match, else ask"}
    out = []
    for d in result:
        out += [f"### {d['deal_name']} ({d['source_id']}, flag {d.get('github_flag') or '-'})", "",
                "| Unifyr field | Value | Note |", "|---|---|---|"]
        for v in d["fields"]:
            value = "; ".join(v["value"]) if isinstance(v["value"], list) else v["value"]
            note = notes.get(v.get("match"), "")
            if v.get("search_terms"):
                note = "search in order: " + " / ".join(v["search_terms"]) + "; partner confirms a candidate"
            if v.get("expanded_from"):
                note = f'expanded from "{v["expanded_from"]}"; confirm'
            if v.get("optional_fill") and value == "":
                note = "optional; left blank (ask the partner only if the portal rejects it)"
            elif v.get("required") and value == "":
                note = "MISSING (required)"
            label = v["label"] + (" *" if v.get("required") else "")
            out.append(f"| {label} | {value.replace('|', '/') or '-'} | {note} |")
        out += ["", ("Blocked: " + "; ".join(d["problems"])) if d["problems"] else "Ready to fill.", ""]
        acct = d.get("new_account")
        if acct:
            out += ["Request New Account (needed only if a new account is requested; does not block "
                    "this deal):", "",
                    "| Field | Value |", "|---|---|"]
            for v in acct["fields"]:
                label = v["label"] + (" *" if v.get("required") else "")
                value = v["value"] or ("missing; needed only if a new account is requested"
                                       if v.get("required") else "-")
                out.append(f"| {label} | {str(value).replace('|', '/')} |")
            out += ["", ("Needed only if a new account is requested: " + "; ".join(acct["problems"]))
                    if acct["problems"] else "New account request ready if needed.", ""]
    return "\n".join(out)


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["check", "capture", "diff", "fill", "preview"])
    parser.add_argument("--config", required=True)
    parser.add_argument("--source", choices=["csv", "hubspot", "salesforce"])
    parser.add_argument("--captured", help="captured form JSON (capture, diff)")
    parser.add_argument("--write", action="store_true", help="capture: save into the config file")
    parser.add_argument("--deals", help="extract_deals.py output (fill)")
    parser.add_argument("--out", help="fill: write form values here (default: stdout)")
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    source = args.source or cfg.get("source", "csv")

    if args.command == "capture":
        cfg, removed = capture(cfg, _load_json(args.captured))
        text = json.dumps(cfg, indent=2) + "\n"
        if args.write:
            with open(args.config, "w", encoding="utf-8") as fh:
                fh.write(text)
            print(f"saved {len(cfg['portal']['form']['fields'])} form fields to {args.config}", file=sys.stderr)
        else:
            print(text)
        if removed:
            print("mappings dropped for labels no longer on the form: " + ", ".join(removed), file=sys.stderr)
        return
    if args.command == "diff":
        changes = diff(cfg, _load_json(args.captured))
        print("\n".join(changes) if changes else "form matches the saved map")
        sys.exit(3 if changes else 0)

    rows, errors, warnings = check(cfg, source)
    if args.command == "check" or errors:
        if rows:
            print(render(rows))
        for w in warnings:
            print(f"warning: {w}", file=sys.stderr)
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        if errors:
            sys.exit("form map is not ready; fix the errors above before filling any form")
        return
    deals = _load_json(args.deals)
    deals = deals.get("ready", []) if isinstance(deals, dict) else deals
    result = fill(cfg, deals)
    text = render_preview(result) if args.command == "preview" else json.dumps(result, indent=2)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    else:
        print(text)
    blocked = sum(1 for d in result if d["problems"])
    print(f"deals={len(result)} ready_to_fill={len(result) - blocked} blocked={blocked}", file=sys.stderr)


if __name__ == "__main__":
    main()
