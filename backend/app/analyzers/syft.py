"""Syft adapter: CycloneDX SBOM of the scanned repository (FR-AN-6).

Produces no findings; the SBOM is returned as an artifact. Syft runs with our
own config (no repository .syft.yaml), offline, from a working directory
outside the repository.
"""

import json
import tempfile
from pathlib import Path

from app.analyzers.base import Analyzer, AnalyzerContext, AnalyzerOutputError, parse_json
from app.analyzers.models import NormalizedFinding
from app.analyzers.process import read_capped, run_tool

CONFIG_PATH = Path(__file__).parent / "config" / "syft.yaml"
MAX_SBOM_BYTES = 16 * 1024 * 1024


class SyftAnalyzer(Analyzer):
    name = "syft"
    executable = "syft"

    def version(self, ctx: AnalyzerContext) -> str | None:
        try:
            out = run_tool(
                [self.tool_path(ctx), "version", "-o", "json"], cwd=ctx.source, timeout_s=30
            )
            return str(json.loads(out.stdout).get("version"))[:32] or None
        except Exception:
            return None

    def analyze(self, ctx: AnalyzerContext) -> tuple[list[NormalizedFinding], int]:
        source = ctx.source.resolve()
        with tempfile.TemporaryDirectory(prefix="cs-syft-") as tmp:
            out = Path(tmp) / "sbom.cdx.json"
            argv = [
                self.tool_path(ctx),
                "scan",
                f"dir:{source}",
                "-c",
                str(CONFIG_PATH),
                "-o",
                f"cyclonedx-json={out}",
                "-q",
            ]
            result = run_tool(argv, cwd=Path(tmp), timeout_s=ctx.settings.analyzer_timeout_s)
            if result.returncode != 0 or not out.exists():
                raise AnalyzerOutputError(f"syft exited with {result.returncode}")
            sbom = parse_json(read_capped(out, MAX_SBOM_BYTES))
        if not isinstance(sbom, dict) or sbom.get("bomFormat") != "CycloneDX":
            raise AnalyzerOutputError("unexpected syft output")
        _strip_local_paths(sbom, str(source))
        self.artifacts = {"sbom": sbom}
        return [], 0


def _strip_local_paths(sbom: dict[str, object], root: str) -> None:
    """Remove the worker's workspace path so the SBOM only contains repository paths."""
    text = json.dumps(sbom)
    for variant in {root, root.replace("\\", "/"), root.replace("\\", "\\\\")}:
        text = text.replace(variant, "")
    sbom.clear()
    sbom.update(json.loads(text))
