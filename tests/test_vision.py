import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from geo_core.vision import build_frame_prompt


class VisionPromptTests(unittest.TestCase):
    def test_prompt_contains_game_and_prior_evidence(self):
        prompt = build_frame_prompt("tuxun", "图寻 - Chrome", [
            {"clue": "道路左侧通行", "stance": "supports", "candidate_country": "Japan"}
        ])
        self.assertIn("tuxun", prompt)
        self.assertIn("图寻 - Chrome", prompt)
        self.assertIn("道路左侧通行", prompt)
        self.assertIn("快速观察模式", prompt)
        self.assertIn("反证", prompt)
        deep_prompt = build_frame_prompt("tuxun", "图寻 - Chrome", force_deep_analysis=True)
        self.assertIn("深度推理模式", deep_prompt)
        self.assertIn("证据网络", deep_prompt)
        self.assertIn("LOBBY", prompt)
        self.assertIn("不要仅凭街景内容判断新回合", prompt)


if __name__ == "__main__":
    unittest.main()
