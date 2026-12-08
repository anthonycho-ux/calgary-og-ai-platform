"""Object-oriented loader, validator, and prompt compiler for the Authority Persona."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class PersonaValidationError(ValueError):
    """Raised when a persona definition, skill stack, or Myung 10% seed fails validation."""


@dataclass(frozen=True)
class PublicDataAnchor:
    """Represents a verifiable public dataset anchoring an episode or playbook module."""

    source: str
    dataset: str
    purpose: str

    @classmethod
    def from_dict(cls, raw: Any, index: int) -> PublicDataAnchor:
        """Validate and construct a PublicDataAnchor from a raw mapping."""
        if not isinstance(raw, dict):
            raise PersonaValidationError(
                f"public_data_anchors[{index}] must be a mapping with source, dataset, purpose."
            )
        values: dict[str, str] = {}
        for key in ("source", "dataset", "purpose"):
            val = raw.get(key)
            if not isinstance(val, str) or not val.strip():
                raise PersonaValidationError(
                    f"public_data_anchors[{index}].{key} must be a non-empty string."
                )
            values[key] = val.strip()
        return cls(**values)


@dataclass(frozen=True)
class HermesSkillEntry:
    """Represents one loaded skill entry from the local Hermes skill mirror."""

    name: str
    skill_file: str
    role: str
    when_to_apply: str

    @classmethod
    def from_dict(cls, raw: Any, index: int) -> HermesSkillEntry:
        """Validate and construct a HermesSkillEntry from a YAML mapping."""
        if not isinstance(raw, dict):
            raise PersonaValidationError(f"skills[{index}] must be a mapping.")
        values: dict[str, str] = {}
        for key in ("name", "skill_file", "role", "when_to_apply"):
            val = raw.get(key)
            if not isinstance(val, str) or not val.strip():
                raise PersonaValidationError(
                    f"skills[{index}].{key} must be a non-empty string."
                )
            values[key] = val.strip()
        return cls(**values)


class HermesSkillStack:
    """Loads and verifies the selected Hermes skills against the local mirror on disk."""

    def __init__(self, stack_path: Path) -> None:
        """Parse hermes-skill-stack.yaml and validate its structure."""
        if not stack_path.exists():
            raise PersonaValidationError(f"Missing Hermes skill stack file: {stack_path}")
        try:
            loaded = yaml.safe_load(stack_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise PersonaValidationError(f"Invalid YAML in {stack_path}: {exc}") from exc
        if not isinstance(loaded, dict):
            raise PersonaValidationError(f"Skill stack must parse to a mapping: {stack_path}")

        mirror_root_raw = loaded.get("mirror_root")
        if not isinstance(mirror_root_raw, str) or not mirror_root_raw.strip():
            raise PersonaValidationError("Skill stack missing non-empty 'mirror_root'.")
        self.mirror_root = Path(mirror_root_raw.strip()).expanduser()

        raw_skills = loaded.get("skills")
        if not isinstance(raw_skills, list) or not raw_skills:
            raise PersonaValidationError("Skill stack 'skills' must be a non-empty list.")
        self.skills = [HermesSkillEntry.from_dict(item, idx) for idx, item in enumerate(raw_skills)]

    def verify_mirror_files(self) -> list[Path]:
        """Verify every declared skill SKILL.md exists in mirror_root and return resolved paths."""
        if not self.mirror_root.exists():
            raise PersonaValidationError(f"Hermes skill mirror root not found: {self.mirror_root}")
        resolved: list[Path] = []
        missing: list[str] = []
        for entry in self.skills:
            candidate = self.mirror_root / entry.skill_file
            if not candidate.is_file():
                missing.append(str(candidate))
            else:
                resolved.append(candidate)
        if missing:
            raise PersonaValidationError(
                f"Missing Hermes skill files in mirror: {', '.join(missing)}"
            )
        return resolved


class EpisodeSeed:
    """Encapsulates and validates a Myung 10% human episode seed."""

    _STRING_FIELDS: tuple[str, ...] = (
        "episode_id",
        "working_title",
        "resume_fact",
        "scene",
        "gut_emotion",
        "endgame_lightbulb",
        "contrarian_bet",
        "personal_stake",
        "nda_boundaries",
    )

    def __init__(self, raw_data: dict[str, Any], schema: dict[str, Any]) -> None:
        """Validate raw seed data against the persona schema."""
        if not isinstance(raw_data, dict):
            raise PersonaValidationError("Episode seed YAML must parse to a mapping.")
        self._raw = dict(raw_data)
        self._schema = dict(schema)
        self.anchors: list[PublicDataAnchor] = []
        self.target_formats: list[str] = []
        self._validate()

    @classmethod
    def from_yaml_file(cls, seed_path: Path, schema: dict[str, Any]) -> EpisodeSeed:
        """Load and validate an EpisodeSeed from a YAML file path."""
        if not seed_path.exists():
            raise PersonaValidationError(f"Seed file not found: {seed_path}")
        try:
            loaded = yaml.safe_load(seed_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise PersonaValidationError(f"Invalid YAML in {seed_path}: {exc}") from exc
        return cls(loaded, schema)

    def _validate(self) -> None:
        """Run structural, public-data-first, format, and anti-hype checks."""
        required = self._schema.get("required_fields", [])
        for field_name in required:
            if field_name not in self._raw or self._raw[field_name] is None:
                raise PersonaValidationError(f"Missing required seed field: '{field_name}'.")

        for field_name in self._STRING_FIELDS:
            val = self._raw.get(field_name)
            if not isinstance(val, str) or not val.strip():
                raise PersonaValidationError(
                    f"Seed field '{field_name}' must be a non-empty string."
                )

        self._validate_anchors()
        self._validate_formats()
        self._validate_banned_phrases()

    def _validate_anchors(self) -> None:
        """Ensure at least one structured public_data_anchor is present."""
        raw_anchors = self._raw.get("public_data_anchors")
        if not isinstance(raw_anchors, list) or not raw_anchors:
            raise PersonaValidationError(
                "Seed field 'public_data_anchors' must be a non-empty list (public data first)."
            )
        self.anchors = [
            PublicDataAnchor.from_dict(item, idx) for idx, item in enumerate(raw_anchors)
        ]

    def _validate_formats(self) -> None:
        """Ensure target_formats is a non-empty subset of schema allowed_formats."""
        allowed = set(self._schema.get("allowed_formats", []))
        raw_formats = self._raw.get("target_formats")
        if not isinstance(raw_formats, list) or not raw_formats:
            raise PersonaValidationError("Seed field 'target_formats' must be a non-empty list.")
        validated: list[str] = []
        for fmt in raw_formats:
            if not isinstance(fmt, str) or fmt not in allowed:
                raise PersonaValidationError(
                    f"Unsupported target_format '{fmt}'. Allowed: {sorted(allowed)}."
                )
            validated.append(fmt)
        self.target_formats = validated

    def _validate_banned_phrases(self) -> None:
        """Reject synthetic AI slop or legally imprecise hype phrases in narrative fields."""
        banned = [str(p).lower() for p in self._schema.get("banned_hype_phrases", [])]
        for field_name in self._STRING_FIELDS:
            text_lower = str(self._raw[field_name]).lower()
            for phrase in banned:
                if phrase and phrase in text_lower:
                    raise PersonaValidationError(
                        f"Banned hype phrase '{phrase}' found in seed field '{field_name}'."
                    )

    @property
    def episode_id(self) -> str:
        """Return the episode identifier."""
        return str(self._raw["episode_id"]).strip()

    def render_seed_brief(self, target_format: str) -> str:
        """Format the validated Myung 10% seed into a structured user prompt brief."""
        anchor_lines = "\n".join(
            f"- [{a.source}] {a.dataset}: {a.purpose}" for a in self.anchors
        )
        return (
            f"TARGET FORMAT: {target_format}\n"
            f"EPISODE ID: {self.episode_id}\n"
            f"WORKING TITLE: {self._raw['working_title'].strip()}\n\n"
            f"1. RESUME FACT:\n{self._raw['resume_fact'].strip()}\n\n"
            f"2. PHYSICAL SCENE:\n{self._raw['scene'].strip()}\n\n"
            f"3. GUT EMOTION (HUMAN 10%):\n{self._raw['gut_emotion'].strip()}\n\n"
            f"4. END-GAME LIGHTBULB:\n{self._raw['endgame_lightbulb'].strip()}\n\n"
            f"5. CONTRARIAN BET:\n{self._raw['contrarian_bet'].strip()}\n\n"
            f"6. PERSONAL STAKE (CALGARY + SF):\n{self._raw['personal_stake'].strip()}\n\n"
            f"7. PUBLIC DATA ANCHORS (NO UNGROUNDED ASSUMPTIONS):\n{anchor_lines}\n\n"
            f"8. NDA & SAFETY BOUNDARIES:\n{self._raw['nda_boundaries'].strip()}\n"
        )


class AuthorityPersona:
    """Loads the Authority Persona, enforces Hermes's 6-layer quality gate, and compiles prompts."""

    REQUIRED_HERMES_LAYERS: tuple[str, ...] = (
        "## Layer 1: Identity",
        "## Layer 2: Knowledge Tiers",
        "## Layer 3: Cognitive Style",
        "## Layer 4: Decision Framework",
        "## Layer 5: Voice & Communication",
        "## Layer 6: Behavioral Directives",
    )

    def __init__(self, persona_dir: Path | None = None) -> None:
        """Initialize the persona from disk and validate required artifacts and layers."""
        self.persona_dir = persona_dir or Path(__file__).resolve().parent
        self.system_prompt = self._read_required_text("system-prompt.md")
        self.voice_bible = self._read_required_text("authority-persona.md")
        self.schema = self._load_schema("myung-seed-schema.yaml")
        self._validate_six_layers()

    def _read_required_text(self, filename: str) -> str:
        """Read a required UTF-8 markdown file from persona_dir."""
        path = self.persona_dir / filename
        if not path.exists():
            raise PersonaValidationError(f"Missing persona file: {path}")
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            raise PersonaValidationError(f"Persona file is empty: {path}")
        return content

    def _load_schema(self, filename: str) -> dict[str, Any]:
        """Load and verify the YAML seed schema."""
        path = self.persona_dir / filename
        if not path.exists():
            raise PersonaValidationError(f"Missing schema file: {path}")
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise PersonaValidationError(f"Schema file must parse to a mapping: {path}")
        return loaded

    def _validate_six_layers(self) -> None:
        """Enforce Hermes persona-loading-quality-gate 6-layer structure."""
        missing = [
            heading
            for heading in self.REQUIRED_HERMES_LAYERS
            if heading not in self.voice_bible
        ]
        if missing:
            raise PersonaValidationError(
                f"Authority persona fails 6-layer quality gate; missing: {', '.join(missing)}"
            )

    def load_skill_stack(self) -> HermesSkillStack:
        """Load the optional/companion Hermes skill stack manifest from persona_dir."""
        return HermesSkillStack(self.persona_dir / "hermes-skill-stack.yaml")

    def validate_seed(self, seed_path: Path) -> EpisodeSeed:
        """Load and validate an episode seed YAML file."""
        return EpisodeSeed.from_yaml_file(seed_path, self.schema)

    def compile_prompt(self, seed: EpisodeSeed, target_format: str) -> dict[str, Any]:
        """Compile a validated EpisodeSeed into a ready-to-run prompt payload."""
        allowed = set(self.schema.get("allowed_formats", []))
        if target_format not in allowed:
            raise PersonaValidationError(
                f"Unsupported target_format '{target_format}'. Allowed: {sorted(allowed)}."
            )
        if target_format not in seed.target_formats:
            raise PersonaValidationError(
                f"Format '{target_format}' is not enabled in seed '{seed.episode_id}'."
            )
        return {
            "episode_id": seed.episode_id,
            "format": target_format,
            "system_prompt": self.system_prompt,
            "user_prompt": seed.render_seed_brief(target_format),
            "public_data_anchors": [
                {"source": a.source, "dataset": a.dataset, "purpose": a.purpose}
                for a in seed.anchors
            ],
        }


class PersonaCLI:
    """Command-line interface for verifying and compiling Authority Persona prompts."""

    def __init__(self, persona_dir: Path | None = None) -> None:
        """Bind the CLI to a persona directory."""
        self.persona_dir = persona_dir or Path(__file__).resolve().parent

    def build_parser(self) -> argparse.ArgumentParser:
        """Construct the CLI argument parser."""
        parser = argparse.ArgumentParser(
            description="Validate Myung 10% seeds and compile Authority Persona prompts."
        )
        parser.add_argument(
            "--seed",
            type=Path,
            default=self.persona_dir / "examples" / "ep01-calgary-seed.yaml",
            help="Path to an episode seed YAML file.",
        )
        parser.add_argument(
            "--format",
            type=str,
            default="linkedin_flagship",
            help="Target format to compile (ignored when --verify is set).",
        )
        parser.add_argument(
            "--json",
            action="store_true",
            help="Emit compiled prompt payload as JSON.",
        )
        parser.add_argument(
            "--verify",
            action="store_true",
            help="Verify 6-layer persona gate, Hermes skill stack, and all output formats.",
        )
        return parser

    def run(self, argv: list[str] | None = None) -> int:
        """Execute the CLI command and return an exit status code."""
        args = self.build_parser().parse_args(argv)
        persona = AuthorityPersona(self.persona_dir)
        seed = persona.validate_seed(args.seed)

        if args.verify:
            stack = persona.load_skill_stack()
            verified_paths = stack.verify_mirror_files()
            formats = persona.schema.get("allowed_formats", [])
            layer_count = len(persona.REQUIRED_HERMES_LAYERS)
            print(f"Persona verified: {self.persona_dir}")
            print(f"6-Layer Hermes Quality Gate: PASS ({layer_count}/{layer_count} layers)")
            print(
                f"Hermes Skill Stack: PASS ({len(verified_paths)}/{len(stack.skills)} "
                f"SKILL.md files verified in mirror)"
            )
            print(f"Example seed verified: {args.seed.name} ({seed.episode_id})")
            for fmt in formats:
                payload = persona.compile_prompt(seed, fmt)
                sys_len = len(payload["system_prompt"])
                usr_len = len(payload["user_prompt"])
                anchors = len(payload["public_data_anchors"])
                print(
                    f"  [OK] format={fmt} | system_chars={sys_len} "
                    f"| user_chars={usr_len} | public_anchors={anchors}"
                )
            return 0

        payload = persona.compile_prompt(seed, args.format)
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(f"=== SYSTEM PROMPT ({payload['format']}) ===")
            print(payload["system_prompt"])
            print(f"\n=== USER SEED BRIEF ({payload['episode_id']}) ===")
            print(payload["user_prompt"])
        return 0


def main() -> int:
    """CLI entrypoint."""
    return PersonaCLI().run()


if __name__ == "__main__":
    raise SystemExit(main())
