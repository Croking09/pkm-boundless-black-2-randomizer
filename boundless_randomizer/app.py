"""Assemble the application with its Boundless Black 2 adapters."""

from .core.service import RandomizerService
from .infrastructure.reporting import write_reports
from .infrastructure.repository import BoundlessBlack2Repository

service = RandomizerService(BoundlessBlack2Repository(), write_reports)
