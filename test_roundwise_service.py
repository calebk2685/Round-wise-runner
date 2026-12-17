import os
import unittest
from unittest import mock

import roundwise_service as service


class FakeResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False


class RoundwiseServiceTests(unittest.TestCase):
    def test_public_status_does_not_expose_secrets_or_report(self):
        with mock.patch.dict(
            os.environ,
            {"ROUNDWISE_SITE_TOKEN": "site-secret", "NTFY_TOPIC": "private-topic"},
            clear=False,
        ):
            status = service.public_status()
        self.assertTrue(status["roundwise_configured"])
        self.assertTrue(status["ntfy_configured"])
        self.assertNotIn("site-secret", str(status))
        self.assertNotIn("private-topic", str(status))

    @mock.patch("urllib.request.urlopen", return_value=FakeResponse())
    def test_ntfy_uses_configured_topic_without_leaking_it_in_body(self, mocked_open):
        with mock.patch.dict(
            os.environ,
            {"NTFY_TOPIC": "roundwise test topic", "NTFY_SERVER": "https://ntfy.sh"},
            clear=False,
        ):
            service.send_ntfy("Test", "paper report")
        request = mocked_open.call_args.args[0]
        self.assertEqual(request.full_url, "https://ntfy.sh/roundwise%20test%20topic")
        self.assertEqual(request.data, b"paper report")

    def test_manual_run_requires_a_secret_key(self):
        with mock.patch.dict(os.environ, {"ROUNDWISE_RUN_KEY": "abc123"}, clear=False):
            headers = {"X-Roundwise-Run-Key": "abc123"}
            self.assertTrue(service.valid_run_key(headers))
            self.assertFalse(service.valid_run_key({"X-Roundwise-Run-Key": "wrong"}))


if __name__ == "__main__":
    unittest.main()
