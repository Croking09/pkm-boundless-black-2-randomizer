"""Application workflow for generating a randomized ROM."""

from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Generic, Protocol, TypeVar

from .config import DEFAULT_STAB_PERCENT, normalize_options, validate_stab_percent
from .errors import require

Plan = TypeVar("Plan")


class RomRepository(Protocol[Plan]):
    def plan(
        self, source: Path, seed: str, options: set[str], stab_percent: int
    ) -> tuple[Plan, list[str]]: ...

    def write(
        self, source: Path, output: Path, patch: Plan
    ) -> AbstractContextManager[None]: ...


ReportWriter = Callable[[Path, Path, str, set[str], list[str], bool, int], list[str]]


class RandomizerService(Generic[Plan]):
    def __init__(
        self, repository: RomRepository[Plan], report_writer: ReportWriter
    ) -> None:
        self.repository = repository
        self.report_writer = report_writer

    def save(
        self,
        path: str | Path,
        output: str | Path,
        seed: str,
        options: Iterable[str] | None = None,
        spoilers: bool = True,
        stab_percent: int = DEFAULT_STAB_PERCENT,
    ) -> list[str]:
        source, target = Path(path), Path(output)
        require(source.resolve() != target.resolve(), "No sobrescribas la ROM original")
        require(not target.exists(), "El archivo de salida existe. Elige otro nombre.")
        selected = normalize_options(options)
        stab_percent = validate_stab_percent(stab_percent)
        patch, summary = self.repository.plan(source, seed, selected, stab_percent)
        with self.repository.write(source, target, patch):
            return self.report_writer(
                source, target, seed, selected, summary, spoilers, stab_percent
            )
