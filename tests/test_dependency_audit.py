"""The audit job's exceptions (.github/workflows/test.yml) rest on what Vixl does not call; hold that here."""

from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_pillow_imagemath_exception_still_holds():
    """CVE-2026-137940 crashes Pillow's ImageMath integer divide and modulo on a crafted image. The audit job
    excepts it because Vixl never calls ImageMath; code that starts to must drop the exception first."""
    workflow = ROOT / ".github" / "workflows" / "test.yml"
    if not workflow.is_file():
        pytest.skip("the workflow is not part of the source distribution")
    if "--ignore-vuln CVE-2026-137940" not in workflow.read_text(encoding="utf-8"):
        return  # The exception is gone (a fixed Pillow shipped); delete this test with it.
    users = [str(path.relative_to(ROOT)) for path in sorted((ROOT / "src").rglob("*.py"))
             if re.search(r"\bImageMath\b", path.read_text(encoding="utf-8"))]
    assert not users, f"ImageMath is used in {users}: remove the CVE-2026-137940 exception from the audit job first"
