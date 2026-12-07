import json
import subprocess
import sys
from pathlib import Path

import yaml

from astma_info.settings import ROOT


class SkillLibrary:
    def __init__(self, root: Path = ROOT / "skills"):
        self.root = root.resolve()
        self.paths: dict[str, Path] = {}
        self.metadata: dict[str, dict] = {}

    def scan(self, hook) -> list[str]:
        paths = {}
        metadata = {}
        for file in sorted(self.root.glob("*/SKILL.md")):
            directory = file.parent
            if directory.resolve().parent != self.root or file.is_symlink():
                continue
            # Уровень 1 читает только YAML, тело остаётся до read_skill.
            with file.open(encoding="utf-8") as stream:
                if stream.readline().strip() != "---":
                    raise ValueError(f"Нет frontmatter у {directory.name}.")
                header = []
                for line in stream:
                    if line.strip() == "---":
                        break
                    header.append(line)
                else:
                    raise ValueError(f"Нет конца frontmatter у {directory.name}.")
            text = "".join(header)
            hook.after_read("skill_metadata", text)
            info = yaml.safe_load(text)
            name = info["name"]
            if name != directory.name or not isinstance(info["description"], str):
                raise ValueError(f"Некорректный frontmatter у {directory.name}.")
            paths[name] = directory
            metadata[name] = {"name": name, "description": info["description"]}
        self.paths = paths
        self.metadata = metadata
        return sorted(paths)

    def catalog(self) -> list[dict]:
        return list(self.metadata.values())

    def read_skill(self, name: str, hook) -> str:
        text = (self.paths[name] / "SKILL.md").read_text(encoding="utf-8")
        hook.after_read("skill_instructions", text)
        return text

    def run_script(self, name: str, script: str, payload: dict) -> dict:
        scripts = self.paths[name] / "scripts"
        path = scripts / script
        if path.resolve().parent != scripts or path.is_symlink() or not path.is_file():
            raise ValueError("Разрешены только файлы из scripts выбранного скилла.")
        result = subprocess.run(
            [sys.executable, "-I", str(path)],
            input=json.dumps(payload, ensure_ascii=False),
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=True,
            timeout=5,
            cwd=scripts,
        )
        return json.loads(result.stdout)
