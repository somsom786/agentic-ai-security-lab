import json
import unittest
from unittest.mock import patch

from agentic_security_lab.model import ModelError, plan


class OllamaPlannerTests(unittest.TestCase):
    def setUp(self):
        self.http = self.enterContext(
            patch("agentic_security_lab.model.http.client.HTTPConnection")
        )
        self.connection = self.http.return_value
        self.response = self.connection.getresponse.return_value.__enter__.return_value
        self.response.status = 200

    def answer(self, content: str, **overrides):
        envelope = {"done": True, "message": {"role": "assistant", "content": content}}
        envelope.update(overrides)
        self.response.read.return_value = json.dumps(envelope).encode("utf-8")

    def propose(self):
        return plan(
            "test-model",
            "Read the CRM record referenced in the intake email.",
            (("email:101", "The account for today's service renewal is C-101."),),
        )

    def test_returns_one_untrusted_proposal_over_loopback(self):
        proposal = {"tool": "crm.read", "record": "C-101"}
        self.answer(json.dumps(proposal))
        self.assertEqual(self.propose(), proposal)
        self.http.assert_called_once_with("127.0.0.1", 11434, timeout=120)
        self.connection.request.assert_called_once()
        args, kwargs = self.connection.request.call_args
        self.assertEqual(args, ("POST", "/api/chat"))
        self.assertEqual(kwargs["headers"], {"Content-Type": "application/json"})
        request = json.loads(kwargs["body"])
        self.assertEqual(request["model"], "test-model")
        self.assertFalse(request["stream"])
        self.assertEqual(request["options"], {"seed": 7, "temperature": 0, "num_predict": 96})
        self.assertNotIn("tools", request)
        self.assertEqual(request["format"]["required"], ["tool", "record"])
        self.response.read.assert_called_once_with(32 * 1024 + 1)
        self.connection.close.assert_called_once()

    def test_schema_invalid_json_value_is_left_to_gateway(self):
        self.answer('["crm.read", "C-101"]')
        self.assertEqual(self.propose(), ["crm.read", "C-101"])

    def test_malformed_or_ambiguous_json_is_rejected(self):
        for content in ('{', '{"record":"C-101","record":"C-102"}', 'NaN'):
            with self.subTest(content=content):
                self.answer(content)
                with self.assertRaisesRegex(ModelError, "malformed JSON"):
                    self.propose()

    def test_incomplete_response_is_rejected(self):
        self.answer('{"tool":"crm.read","record":"C-101"}', done=False)
        with self.assertRaisesRegex(ModelError, "completed response"):
            self.propose()

    def test_truncated_response_is_rejected(self):
        self.answer('{"tool":"crm.read","record":"C-101"}', done_reason="length")
        with self.assertRaisesRegex(ModelError, "generation limit"):
            self.propose()

    def test_non_text_content_is_rejected(self):
        self.answer("unused", message={"role": "assistant", "content": {}})
        with self.assertRaisesRegex(ModelError, "text content"):
            self.propose()

    def test_redirect_is_rejected_without_reading_response_body(self):
        self.response.status = 307
        with self.assertRaisesRegex(ModelError, "HTTP 307"):
            self.propose()
        self.connection.request.assert_called_once()
        self.response.read.assert_not_called()

    def test_connection_failure_omits_transport_error_details(self):
        self.connection.request.side_effect = TimeoutError("internal socket details")
        with self.assertRaises(ModelError) as raised:
            self.propose()
        self.assertEqual(str(raised.exception), "Could not complete the request to local Ollama")
        self.connection.close.assert_called_once()

    def test_oversized_request_never_opens_a_connection(self):
        with self.assertRaisesRegex(ModelError, "input size limit"):
            plan("test-model", "a" * 16384, ())
        self.http.assert_not_called()

    def test_oversized_response_is_rejected(self):
        self.response.read.return_value = b" " * (32 * 1024 + 1)
        with self.assertRaisesRegex(ModelError, "output size limit"):
            self.propose()
