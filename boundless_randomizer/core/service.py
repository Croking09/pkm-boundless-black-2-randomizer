"""Application workflow for generating a randomized ROM."""

from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Generic, Protocol, TypeVar

from .config import normalize_options
from .errors import require

Plan = TypeVar("Plan")


class RomRepository(Protocol[Plan]):
    def plan(
        self, source: Path, seed: str, options: set[str]
    ) -> tuple[Plan, list[str]]: ...

    def write(
        self, source: Path, output: Path, patch: Plan
    ) -> AbstractContextManager[None]: ...


ReportWriter = Callable[[Path, Path, str, set[str], list[str], bool], list[str]]


class RandomizerService(Generic[Plan]):
    def __init__(self, repository: RomRepository[Plan], report_writer: ReportWriter):
        self.repository = repository
        self.report_writer = report_writer

    def save(
        self,
        path,
        output,
        seed: str,
        options: Iterable[str] | None = None,
        spoilers: bool = True,
    ):
        source, target = Path(path), Path(output)
        require(source.resolve() != target.resolve(), "No sobrescribas la ROM original")
        require(not target.exists(), "El archivo de salida existe. Elige otro nombre.")
        selected = normalize_options(options)
        patch, summary = self.repository.plan(source, seed, selected)
        with self.repository.write(source, target, patch):
            return self.report_writer(source, target, seed, selected, summary, spoilers)
