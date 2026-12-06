import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("eiq",Path(__file__).resolve().parents[1]/"custom_components/tado/eiq_meter.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class HistoryTests(unittest.TestCase):
    def test_history(self):
        rows=m.parse_history({"meterReadings":[{"date":"2026-02-01","reading":20},{"date":"2026-01-01","reading":10}]})
        self.assertEqual(rows[0]["reading"],10)
        self.assertEqual(m.comparison(rows,"2026-02-01",20)["status"],"matching")
        self.assertEqual(m.comparison(rows,"2026-02-01",21)["status"],"discrepancy")
        self.assertEqual(m.comparison(rows,"2026-03-01",21)["status"],"missing")
        self.assertTrue(m.comparison(rows,"2026-03-01",19)["counter_conflict"])
    def test_duplicate(self):
        rows=m.parse_history([{"date":"2026-01-01","reading":10}]*2)
        self.assertEqual(m.comparison(rows,"2026-01-01",10)["status"],"discrepancy")
    def test_invalid(self):
        for raw in ({}, {"message":"error"},[{"date":"2026-01-01","reading":True}],[{"date":"2026-01-01","reading":1,"unit":"kWh"}]):
            with self.assertRaises(ValueError):m.parse_history(raw)

    def test_sanitized_shape(self):
        raw={"meterReadings":[{"date":"2026-01-01","reading":123456789,"unit":"secret","personal-id-abc":"private"}],"token":"secret_token"}
        shape=m.describe_shape(raw)
        self.assertIn("meterReadings:list[1]",shape)
        self.assertIn("reading:int",shape)
        for secret in ("2026-01-01","123456789","secret","personal-id-abc","token","private"):
            self.assertNotIn(secret,shape)

    def test_observed_envelope(self):
        rows=m.parse_history({"readings":[{"id":"synthetic-a","date":"2026-01-01","reading":10,"extra":True},{"id":"synthetic-b","date":"2026-02-01","reading":20,"extra":False}]})
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[1],{"date":"2026-02-01","reading":20,"unit":None,"id":"synthetic-b"})
        self.assertEqual(m.comparison(rows,"2026-02-01",20)["status"],"matching")
    def test_ambiguous_envelope(self):
        for raw in ({"readings":[],"meterReadings":[]},{"readings":[],"error":"failed"},{"readings":{}},{"readings":[{"id":123,"date":"2026-01-01","reading":10}]}):
            with self.assertRaises(ValueError):m.parse_history(raw)
