#!/usr/bin/env python3
"""Report which onboarding steps are done for a config, so the agent knows where to resume.

Prints JSON: {"complete": bool, "next_step": "...", "steps": [{"step", "done", "detail"}]}.
Only checks that credential environment variables are set; it never reads or prints them.

Usage:
  python3 setup_check.py --config config.json
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_deals import DEFAULT_REQUIRED, field_map_for, load_config  # noqa: E402
import form_map  # noqa: E402

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = ("csv", "hubspot", "salesforce")


def status(cfg, env=os.environ):
    steps = []

    def add(step, done, detail=""):
        steps.append({"step": step, "done": bool(done), "detail": detail})

    source = cfg.get("source")
    add("source", source in SOURCES,
        f"source is {source!r}" if source in SOURCES else "choose csv, hubspot, or salesforce")
    if source in SOURCES:
        fmap = field_map_for(cfg, source)
        missing = [k for k in cfg.get("required_fields", DEFAULT_REQUIRED)
                   if not fmap.get(k) and k not in (cfg.get("defaults") or {})]
        add("crm_fields", not missing, "missing: " + ", ".join(missing) if missing else "required fields mapped")
        if source == "csv":
            path = (cfg.get("csv") or {}).get("path")
            add("connection", True, f"CSV file per run (default {path})" if path else "CSV file given each run")
        else:
            sect = cfg.get(source) or {}
            names = [sect.get("token_env", "HUBSPOT_ACCESS_TOKEN" if source == "hubspot" else "SF_ACCESS_TOKEN")]
            if source == "salesforce":
                names.append(sect.get("instance_url_env", "SF_INSTANCE_URL"))
            unset = [n for n in names if not env.get(n)]
            add("connection", not unset, "set in this shell: " + ", ".join(unset) if unset else "credentials set")
    milestone = cfg.get("milestone") or {}
    detail = f'{milestone.get("field")} in {milestone.get("values")}'
    try:
        with open(os.path.join(SKILL, "config.example.json"), encoding="utf-8") as fh:
            if {k: v for k, v in milestone.items() if k != "_comment"} == {
                    k: v for k, v in json.load(fh)["milestone"].items() if k != "_comment"}:
                detail += " (same as config.example.json; confirm it fits your CRM)"
    except (OSError, KeyError, ValueError):
        pass
    add("milestone", milestone.get("field") and milestone.get("values"),
        detail if milestone.get("field") and milestone.get("values") else "not set")
    rows, errors, _ = form_map.check(cfg, source if source in SOURCES else "csv")
    captured = form_map.is_captured(form_map.form_of(cfg))
    add("unifyr_form", captured and not errors,
        "mapped" if captured and not errors else
        "form not captured; re-capture it (SKILL.md Setup step 3)" if not captured else f"{len(errors)} mapping errors")
    pending = [s for s in steps if not s["done"]]
    return {"complete": not pending, "next_step": pending[0]["step"] if pending else "", "steps": steps}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", required=True)
    args = parser.parse_args(argv)
    if not os.path.exists(args.config):
        print(json.dumps({"complete": False, "next_step": "create_config", "steps": []}, indent=2))
        return
    print(json.dumps(status(load_config(args.config)), indent=2))


if __name__ == "__main__":
    main()
