from app.analyzers.bandit import BanditAnalyzer
from app.analyzers.base import Analyzer, AnalyzerContext
from app.analyzers.gitleaks import GitleaksAnalyzer
from app.analyzers.models import AnalyzerResult
from app.analyzers.osv import OsvScannerAnalyzer
from app.analyzers.ruff import RuffAnalyzer
from app.analyzers.syft import SyftAnalyzer


def default_analyzers() -> list[Analyzer]:
    return [
        BanditAnalyzer(),
        GitleaksAnalyzer(),
        RuffAnalyzer(),
        OsvScannerAnalyzer(),
        SyftAnalyzer(),
    ]


def run_analyzers(
    ctx: AnalyzerContext, analyzers: list[Analyzer] | None = None
) -> list[AnalyzerResult]:
    """Run every analyzer independently; one failure never stops the others."""
    return [analyzer.run(ctx) for analyzer in (analyzers or default_analyzers())]
