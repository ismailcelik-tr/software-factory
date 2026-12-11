import json
import unittest

from factory.config import Config, ConfigError, parse


class TestParse(unittest.TestCase):
    def test_defaults(self):
        config = parse('{"test": "npm test"}')
        self.assertEqual((config.mode, config.base, config.max_lines), ("pr", "main", 400))

    def test_rejects_bad_input(self):
        for text in (
            "not json",
            "[]",
            "{}",
            '{"test": ""}',
            '{"test": "x", "mode": "yolo"}',
            '{"test": "x", "max_lines": "many"}',
            '{"test": "x", "ask_globs": "src/**"}',
            '{"test": "x", "surprise": 1}',
            '{"test": "x", "base": "--force"}',
        ):
            with self.subTest(text):
                self.assertRaises(ConfigError, parse, text)

    def test_round_trip(self):
        config = Config(test="make test", mode="local")
        self.assertEqual(parse(json.dumps(config.to_dict())), config)
