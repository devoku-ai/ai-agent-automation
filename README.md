# AI Agent Automation

<p align="center">
  <a href="https://www.devoku.com/">
<img width="2172" height="724" alt="image" src="https://github.com/user-attachments/assets/568be575-6425-4929-9617-1e2790bc8b07" />
  </a>
</p>

[AI agent automation](https://www.devoku.com/agentic-ai-platform/) hands a repetitive digital job to an agent that runs it on a schedule, on an always on computer, without anyone clicking start. The hard part is rarely the model. It is the scheduling, the overlap between jobs, the failures at 3 a.m. and the question of what it all costs. This repo gives you a job spec format and two small Python tools that answer those questions before you deploy anything.

The examples also show how each spec field maps onto Devoku, so a plan can become a running job quickly. The tools themselves do not depend on it.

`plan_runs.py` lays your jobs on a timeline and shows which runs will be skipped, how many tokens they use and what a shared computer costs per agent. `lint_jobs.py` rejects job specs that leave out a stop condition, a supervisor or a backup model. Both use only the Python standard library, so Python 3.8 or newer is enough.

## What is agentic workflow automation

An agentic workflow is a job where the model decides the steps instead of following a fixed script. You describe the outcome, the agent plans the steps, writes the scripts it needs, calls tools, and saves what it learned for the next run. Add a trigger and you have automation. Add a record of every run and you have something you can audit.

### How it differs from RPA and rule based automation

| | Rule based automation | RPA | AI agents for automation |
|---|---|---|---|
| Steps | Written by a person | Recorded clicks | Chosen by the agent at run time |
| Input it handles | Structured fields | Fixed screens | Free text, changing layouts, mixed sources |
| When the layout changes | Breaks or needs an edit | Breaks | Adapts, or reports what it could not do |
| Where it fails | Quietly, on an unseen case | At the first moved button | Loudly if you ask for a report, quietly if you do not |
| Best for | Stable pipelines | Legacy screens with no API | Work that needs reading and judgment |

### When you need an agent and when a simple automation is enough

Use a plain trigger and action tool when the input is structured, the steps never change and a wrong output is obvious. Use an agent when any of these are true:

1. The input is an email, a PDF or a web page that looks different each time.
2. The job crosses several systems, and one of them has no API.
3. The rules are easier to write in a paragraph than as branches.
4. You want the procedure to get faster as the agent writes down what it learned.

If none apply, keep the simple automation. It is cheaper and easier to reason about.

## The job spec

Everything in this repo works on one JSON shape. This is one job from `jobs.example.json`.

```json
{
  "name": "Invoice entry",
  "agent": "finance",
  "trigger": {"every_minutes": 30},
  "duration_minutes": 6,
  "tokens_in": 9000,
  "tokens_out": 900,
  "tools": ["shared mailbox", "accounting portal"],
  "rules": ["Read each supplier invoice", "Match it to a purchase order", "Park anything without a match"],
  "models": {"primary": "model-a", "backup": "model-b"},
  "stop_when": "no unread invoices are left",
  "supervisor": {"check_every_minutes": 60, "on_stall": "restart and log"},
  "report": "count entered and count parked, each hour"
}
```

A trigger is either `every_minutes` or `daily_at`. Platforms that schedule agents usually offer both a fixed schedule and runs the agent adjusts itself. The spec here models the fixed kind, which is the one you can plan ahead.

## Step 1: lint the specs

```bash
python lint_jobs.py jobs.example.json
```

```text
OK   Invoice entry
WARN Bank reconciliation
       warning: supervisor checks more often than a run lasts
OK   Order support triage
OK   Supplier confirmations
WARN Lead capture
       warning: no backup model, a provider outage stops the job
       warning: duration 6 min is not below the 5 min interval, so runs will be skipped
       warning: only one rule written down
```

A missing field is an error and the script exits with code 1, so you can run it in CI. Timing problems are warnings. The lead capture job above can never keep up with its own five minute trigger, and the linter says so before a single token is spent.

## Step 2: plan the runs

One agent can only do one thing at a time. When a trigger fires while its agent is busy, the run is skipped. The Automator on Devoku behaves the same way, and it is the rule `plan_runs.py` applies.

```bash
python plan_runs.py jobs.example.json --computer-cost 60 --fail-rate 0.1
```

```text
| Job | Agent | Scheduled | Started | Skipped | Busy min | Tokens | Usage | Usage per month |
|---|---|---|---|---|---|---|---|---|
| Invoice entry | finance | 48 | 48 | 0 | 288 | 498,960 | 2.04 | 61.24 |
| Bank reconciliation | finance | 1 | 0 | 1 | 0 | 0 | 0.00 | 0.00 |
| Order support triage | support | 144 | 144 | 0 | 432 | 982,800 | 3.86 | 115.67 |
| Supplier confirmations | operations | 1 | 1 | 0 | 15 | 29,400 | 0.13 | 3.78 |
| Lead capture | sales | 288 | 144 | 144 | 864 | 514,080 | 2.27 | 68.04 |

Agents on the shared computer: 4
Computer cost per agent per month: 15.00 (60.00 split 4 ways)
All in per month: 308.72
Model usage per month across all jobs: 248.72
```

Look at the second row. The bank reconciliation is scheduled once a day at 06:30 and never runs. The invoice entry job fires at 06:30 as well, it gets the finance agent first, and the reconciliation finds the agent busy. Add `--timeline` to see the collision:

```text
06:30  started  Invoice entry
06:30  skipped  Bank reconciliation
```

The fix is a different start time, or a second agent for the second job. Nothing in a dashboard would have told you this. The reconciliation would simply never have run, and the first sign would have been a missing report.

The usage columns use whatever rates you pass with `--rate-in` and `--rate-out`, per million tokens. The defaults are placeholders, so set them from your own provider. A platform that bills in credits, such as the one described on the [pricing page](https://www.devoku.com/pricing), maps onto the same arithmetic once you know what a credit is worth.

### One computer, many agents

The last lines of the output split one computer across the agents on it. Cost per agent falls with every agent you add, as long as the schedule leaves room. This is why `plan_runs.py` reports skipped runs next to cost. A cheap setup that skips a third of its runs is not cheap.

## Running these jobs on Devoku

The spec fields are not tied to one product, but each one maps onto a feature of the [Devoku agentic AI platform](https://www.devoku.com/agentic-ai-platform/), so the same file works as a build plan there.

| Spec field | Devoku feature | What it does |
|---|---|---|
| `trigger` | Automator | Starts the job on a schedule and keeps running with your laptop closed. It skips a run when the agent is still busy, which is exactly the rule `plan_runs.py` models |
| `supervisor` | Supervisor agent | A second agent checks the first, every 60 minutes by default, and restarts a stalled run |
| `models.backup` | Backup model | Takes over when the primary model fails |
| `rules` | Brain Rules | Instructions the agent follows on every run |
| `report` | The agent's chat | Each run reports back in the chat for that agent |

### What makes it different

Every agent runs on an always on Devoku computer, 24/7, and one computer can run many agents. A job keeps running after you close the laptop, and the files, logins and learned steps stay on that computer between runs. The next run starts where the last one stopped instead of from a blank machine.

When a system has no API, the agent works in a real browser that is signed in with the logins you stored. You can watch that browser live and take it over yourself, for example when a login needs a person.
<img width="1016" height="409" alt="image" src="https://github.com/user-attachments/assets/14b70bfc-8d7f-460a-a048-c8b920676ca4" />

<img width="1341" height="664" alt="image" src="https://github.com/user-attachments/assets/2d85719e-a989-4160-9807-0fdea11a0053" />

### Worked example: invoice entry on Devoku

Take the invoice entry job from the spec above. You describe it to the agent in chat, and the agent asks for the logins it needs through Devoku Secrets. The Automator then runs the job every 30 minutes. The three rules go into Brain Rules, so the agent reads each supplier invoice, matches it to a purchase order and parks anything without a match. If the accounting portal has no API, the agent works through the signed in browser on that computer. A supervisor checks the run every 60 minutes, and the hourly count of entered and parked invoices arrives in the agent's chat. Before you create anything, run `plan_runs.py` on the spec to confirm that nothing else shares that agent at 06:30.

## What happens when a run fails

Three mechanisms cover most failures, and the job spec asks for all three.

| Mechanism | What it does | Field in the spec |
|---|---|---|
| Retry that resumes | Continues from the step that broke instead of starting again | `--resume-fraction` in the planner |
| Backup model | Takes over when the primary model errors or is unavailable | `models.backup` |
| Supervisor | A second agent checks the first on a cadence and restarts a stalled run | `supervisor.check_every_minutes` |

Resuming matters for cost. With `--fail-rate 0.1 --resume-fraction 0.5`, ten percent of runs fail once and redo half of their work, so tokens rise by five percent. If a failure forced a full rerun, the same failure rate would add ten percent. The [platform](https://www.devoku.com/agentic-ai-platform/) describes its recovery as four retries by default, then a fresh attempt with the chat history carried over, plus a supervisor check every 60 minutes by default. Those are good starting numbers for your own specs.

## Job examples by department

Each row is a job you can turn into a spec in a few minutes. The before and after column is the kind of change to expect when the job is clear enough to hand over.

| Department | Job | Before | After |
|---|---|---|---|
| Finance | Invoice entry | Typing each invoice into the ledger | A review of what was parked |
| Finance | Bank reconciliation | Matching lines by hand at month end | A list of unmatched lines every morning |
| Support | Order support triage | Reading every email to find the order | Mail routed and labelled before anyone opens it |
| Operations | Supplier confirmations | Chasing each supplier by email | One summary of who confirmed and who was chased |
| Sales | Lead capture | Copying form entries into the CRM | New contacts waiting each morning |

More worked jobs sit in the [use case library](https://www.devoku.com/use-cases/).

## Pick a platform with a checklist

Whatever you run these jobs on, check these before you commit. Each point has a short answer for Devoku:

1. Can a manager open an agent's workspace and see what ran, without asking the person who set it up?
   *Answer:* yes. Owners, Admins and Managers can open and audit team workspaces.
2. Does a stalled run restart on its own, and is each check logged?
   *Answer:* yes. A supervisor restarts stalled runs and logs each check.
3. Can you bring your own model key, and does the vendor add a markup?
   *Answer:* you can use your own Claude Code, Codex or Cursor key with no markup, or use the platform's own engine, Devoku Jet.
4. Does the agent keep its files, logins and learned steps between runs?
   *Answer:* yes. They stay on the agent's computer.
5. For sites with no API, can the agent work in a real browser that you can watch and take over?
   *Answer:* yes. It is a live browser you can watch and take over.

## Summary

Plan the schedule first, lint the spec second, and only then hand the job to an agent. Devoku covers the running part, while this repo covers the thinking that should come before it.

## Run the tests

```bash
python -m unittest discover -s tests
```

## Files

| File | Purpose |
|---|---|
| `plan_runs.py` | Lays jobs on a timeline, finds skipped runs, adds up tokens and cost |
| `lint_jobs.py` | Checks each job spec for the fields an unattended agent needs |
| `jobs.example.json` | Five sample jobs across finance, support, operations and sales |
| `tests/test_automation.py` | Unit tests for both scripts |

## Contributing

Pull requests are welcome. Add a sample job, add a trigger type, or add a check to the linter with the failure it would have caught. Keep the scripts on the standard library only.

## License

MIT. The code and analysis in this repo are original to it.

## Related repositories

- [agentic-ai-solutions](https://github.com/devoku-ai/agentic-ai-solutions): rank business tasks for agent fit and simulate retries and supervisors.
- [what-are-ai-agents](https://github.com/devoku-ai/what-are-ai-agents): explain what AI agents are and label tools as chatbot, workflow or agent.
- [ai-browser-agent](https://github.com/devoku-ai/ai-browser-agent): flag price and stock changes in a daily portal check run by a browser agent.
- [custom-ai-agents](https://github.com/devoku-ai/custom-ai-agents): turn a process checklist into an agent's rules and schedule.
- [no-code-ai-agent-builder](https://github.com/devoku-ai/no-code-ai-agent-builder): score an agent job brief and build a first agent step by step.
- [ai-agent-communication](https://github.com/devoku-ai/ai-agent-communication): connect two agents step by step and audit what they say to each other.
- [ai-agent-dashboard](https://github.com/devoku-ai/ai-agent-dashboard): check next runs, read run history and retry a failed job.
