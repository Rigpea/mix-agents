from pathlib import Path

from mix_agents.departments.common import register_yaml_pack

register_yaml_pack(Path(__file__).resolve().parent)
