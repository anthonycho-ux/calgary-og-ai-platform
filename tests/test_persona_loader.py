"""Unit tests for the Calgary O&G AI Authority Persona loader, 6-layer gate, and skill stack."""

from __future__ import annotations

import copy
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PERSONA_DIR = PROJECT_ROOT / "persona"
if str(PERSONA_DIR) not in sys.path:
    sys.path.insert(0, str(PERSONA_DIR))

from persona_loader import (  # noqa: E402
    AuthorityPersona,
    EpisodeSeed,
    HermesSkillStack,
    PersonaValidationError,
)


class TestAuthorityPersona(unittest.TestCase):
    """Test suite verifying persona loading, 6-layer gate, skill stack, and seed validation."""

    def setUp(self) -> None:
        self.persona = AuthorityPersona(PERSONA_DIR)
        self.example_seed_path = PERSONA_DIR / "examples" / "ep01-calgary-seed.yaml"
        self.example_raw = yaml.safe_load(self.example_seed_path.read_text(encoding="utf-8"))

    def test_persona_loads_core_directives(self) -> None:
        """System prompt and voice bible load with Yergin, optical diode, and public-data rules."""
        self.assertIn("Daniel Yergin", self.persona.system_prompt)
        self.assertIn("Public Data First", self.persona.system_prompt)
        self.assertIn("Daniel Yergin", self.persona.voice_bible)
        self.assertIn("Ghost in the Shell", self.persona.voice_bible)
        self.assertIn("aer.ca", self.persona.voice_bible)

    def test_example_seed_compiles_all_four_formats(self) -> None:
        """The Episode 1 example seed validates and compiles across all four target formats."""
        seed = self.persona.validate_seed(self.example_seed_path)
        for fmt in ("linkedin_flagship", "explainer_video", "github_playbook", "x_thread"):
            payload = self.persona.compile_prompt(seed, fmt)
            self.assertEqual(payload["format"], fmt)
            self.assertEqual(payload["episode_id"], "ep01-calgary-compression-bridge")
            self.assertIn(f"TARGET FORMAT: {fmt}", payload["user_prompt"])
            self.assertGreaterEqual(len(payload["public_data_anchors"]), 3)

    def test_missing_required_field_raises(self) -> None:
        """Omitting gut_emotion fails validation."""
        bad = copy.deepcopy(self.example_raw)
        del bad["gut_emotion"]
        with self.assertRaises(PersonaValidationError):
            EpisodeSeed(bad, self.persona.schema)

    def test_empty_public_data_anchors_raises(self) -> None:
        """Empty public_data_anchors violates the public-data-first epistemic rule."""
        bad = copy.deepcopy(self.example_raw)
        bad["public_data_anchors"] = []
        with self.assertRaises(PersonaValidationError):
            EpisodeSeed(bad, self.persona.schema)

    def test_banned_hype_phrase_raises(self) -> None:
        """Synthetic AI slop or overclaimed automation phrases fail validation."""
        for phrase in ("replace all corporate functions", "game-changer"):
            bad = copy.deepcopy(self.example_raw)
            bad["contrarian_bet"] = f"This will {phrase} overnight."
            with self.assertRaises(PersonaValidationError):
                EpisodeSeed(bad, self.persona.schema)

    def test_unsupported_target_format_raises(self) -> None:
        """Requesting an unknown target format fails validation."""
        bad = copy.deepcopy(self.example_raw)
        bad["target_formats"] = ["tiktok_dance"]
        with self.assertRaises(PersonaValidationError):
            EpisodeSeed(bad, self.persona.schema)

        seed = self.persona.validate_seed(self.example_seed_path)
        with self.assertRaises(PersonaValidationError):
            self.persona.compile_prompt(seed, "unknown_format")

    def test_six_layer_quality_gate_rejects_missing_layer(self) -> None:
        """Removing any required Hermes cognitive layer fails persona loading."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            shutil.copy2(PERSONA_DIR / "system-prompt.md", tmp_dir / "system-prompt.md")
            shutil.copy2(PERSONA_DIR / "myung-seed-schema.yaml", tmp_dir / "myung-seed-schema.yaml")
            stripped = self.persona.voice_bible.replace(
                "## Layer 4: Decision Framework", "## Removed Decision Section"
            )
            (tmp_dir / "authority-persona.md").write_text(stripped, encoding="utf-8")
            with self.assertRaises(PersonaValidationError) as ctx:
                AuthorityPersona(tmp_dir)
            self.assertIn("Layer 4: Decision Framework", str(ctx.exception))

    def test_hermes_skill_stack_loads_and_verifies_nine_skills(self) -> None:
        """Hermes skill stack loads 9 skills and confirms every SKILL.md exists on disk."""
        stack: HermesSkillStack = self.persona.load_skill_stack()
        self.assertEqual(len(stack.skills), 9)
        skill_names = {s.name for s in stack.skills}
        self.assertIn("first-principles", skill_names)
        self.assertIn("no-fabricated-sources", skill_names)
        self.assertIn("persona-loading-quality-gate", skill_names)
        verified_paths = stack.verify_mirror_files()
        self.assertEqual(len(verified_paths), 9)
        self.assertTrue(all(p.is_file() for p in verified_paths))

    def test_system_prompt_enforces_first_principles_and_no_fabricated_sources(self) -> None:
        """System prompt explicitly mandates First Principles and Tier A/B/C verification."""
        self.assertIn("First Principles", self.persona.system_prompt)
        self.assertIn("Tier A", self.persona.system_prompt)
        self.assertIn("I don't have a source for that.", self.persona.system_prompt)


if __name__ == "__main__":
    unittest.main()
