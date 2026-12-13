import asyncio
import logging
import os
import signal
import sys

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger("combined_runner")


async def main() -> int:
    commands = [
        ("telegram-bot", [sys.executable, "-m", "app"]),
        ("celery-worker", [
            sys.executable, "-m", "celery",
            "-A", "app.workers.celery_app:celery_app",
            "worker", "--loglevel=INFO", "--pool=solo",
        ]),
        ("celery-beat", [
            sys.executable, "-m", "celery",
            "-A", "app.workers.celery_app:celery_app",
            "beat", "--loglevel=INFO",
        ]),
    ]
    migration = await asyncio.create_subprocess_exec(sys.executable, "-m", "alembic", "upgrade", "head")
    migration_code = await migration.wait()
    if migration_code != 0:
        logger.error("Database migrations failed with code %s; services will not start.", migration_code)
        return migration_code

    processes = []
    stopping = asyncio.Event()
    loop = asyncio.get_running_loop()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stopping.set)
        except NotImplementedError:
            pass

    try:
        for name, command in commands:
            logger.info("Starting %s", name)
            process = await asyncio.create_subprocess_exec(*command)
            processes.append((name, process))

        waiters = {
            asyncio.create_task(process.wait()): (name, process)
            for name, process in processes
        }
        stop_task = asyncio.create_task(stopping.wait())
        done, pending = await asyncio.wait(
            [*waiters.keys(), stop_task],
            return_when=asyncio.FIRST_COMPLETED,
        )

        exit_code = 0
        if stop_task not in done:
            finished = next(task for task in done if task is not stop_task)
            name, _ = waiters[finished]
            exit_code = finished.result()
            logger.error("%s exited unexpectedly with code %s", name, exit_code)

        for task in pending:
            task.cancel()
        return exit_code
    finally:
        for name, process in processes:
            if process.returncode is None:
                logger.info("Stopping %s", name)
                process.terminate()
        await asyncio.gather(
            *(process.wait() for _, process in processes),
            return_exceptions=True,
        )


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
