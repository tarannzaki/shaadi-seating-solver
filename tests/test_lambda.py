"""Checks the Lambda function the same way the website will call it."""

import base64
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from lambda_function import lambda_handler


def call(**data):
    result = lambda_handler({"body": json.dumps(data)}, None)
    return result["statusCode"], json.loads(result["body"])


class LambdaTests(unittest.TestCase):
    def test_the_whole_demo(self):
        _, sample = call(action="sample")
        status, plan = call(action="solve", guests_csv=sample["guests_csv"])
        self.assertEqual((status, len(plan["seats"])), (200, 400))
        status, new = call(action="replan", seats=plan["seats"],
                           guests_csv=sample["guests_csv"], late_csv=sample["late_csv"])
        self.assertEqual((status, len(new["seats"])), (200, 406))
        self.assertEqual(len(new["late_ids"]), 6)
        self.assertLess(len(new["moved"]), new["moved_if_started_over"])

    def test_new_keep_apart_pair_moves_few_guests(self):
        _, sample = call(action="sample")
        _, plan = call(action="solve", guests_csv=sample["guests_csv"])
        names = {g["id"]: g["name"] for g in plan["guests"]}
        a = "G001"
        b = next(g for g, t in plan["seats"].items() if t == plan["seats"][a] and g != a)
        lines = sample["guests_csv"].splitlines()
        lines[1] += names[b]
        status, new = call(action="replan", guests_csv="\n".join(lines), seats=plan["seats"])
        self.assertEqual(status, 200)
        self.assertNotEqual(new["seats"][a], new["seats"][b])
        self.assertLess(len(new["moved"]), 15)

    def test_base64_body(self):
        body = base64.b64encode(b'{"action": "sample"}').decode()
        result = lambda_handler({"body": body, "isBase64Encoded": True}, None)
        self.assertEqual(result["statusCode"], 200)

    def test_bad_requests_get_a_clear_error(self):
        csv = "name,family\nAsha,Rao\n"
        for data in (
            {}, {"action": "dance"}, {"action": "solve"},
            {"action": "solve", "guests_csv": "hello"},
            {"action": "replan", "guests_csv": csv, "late_csv": csv, "seats": {}},
            {"action": "replan", "guests_csv": csv, "late_csv": csv, "seats": {"G001": 99}},
        ):
            status, body = call(**data)
            self.assertEqual(status, 400, data)
            self.assertTrue(body["error"])
        for text in ("not json", "[]", '"hi"'):
            self.assertEqual(lambda_handler({"body": text}, None)["statusCode"], 400)


if __name__ == "__main__":
    unittest.main()
