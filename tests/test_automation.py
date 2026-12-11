import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import lint_jobs
import plan_runs


def job(name, agent, trigger, duration):
    return {"name": name, "agent": agent, "trigger": trigger, "duration_minutes": duration}


class PlanTests(unittest.TestCase):
    def test_busy_agent_skips(self):
        stats, _, _ = plan_runs.plan([job("a", "x", {"every_minutes": 5}, 8)], hours=1)
        self.assertEqual(stats["a"]["scheduled"], 12)
        self.assertEqual(stats["a"]["started"], 6)
        self.assertEqual(stats["a"]["skipped"], 6)

    def test_separate_agents_do_not_block(self):
        jobs = [job("a", "x", {"every_minutes": 10}, 9), job("b", "y", {"every_minutes": 10}, 9)]
        stats, _, _ = plan_runs.plan(jobs, hours=1)
        self.assertEqual(stats["a"]["skipped"], 0)
        self.assertEqual(stats["b"]["skipped"], 0)

    def test_same_agent_shares_the_slot(self):
        jobs = [job("a", "x", {"daily_at": "07:00"}, 12), job("b", "x", {"daily_at": "07:05"}, 3)]
        stats, _, _ = plan_runs.plan(jobs, hours=24)
        self.assertEqual(stats["b"]["skipped"], 1)

    def test_daily_trigger_runs_once_a_day(self):
        stats, _, _ = plan_runs.plan([job("a", "x", {"daily_at": "02:00"}, 5)], hours=48)
        self.assertEqual(stats["a"]["started"], 2)

    def test_bad_trigger(self):
        with self.assertRaises(ValueError):
            plan_runs.trigger_minutes({}, 60)

    def test_cost(self):
        self.assertAlmostEqual(plan_runs.usage_cost(1000000, 1000000, 3.0, 15.0), 18.0)

    def test_resume_costs_a_fraction_not_a_rerun(self):
        j = {"tokens_in": 1000, "tokens_out": 100}
        tin, tout = plan_runs.run_tokens(j, 10, fail_rate=0.2, resume_fraction=0.5)
        self.assertAlmostEqual(tin, 11000)
        self.assertAlmostEqual(tout, 1100)


class LintTests(unittest.TestCase):
    def full(self):
        return {"name": "n", "agent": "a", "trigger": {"every_minutes": 30}, "tools": ["t"],
                "rules": ["r1", "r2"], "models": {"primary": "m", "backup": "b"},
                "stop_when": "done", "supervisor": {"check_every_minutes": 60},
                "report": "chat", "duration_minutes": 2}

    def test_complete_job_passes(self):
        errors, warnings = lint_jobs.lint(self.full())
        self.assertEqual((errors, warnings), ([], []))

    def test_missing_supervisor_is_an_error(self):
        spec = self.full()
        del spec["supervisor"]
        errors, _ = lint_jobs.lint(spec)
        self.assertIn("missing supervisor", errors)

    def test_no_backup_model_warns(self):
        spec = self.full()
        spec["models"] = {"primary": "m"}
        _, warnings = lint_jobs.lint(spec)
        self.assertTrue(any("backup" in w for w in warnings))

    def test_overlap_warning(self):
        spec = self.full()
        spec["duration_minutes"] = 40
        _, warnings = lint_jobs.lint(spec)
        self.assertTrue(any("skipped" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
