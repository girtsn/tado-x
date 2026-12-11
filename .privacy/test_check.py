"""Non-disclosing synthetic canaries for the offline repository guard."""
from pathlib import Path
import runpy
import unittest

guard = runpy.run_path(str(Path(__file__).with_name("check.py")))


class ConfidentialityTests(unittest.TestCase):
    def test_artifacts(self):
        for name in ("sub/.ENV.local", "archive/secrets.yaml", "a/.storage/core", "x.db-wal",
                     "report.xlsx", "certificate.pem", "export.csv", "dump.sql", "packet.pcapng"):
            self.assertTrue(guard["path_rules"](name))

    def test_synthetic_canaries(self):
        for item in ("ghp_" + "Z" * 36, "VA" + "0" * 10, "192." + "168.0.5",
                     "BE" + "0" * 14, "notify." + "email_sample", "api_key" + "=s3cret1234",
                     "-----BEGIN " + "PRIVATE KEY-----", "user@" + "gmail.com",
                     "sensor." + "7" + "fl_demo", "00:" * 5 + "00",
                     'password: ' + '"Something!24"', "https://sample:" + "value@example.invalid"):
            self.assertTrue(guard["classify"](item))

    def test_generic_and_local(self):
        self.assertFalse(guard["classify"]("sensor.synthetic_temperature info@example.invalid"))
        self.assertTrue(guard["classify"]("DEMO.VALUE", ("demo.value",)))
        if guard["HUB"]:
            self.assertTrue(guard["path_rules"]("dashboards/example.yaml"))
            self.assertFalse(guard["path_rules"]("inventory/ecosystem.json"))


if __name__ == "__main__":
    unittest.main()
