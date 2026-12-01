"""Assembles every chart module into a single registry, building each
figure exactly once at process start-up. Any failure is caught, logged to
``logs/errors.log`` and surfaced in the UI as an error card instead of
crashing the whole app.
"""

import traceback
from dataclasses import dataclass, field
from typing import Callable, Optional

from src.charts import (
    basic,
    financial,
    part_to_whole,
    matrix,
    maps,
    multivariate,
    polar,
    specialty,
    statistical,
    three_d,
)
from src.logging_setup import get_logger

logger = get_logger()

MODULES = [
    basic,
    statistical,
    part_to_whole,
    matrix,
    three_d,
    maps,
    polar,
    financial,
    multivariate,
    specialty,
]

@dataclass
class BuiltChart:
    id: str
    title: str
    category: str
    trace_type: str
    description: str
    figure: Optional[object] = None
    error: Optional[str] = None


@dataclass
class Registry:
    charts: list = field(default_factory=list)
    categories: list = field(default_factory=list)
    ok_count: int = 0
    error_count: int = 0


def build_registry() -> Registry:
    registry = Registry()
    seen_categories = []

    for module in MODULES:
        for spec in module.CHARTS:
            if spec["category"] not in seen_categories:
                seen_categories.append(spec["category"])
            try:
                fig = spec["build"]()
                registry.charts.append(
                    BuiltChart(
                        id=spec["id"],
                        title=spec["title"],
                        category=spec["category"],
                        trace_type=spec["trace_type"],
                        description=spec["description"],
                        figure=fig,
                    )
                )
                registry.ok_count += 1
            except Exception as exc:  # noqa: BLE001 - intentionally broad, this is a gallery of independent charts
                logger.error(
                    "Failed to build chart '%s' (trace_type=%s): %s\n%s",
                    spec["id"], spec["trace_type"], exc, traceback.format_exc(),
                )
                registry.charts.append(
                    BuiltChart(
                        id=spec["id"],
                        title=spec["title"],
                        category=spec["category"],
                        trace_type=spec["trace_type"],
                        description=spec["description"],
                        error=str(exc),
                    )
                )
                registry.error_count += 1

    registry.categories = seen_categories
    logger.info(
        "Registry build complete: %d succeeded, %d failed, out of %d attempted.",
        registry.ok_count, registry.error_count, registry.ok_count + registry.error_count,
    )
    return registry
