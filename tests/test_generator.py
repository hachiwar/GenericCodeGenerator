import json
import tempfile
import unittest
from pathlib import Path

from generator import run, validate_checks


ROOT = Path(__file__).resolve().parents[1]


class GeneratorTest(unittest.TestCase):
    def test_multisheet_profile_writes_combined_and_dataset_json(self):
        json_path, code_paths = run(ROOT / "profiles" / "gpio.json")
        data = json.loads(json_path.read_text(encoding="utf-8"))

        self.assertEqual(set(data["datasets"]), {"gpio", "irq"})
        self.assertEqual(data["datasets"]["irq"]["rows"][0]["handler"], "KEY_BOOT_IRQHandler")
        self.assertEqual(len(code_paths), 2)
        self.assertIn("BSP_GPIO_KEY", code_paths[0].read_text(encoding="utf-8"))
        self.assertIn("BSP_IRQ_EDGE_RISING", code_paths[1].read_text(encoding="utf-8"))
        self.assertTrue((ROOT / "generated" / "gpio.normalized.json").exists())
        self.assertTrue((ROOT / "generated" / "irq.normalized.json").exists())

    def test_csv_input_remains_supported(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary = Path(temporary_directory)
            profile = json.loads((ROOT / "profiles" / "gpio.json").read_text(encoding="utf-8"))
            gpio = profile["datasets"]["gpio"]
            gpio["source"] = {"path": str(ROOT / "data" / "gpio.csv")}
            profile = {
                "datasets": {"gpio": gpio},
                "output": {
                    "json_path": str(temporary / "output.json"),
                    "templates": [{
                        "template": str(ROOT / "templates" / "bsp_gpio_cfg.c.j2"),
                        "code_path": str(temporary / "output.c")
                    }]
                }
            }
            profile_path = temporary / "profile.json"
            profile_path.write_text(json.dumps(profile, ensure_ascii=False), encoding="utf-8")

            json_path, _ = run(profile_path)
            self.assertEqual(len(json.loads(json_path.read_text(encoding="utf-8"))["datasets"]["gpio"]["rows"]), 3)

    def test_required_when_fails_for_missing_value(self):
        datasets = {
            "gpio": {
                "rows": [{
                    "source_row": 2,
                    "direction_enum": "BSP_GPIO_DIR_OUTPUT",
                    "default_level_enum": ""
                }]
            }
        }
        checks = [{
            "type": "required_when",
            "dataset": "gpio",
            "field": "default_level_enum",
            "when": {"field": "direction_enum", "equals": "BSP_GPIO_DIR_OUTPUT"}
        }]

        with self.assertRaisesRegex(ValueError, "条件满足时字段"):
            validate_checks(datasets, checks)


if __name__ == "__main__":
    unittest.main()
