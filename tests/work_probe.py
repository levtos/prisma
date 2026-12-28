"""The real work process, which also notes how many job runtimes it still holds (#366)."""

import gc

from core_contracts import work_worker

run_job = work_worker.run


async def run(metadata, body, configuration, directory):
    await run_job(metadata, body, configuration, directory)
    gc.collect()
    held = sum(type(item) is work_worker.WorkerRuntime for item in gc.get_objects())
    with (directory / "held").open("a", encoding="ascii") as log:
        log.write(f"{held}\n")


if __name__ == "__main__":
    work_worker.run = run
    work_worker.main()
