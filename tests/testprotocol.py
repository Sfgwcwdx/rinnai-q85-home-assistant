"""Check observed Q85 cycle states and malformed input."""
import importlib.util
import pathlib
import unittest

path = pathlib.Path(__file__).parents[1] / "custom_components/rinnai_q85/protocol.py"
spec = importlib.util.spec_from_file_location("q85_protocol", path)
protocol = importlib.util.module_from_spec(spec)
spec.loader.exec_module(protocol)

class CycleStateTest(unittest.TestCase):
    def test_observed_states(self):
        for value, expected in [("032C04", False), ("132C04", True), ("132C0C", True), ("032C0C", False)]:
            with self.subTest(value=value):
                self.assertIs(protocol.cycle_state({"operationMode": value}), expected)

    def test_invalid_input_is_unknown(self):
        for value in (None, "", "13", "13ZZZZ", "132C0400", 132004):
            with self.subTest(value=value):
                self.assertIsNone(protocol.cycle_state({"operationMode": value}))
        self.assertIsNone(protocol.cycle_state({}))

if __name__ == "__main__":
    unittest.main()
