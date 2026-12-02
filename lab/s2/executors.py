"""Section 2 · ways to run N tasks.  YOU EDIT THIS FILE.

Every runner takes the same arguments and returns the list of results in task order:
    run_xxx(fn, tasks, n) -> list
where `tasks` is a list of tuples of ints and `fn(*task)` does one unit of work.

Use run_async for IO work with an asynchronous workload, such as the async variant of W3.
"""
from __future__ import annotations

import asyncio
import multiprocessing
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from itertools import repeat


def run_sequential(fn, tasks, n=1):
    return [fn(*t) for t in tasks]


def run_threads(fn, tasks, n):
    with ThreadPoolExecutor(max_workers=n) as ex:
        return list(ex.map(lambda t: fn(*t), tasks))


def _call_task(fn, task):
    return fn(*task)


def run_processes(fn, tasks, n):
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=n, mp_context=context) as ex:
        return list(ex.map(_call_task, repeat(fn), tasks))


async def run_async(afn, tasks, n):
    """Run `afn(*task)` coroutines with at most n in flight. Return results in task order."""
    if n < 1:
        raise ValueError("n must be at least 1")
    limit = asyncio.Semaphore(n)

    async def run_one(task):
        async with limit:
            return await afn(*task)

    return await asyncio.gather(*(run_one(task) for task in tasks))


RUNNERS = {"sequential": run_sequential, "threads": run_threads, "processes": run_processes}
