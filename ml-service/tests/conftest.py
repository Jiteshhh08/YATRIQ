import os
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]

# Allow `import app` when pytest is invoked from the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Keep the test suite hermetic. Local observed artefacts are intentionally
# git-ignored, so a developer may have them on disk. Tests must not silently
# switch into observed mode because of a local file.
os.environ["YATRIQ_DATA_RELEASE"] = str(
    REPOSITORY_ROOT / "data/processed/timetable_release.json"
)
os.environ["YATRIQ_OBSERVED_RELEASE"] = str(
    REPOSITORY_ROOT / "data/processed/__missing_observed_release.json"
)
os.environ["YATRIQ_OBSERVED_MODEL"] = str(
    REPOSITORY_ROOT / "ml-service/artifacts/__missing_observed_model.json"
)
