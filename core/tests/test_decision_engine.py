import unittest

from core.decision_engine import (
    TripState,
    compute_delay_velocity,
    compute_p_miss,
    compute_sigma_eff,
    evaluate_poll,
    get_next_poll_interval_min,
    get_thresholds,
    normal_cdf,
    render_alert_template,
)


class TestDecisionEngine(unittest.TestCase):
    def test_normal_cdf_and_p_miss(self):
        self.assertAlmostEqual(normal_cdf(0.0), 0.5, places=5)
        self.assertAlmostEqual(normal_cdf(1.96), 0.975, places=3)
        self.assertAlmostEqual(compute_p_miss(0.0, 5.0), 0.5, places=4)
        self.assertLess(compute_p_miss(15.0, 5.0), 0.01)
        self.assertGreater(compute_p_miss(-15.0, 5.0), 0.99)
        # README example: margin +2 min, doubt ~6.8 min -> ~38-39%
        p = compute_p_miss(2.0, 6.8)
        self.assertGreater(p, 0.37)
        self.assertLess(p, 0.40)

    def test_staleness_widens_sigma_eff(self):
        fresh = compute_sigma_eff(4.5, 2.0, stale_min=0.0)
        s15 = compute_sigma_eff(4.5, 2.0, stale_min=15.0)
        s30 = compute_sigma_eff(4.5, 2.0, stale_min=30.0)
        self.assertEqual(fresh["sigma_stale_min"], 0.0)
        self.assertLess(fresh["sigma_eff"], s15["sigma_eff"])
        self.assertLess(s15["sigma_eff"], s30["sigma_eff"])

    def test_delay_velocity_capped(self):
        # Wild single jump (+60 min in 5 min) must be capped at +0.25 min/min
        v_up = compute_delay_velocity([[0, 5], [5, 65]])
        self.assertEqual(v_up, 0.25)
        # Wild drop (-60 min in 5 min) must be capped at -0.15 min/min
        v_dn = compute_delay_velocity([[0, 65], [5, 5]])
        self.assertEqual(v_dn, -0.15)
        # Single point -> 0
        self.assertEqual(compute_delay_velocity([[0, 10]]), 0.0)

    def test_thresholds_sensitivity_and_consequence(self):
        bal = get_thresholds("balanced")
        caut = get_thresholds("cautious")
        self.assertLess(caut["at_risk_enter"], bal["at_risk_enter"])
        self.assertLess(caut["critical_enter"], bal["critical_enter"])

        fast_fb = get_thresholds("balanced", fallback_gap_min=15, has_fallback_checked=True)
        slow_fb = get_thresholds("balanced", fallback_gap_min=240, has_fallback_checked=True)
        last_tr = get_thresholds("balanced", fallback_gap_min=None, has_fallback_checked=True)

        self.assertGreater(fast_fb["at_risk_enter"], bal["at_risk_enter"])
        self.assertLess(slow_fb["at_risk_enter"], bal["at_risk_enter"])
        self.assertLess(last_tr["at_risk_enter"], slow_fb["at_risk_enter"])

    def test_hysteresis_requires_two_polls_to_exit(self):
        st = TripState(
            alert_state="AT_RISK",
            last_alert_time_min=100.0,
            last_alert_state="AT_RISK",
            last_alert_p_miss=0.45,
        )
        # Poll 1: very low P_miss (huge margin) -> hold AT_RISK, SUPPRESSED_HYSTERESIS
        ev1, st = evaluate_poll(
            poll_index=1,
            now_min=110.0,
            sched_arr_1_min=150.0,
            sched_dep_2_min=185.0,
            mu_buf_min=6.0,
            sigma_buf_min=2.0,
            sigma_delay_min=4.0,
            delay_min=5.0,
            prev_state=st,
        )
        self.assertEqual(ev1["state"], "AT_RISK")
        self.assertEqual(ev1["decision"], "SUPPRESSED_HYSTERESIS")
        self.assertFalse(ev1["alert_sent"])

        # Poll 2: consecutive low P_miss -> exit to WATCHING with RECOVERED
        ev2, st = evaluate_poll(
            poll_index=2,
            now_min=115.0,
            sched_arr_1_min=150.0,
            sched_dep_2_min=185.0,
            mu_buf_min=6.0,
            sigma_buf_min=2.0,
            sigma_delay_min=4.0,
            delay_min=5.0,
            prev_state=st,
        )
        self.assertEqual(ev2["state"], "WATCHING")
        self.assertEqual(ev2["decision"], "SENT")
        self.assertEqual(ev2["alert_type"], "RECOVERED")

    def test_cooldown_and_delta_pmiss_bypass(self):
        st = TripState(
            alert_state="AT_RISK",
            last_alert_time_min=100.0,
            last_alert_state="AT_RISK",
            last_alert_p_miss=0.38,
        )
        # Within 15 min & similar P_miss (~0.45) -> SUPPRESSED_COOLDOWN
        ev1, st1 = evaluate_poll(
            poll_index=1,
            now_min=105.0,
            sched_arr_1_min=140.0,
            sched_dep_2_min=160.0,
            mu_buf_min=8.0,
            sigma_buf_min=2.0,
            sigma_delay_min=4.5,
            delay_min=11.0,
            prev_state=st,
        )
        self.assertEqual(ev1["decision"], "SUPPRESSED_COOLDOWN")
        self.assertFalse(ev1["alert_sent"])

        # Within 15 min BUT delta P_miss >= 0.20 (jumps to ~0.65+) -> bypass cooldown and send
        ev2, _ = evaluate_poll(
            poll_index=2,
            now_min=106.0,
            sched_arr_1_min=140.0,
            sched_dep_2_min=160.0,
            mu_buf_min=8.0,
            sigma_buf_min=2.0,
            sigma_delay_min=4.5,
            delay_min=14.0,
            prev_state=st1,
        )
        self.assertEqual(ev2["decision"], "SENT")
        self.assertTrue(ev2["alert_sent"])

    def test_feed_stale_fires_once_per_episode(self):
        st = TripState(alert_state="WATCHING", last_confirmed_delay_min=2.0, last_confirmed_time_min=100.0)
        # First silent poll >= 15 min inside final 90 min -> SENT FEED_STALE
        ev1, st = evaluate_poll(
            poll_index=1,
            now_min=120.0,
            sched_arr_1_min=150.0,
            sched_dep_2_min=195.0,
            mu_buf_min=6.0,
            sigma_buf_min=2.0,
            sigma_delay_min=4.0,
            delay_min=None,
            stale_min=20.0,
            is_confirmed_ping=False,
            prev_state=st,
        )
        self.assertTrue(ev1["feed_stale"])
        self.assertIn("FEED_STALE", ev1["triggered_alerts"])

        # Second silent poll -> flag remains active, NO duplicate FEED_STALE alert
        ev2, st = evaluate_poll(
            poll_index=2,
            now_min=128.0,
            sched_arr_1_min=150.0,
            sched_dep_2_min=195.0,
            mu_buf_min=6.0,
            sigma_buf_min=2.0,
            sigma_delay_min=4.0,
            delay_min=None,
            stale_min=28.0,
            is_confirmed_ping=False,
            prev_state=st,
        )
        self.assertTrue(ev2["feed_stale"])
        self.assertNotIn("FEED_STALE", ev2["triggered_alerts"])

        # Fresh ping resets episode flag
        ev3, st = evaluate_poll(
            poll_index=3,
            now_min=132.0,
            sched_arr_1_min=150.0,
            sched_dep_2_min=195.0,
            mu_buf_min=6.0,
            sigma_buf_min=2.0,
            sigma_delay_min=4.0,
            delay_min=2.0,
            stale_min=0.0,
            is_confirmed_ping=True,
            prev_state=st,
        )
        self.assertFalse(ev3["feed_stale"])
        self.assertFalse(st.stale_alert_sent)

    def test_missed_is_terminal(self):
        st = TripState(alert_state="MISSED", last_alert_state="MISSED", last_alert_time_min=100.0)
        ev, st2 = evaluate_poll(
            poll_index=9,
            now_min=120.0,
            sched_arr_1_min=150.0,
            sched_dep_2_min=200.0,
            mu_buf_min=5.0,
            sigma_buf_min=2.0,
            delay_min=0.0,
            prev_state=st,
        )
        self.assertEqual(ev["state"], "MISSED")
        self.assertEqual(st2.alert_state, "MISSED")
        self.assertEqual(ev["decision"], "NO_ACTION")
        self.assertIsNone(ev["next_poll_min"])

    def test_adaptive_polling_intervals(self):
        self.assertIsNone(get_next_poll_interval_min("MISSED", 10))
        self.assertIsNone(get_next_poll_interval_min("COMPLETED", 50))
        self.assertEqual(get_next_poll_interval_min("AT_RISK", 120), 2)
        self.assertEqual(get_next_poll_interval_min("WATCHING", 25), 2)
        self.assertEqual(get_next_poll_interval_min("WATCHING", 60), 6)
        self.assertEqual(get_next_poll_interval_min("WATCHING", 140), 20)

    def test_all_five_alert_templates(self):
        ctx = {
            "train1_no": "12302",
            "train2_no": "12310",
            "station_code": "CNB",
            "p_miss": 0.42,
            "margin_min": 2.0,
            "sigma_eff": 6.5,
            "stale_min": 22,
            "mu_buf_min": 7.5,
            "from_pf": "2",
            "to_pf": "6",
            "top_fallback": {"train_no": "12394", "dep_time": "22:30", "extra_wait_min": 33, "catch_prob": 0.99},
        }
        for t in ("AT_RISK", "CRITICAL", "FEED_STALE", "RECOVERED", "MISSED"):
            msg = render_alert_template(t, ctx)
            self.assertEqual(msg["alert_type"], t)
            self.assertTrue(msg["title"])
            self.assertTrue(msg["body"])


if __name__ == "__main__":
    unittest.main()
