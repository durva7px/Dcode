from pathlib import Path

import yaml


def skill_dirs():
    # project skills (in the folder dcode runs in) first, so they win on name clashes
    return [
        Path.cwd() / ".agents" / "skills",
        Path.home() / ".agents" / "skills",
    ]


def find_skills():
    """Map each skill name to its description and SKILL.md path."""
    skills = {}
    for directory in skill_dirs():
        for path in sorted(directory.glob("*/SKILL.md")):
            try:
                _, frontmatter, _ = path.read_text(encoding="utf-8").split("---", 2)
                meta = yaml.safe_load(frontmatter) or {}
                name = meta["name"]
                description = " ".join(meta["description"].split())
            except (ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError):
                continue  # skip malformed skill files
            skills.setdefault(name, {"description": description, "path": path})
    return skills


def skills_prompt():
    skills = find_skills()
    if not skills:
        return "No skills available."
    return "\n".join(f"- {name}: {s['description']}" for name, s in skills.items())


def read_skill(name: str) -> str:
    """Open a skill and return its full instructions."""
    skills = find_skills()
    if name not in skills:
        return f"No skill named '{name}'."
    return skills[name]["path"].read_text(encoding="utf-8")


if __name__ == "__main__":
    # python -m dcode.skills lists the skills dcode would find from this folder
    print(skills_prompt())