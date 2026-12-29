from datetime import date
from pathlib import Path
import runpy

import yaml
from packaging.version import Version

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
# CITATION.cff describes the release. pyproject.toml may be ahead during development.
RELEASE_VERSION = "0.11.0"
RELEASE_DATE = date(2026, 12, 28)
ZENODO_CONCEPT_DOI = "10.5281/zenodo.15477459"


def test_release_metadata_is_consistent():
    project_metadata = tomllib.loads((REPOSITORY_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    citation_metadata = yaml.safe_load((REPOSITORY_ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    docs_metadata = runpy.run_path(str(REPOSITORY_ROOT / "docs" / "conf.py"))

    working_version = project_metadata["project"]["version"]
    assert Version(working_version) >= Version(RELEASE_VERSION)
    assert citation_metadata["version"] == RELEASE_VERSION
    assert citation_metadata["date-released"] == RELEASE_DATE
    assert citation_metadata["doi"] == ZENODO_CONCEPT_DOI
    assert docs_metadata["version"] == working_version
    assert docs_metadata["release"] == working_version

    release_heading = f"## [{RELEASE_VERSION}] - {RELEASE_DATE:%Y / %m / %d}"
    for filename in ("CHANGELOG.md", "docs/changelog.md"):
        changelog = (REPOSITORY_ROOT / filename).read_text(encoding="utf-8")
        assert release_heading in changelog.splitlines()
