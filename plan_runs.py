#!/usr/bin/env python3
"""Plan what a set of automated agent jobs will really do over a time window.

Reads jobs.json, lays every trigger on a minute grid and applies one rule: a trigger
that fires while its agent is still busy is skipped. Then it adds up runs, busy time,
tokens and cost, adds the expected cost of failed runs that resume from the point of
failure, and splits one shared computer between the agents that live on it.

No model is called. Standard library only.

Usage:
  python plan_runs.py jobs.example.json
  python plan_runs.py jobs.example.json --hours 24 --computer-cost 60
  python plan_runs.py jobs.example.json --fail-rate 0.1 --resume-fraction 0.4
  python plan_runs.py jobs.example.json --timeline
"""
import argparse
import json
import sys

MINUTES_PER_DAY = 24 * 60


def parse_clock(text):
    hour, minute = text.split(":")
    return int(hour) * 60 + int(minute)


def trigger_minutes(trigger, window):
    """Return every minute inside the window at which a trigger fires."""
    if "every_minutes" in trigger:
        step = int(trigger["every_minutes"])
        if step <= 0:
            raise ValueError("every_minutes must be above zero")
        first = int(trigger.get("start_minute", 0))
        return list(range(first, window, step))
    if "daily_at" in trigger:
        at = parse_clock(trigger["daily_at"])
        return list(range(at, window, MINUTES_PER_DAY))
    raise ValueError("trigger needs every_minutes or daily_at")


def plan(jobs, hours=24):
    window = int(hours * 60)
    events = []
    for order, job in enumerate(jobs):
        for minute in trigger_minutes(job["trigger"], window):
            events.append((minute, order))
    events.sort()

    busy_until = {}
    stats = {job["name"]: {"scheduled": 0, "started": 0, "skipped": 0, "busy_minutes": 0} for job in jobs}
    timeline = []

    for minute, order in events:
        job = jobs[order]
        agent = job["agent"]
        row = stats[job["name"]]
        row["scheduled"] += 1
        if minute < busy_until.get(agent, 0):
            row["skipped"] += 1
            timeline.append((minute, job["name"], "skipped"))
            continue
        duration = int(job.get("duration_minutes", 1))
        busy_until[agent] = minute + duration
        row["started"] += 1
        row["busy_minutes"] += min(duration, window - minute)
        timeline.append((minute, job["name"], "started"))
    return stats, timeline, window


def run_tokens(job, started, fail_rate=0.0, resume_fraction=0.5):
    """Tokens for the started runs.

    A failed run resumes where it broke, so a failure adds only a fraction of one
    run again, not a full rerun. resume_fraction is that fraction.
    """
    factor = 1.0 + fail_rate * resume_fraction
    tokens_in = int(job.get("tokens_in", 0)) * started * factor
    tokens_out = int(job.get("tokens_out", 0)) * started * factor
    return tokens_in, tokens_out


def usage_cost(tokens_in, tokens_out, rate_in, rate_out):
    return tokens_in / 1e6 * rate_in + tokens_out / 1e6 * rate_out


def summarise(jobs, stats, window, rate_in, rate_out, fail_rate, resume_fraction):
    month_factor = 30 * MINUTES_PER_DAY / window
    rows = []
    for job in jobs:
        s = stats[job["name"]]
        tin, tout = run_tokens(job, s["started"], fail_rate, resume_fraction)
        cost = usage_cost(tin, tout, rate_in, rate_out)
        rows.append({
            "job": job["name"],
            "agent": job["agent"],
            "scheduled": s["scheduled"],
            "started": s["started"],
            "skipped": s["skipped"],
            "busy_minutes": s["busy_minutes"],
            "tokens": int(tin + tout),
            "usage": cost,
            "usage_per_month": cost * month_factor,
        })
    return rows


def render(rows, computer_cost):
    agents = sorted({r["agent"] for r in rows})
    lines = ["| Job | Agent | Scheduled | Started | Skipped | Busy min | Tokens | Usage | Usage per month |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| {job} | {agent} | {scheduled} | {started} | {skipped} | {busy_minutes} | {tokens:,} | {usage:.2f} | {usage_per_month:.2f} |".format(**r))
    total = sum(r["usage_per_month"] for r in rows)
    lines.append("")
    lines.append("Agents on the shared computer: %d" % len(agents))
    if computer_cost:
        lines.append("Computer cost per agent per month: %.2f (%.2f split %d ways)" % (computer_cost / len(agents), computer_cost, len(agents)))
        lines.append("All in per month: %.2f" % (total + computer_cost))
    lines.append("Model usage per month across all jobs: %.2f" % total)
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("jobs_file")
    parser.add_argument("--hours", type=float, default=24)
    parser.add_argument("--rate-in", type=float, default=3.0, help="usage per million input tokens, set from your provider")
    parser.add_argument("--rate-out", type=float, default=15.0, help="usage per million output tokens, set from your provider")
    parser.add_argument("--computer-cost", type=float, default=0.0, help="monthly cost of the shared computer, same unit as usage")
    parser.add_argument("--fail-rate", type=float, default=0.0, help="share of runs that fail once and resume")
    parser.add_argument("--resume-fraction", type=float, default=0.5, help="share of a run redone after a failure")
    parser.add_argument("--timeline", action="store_true", help="print every trigger with its outcome")
    args = parser.parse_args(argv)

    with open(args.jobs_file, encoding="utf8") as handle:
        jobs = json.load(handle)["jobs"]
    stats, timeline, window = plan(jobs, args.hours)
    rows = summarise(jobs, stats, window, args.rate_in, args.rate_out, args.fail_rate, args.resume_fraction)
    print(render(rows, args.computer_cost))
    if args.timeline:
        print()
        for minute, name, outcome in timeline:
            print("%02d:%02d  %-8s %s" % (minute // 60 % 24, minute % 60, outcome, name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
