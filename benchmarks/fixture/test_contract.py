import json
from pathlib import Path
import unittest


class SampleTests(unittest.TestCase):
    def test_sample_payloads_have_a_list_of_items(self):
        path = Path(__file__).parent / "fixtures" / "samples.json"
        for sample in json.loads(path.read_text(encoding="utf-8")):
            with self.subTest(sample=sample["id"]):
                self.assertIsInstance(sample["items"], list)
