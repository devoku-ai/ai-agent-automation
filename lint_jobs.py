#!/usr/bin/env python3
"""Check job specs for the parts an unattended agent needs before it runs.

An automated agent job should say when it starts, what it may touch, which rules it
follows, which models it uses, when it stops, who checks it and where it reports.
This script flags any job that leaves one out and warns about timing that cannot work.

Usage:
  python lint_jobs.py jobs.example.json
Exit code is 1 when any job has an error.
"""
import json
import sys

REQUIRED = ["name", "agent", "trigger", "tools", "rules", "models", "stop_when", "supervisor", "report"]


def lint(job):
    errors, warnings = [], []
    for key in REQUIRED:
        if job.get(key) in (None, "", [], {}):
            errors.append("missing " + key)
    trigger = job.get("trigger") or {}
    if trigger and not ("every_minutes" in trigger or "daily_at" in trigger):
        errors.append("trigger needs every_minutes or daily_at")
    if job.get("supervisor") and "check_every_minutes" not in job["supervisor"]:
        errors.append("supervisor needs check_every_minutes")
    models = job.get("models") or {}
    if models and "primary" not in models:
        errors.append("models needs a primary")
    if models and "backup" not in models:
        warnings.append("no backup model, a provider outage stops the job")
    every = trigger.get("every_minutes")
    duration = job.get("duration_minutes", 1)
    if every and duration >= every:
        warnings.append("duration %s min is not below the %s min interval, so runs will be skipped" % (duration, every))
    check = (job.get("supervisor") or {}).get("check_every_minutes", 0)
    if check and check < duration:
        warnings.append("supervisor checks more often than a run lasts")
    if len(job.get("rules") or []) == 1:
        warnings.append("only one rule written down")
    return errors, warnings


def main(argv=None):
    path = (argv or sys.argv[1:])[0]
    with open(path, encoding="utf8") as handle:
        jobs = json.load(handle)["jobs"]
    failed = False
    for job in jobs:
        errors, warnings = lint(job)
        status = "FAIL" if errors else ("WARN" if warnings else "OK")
        failed = failed or bool(errors)
        print("%-4s %s" % (status, job.get("name", "(unnamed)")))
        for item in errors:
            print("       error: " + item)
        for item in warnings:
            print("       warning: " + item)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
