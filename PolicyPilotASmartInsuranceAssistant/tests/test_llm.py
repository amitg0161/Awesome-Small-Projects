import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from llm_client import LLMError, parse_json_response


class LLMResponseTests(unittest.TestCase):
    def test_malformed_json_is_rejected(self):
        with self.assertRaises(LLMError):
            parse_json_response("not json")

    def test_json_embedded_in_text_is_extracted(self):
        self.assertEqual(parse_json_response('text {"intent": "policy", "reason": "x"} text'),
                         {"intent": "policy", "reason": "x"})


if __name__ == "__main__":
    unittest.main()
