"""Readiness is opt-in. The liveness endpoint never performs provider I/O."""

import asyncio
from typing import Protocol

from .models import Checks, Readiness
from .workflow import Workflow

PROBE_TIMEOUT = 3.0


class Checkable(Protocol):
    async def check(self) -> bool: ...


async def _probe(service: Checkable) -> bool:
    try:
        async with asyncio.timeout(PROBE_TIMEOUT):
            return await service.check()
    except Exception:  # noqa: BLE001 - report failure without disclosing dependency details
        return False


async def readiness(workflow: Workflow) -> Readiness:
    graph, repository, *classifiers = await asyncio.gather(
        _probe(workflow),
        _probe(workflow.cards),
        *(_probe(adapter) for adapter in workflow.classifiers.values()),
    )
    classifier = all(classifiers)
    return Readiness(
        status='ready' if classifier and graph and repository else 'unavailable',
        checks=Checks(classifier=classifier, graph=graph, repository=repository),
    )
