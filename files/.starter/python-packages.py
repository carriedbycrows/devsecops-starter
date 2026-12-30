"""Prints the packages that a pyproject.toml asks for, tests included, one per line."""
import sys

try:
    import tomllib
except ImportError:  # Python 3.10 and older
    from pip._vendor import tomli as tomllib

with open(sys.argv[1], "rb") as f:
    settings = tomllib.load(f)
project = settings.get("project", {})
packages = list(project.get("dependencies", []))
for groups in (project.get("optional-dependencies", {}), settings.get("dependency-groups", {})):
    for name in ("dev", "test", "tests", "testing"):
        packages += [p for p in groups.get(name, []) if isinstance(p, str)]
print("\n".join(packages))
