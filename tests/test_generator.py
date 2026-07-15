import json
import tempfile
import unittest
from pathlib import Path

from generator import run


ROOT = Path(__file__).resolve().parents[1]


class GeneratorTest(unittest.TestCase):
    def test_gpio_profile_generates_json_and_c_code(self):
        json_path, code_path = run(ROOT / "profiles" / "gpio.json")
        data = json.loads(json_path.read_text(encoding="utf-8"))
        code = code_path.read_text(encoding="utf-8")

        self.assertEqual(
            [row["macro_name"] for row in data["rows"]],
            ["LED_GREEN", "LED_RED", "KEY_BOOT"],
        )
        self.assertIn("BSP_GPIO_DIR_OUTPUT", code)
        self.assertIn("BSP_GPIO_KEY", code)
        self.assertEqual(code.count("\n    { "), 3)

    def test_csv_input_generates_same_records(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary = Path(temporary_directory)
            profile = json.loads((ROOT / "profiles" / "gpio.json").read_text(encoding="utf-8"))
            profile["source"] = {"path": str(ROOT / "data" / "gpio.csv")}
            profile["output"] = {
                "template": str(ROOT / "templates" / "bsp_gpio_cfg.c.j2"),
                "code_path": str(temporary / "output.c"),
                "json_path": str(temporary / "output.json"),
            }
            profile_path = temporary / "profile.json"
            profile_path.write_text(json.dumps(profile, ensure_ascii=False), encoding="utf-8")

            json_path, _ = run(profile_path)
            data = json.loads(json_path.read_text(encoding="utf-8"))

            self.assertEqual(len(data["rows"]), 3)
            self.assertEqual(data["rows"][2]["macro_name"], "KEY_BOOT")

    def test_duplicate_unique_key_fails_validation(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary = Path(temporary_directory)
            profile = json.loads((ROOT / "profiles" / "gpio.json").read_text(encoding="utf-8"))
            profile["source"] = {"path": str(ROOT / "data" / "gpio.csv")}
            profile["output"] = {
                "template": str(ROOT / "templates" / "bsp_gpio_cfg.c.j2"),
                "code_path": str(temporary / "output.c"),
                "json_path": str(temporary / "output.json"),
            }
            profile_path = temporary / "profile.json"

            csv_path = temporary / "duplicate.csv"
            csv_path.write_text(
                (ROOT / "data" / "gpio.csv").read_text(encoding="utf-8")
                + "GPIOB,BSP_GPIO_PORT_B | BSP_GPIO_PIN_4,LED_RED,输出,无,低,LED\n",
                encoding="utf-8",
            )
            profile["source"]["path"] = str(csv_path)
            profile_path.write_text(json.dumps(profile, ensure_ascii=False), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "唯一键"):
                run(profile_path)


if __name__ == "__main__":
    unittest.main()
