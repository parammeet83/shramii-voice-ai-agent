"""Run PostgreSQL and MongoDB from the project folder, without Docker or administrator rights.

    python scripts/local_databases.py start  [postgres|mongodb|all]
    python scripts/local_databases.py stop   [postgres|mongodb|all]
    python scripts/local_databases.py status

PostgreSQL uses the programs of an installed PostgreSQL, but its own data folder and port, so an
existing PostgreSQL service is never touched. MongoDB uses tools/mongodb. All data is under
tools/data. The two databases start and stop independently.
"""

import argparse
import contextlib
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from pymongo import MongoClient
from pymongo.errors import AutoReconnect, OperationFailure, PyMongoError

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS = REPO_ROOT / "tools"
POSTGRES_DATA = TOOLS / "data" / "postgres"
MONGODB_DATA = TOOLS / "data" / "mongodb"
LOGS = TOOLS / "logs"
HOST = "127.0.0.1"
START_TIMEOUT_SECONDS = 60
EXE = ".exe" if os.name == "nt" else ""


class LocalDatabaseError(RuntimeError):
    """A problem the person running the script can fix."""


def setting(name: str) -> str:
    value = os.environ.get(name) or dotenv_values(REPO_ROOT / ".env").get(name)
    if not value:
        raise LocalDatabaseError(f"{name} is not set. Run: python scripts/create_env.py")
    return value


def port_is_open(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex((HOST, port)) == 0


def wait_for_port(port: int, name: str, log: Path) -> None:
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while not port_is_open(port):
        if time.monotonic() > deadline:
            raise LocalDatabaseError(f"{name} did not start on port {port}. See {log}")
        time.sleep(0.5)


# --- PostgreSQL ---


def postgres_program(name: str) -> str:
    """Find a PostgreSQL program in POSTGRES_BIN, on PATH, or in the default Windows folder."""
    folders = [Path(os.environ["POSTGRES_BIN"])] if "POSTGRES_BIN" in os.environ else []
    installed = Path(os.environ.get("PROGRAMFILES", "/nonexistent")) / "PostgreSQL"
    folders += sorted(
        installed.glob("*/bin"),
        key=lambda path: int(path.parent.name) if path.parent.name.isdigit() else 0,
        reverse=True,
    )
    for folder in folders:
        if (folder / f"{name}{EXE}").is_file():
            return str(folder / f"{name}{EXE}")
    found = shutil.which(name)
    if found:
        return found
    raise LocalDatabaseError(
        f"{name} was not found. Install PostgreSQL 14+ or set POSTGRES_BIN to its bin folder"
    )


def postgres_running() -> bool:
    if not (POSTGRES_DATA / "PG_VERSION").exists():
        return False
    result = subprocess.run(
        [postgres_program("pg_ctl"), "status", "-D", str(POSTGRES_DATA)],
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


def start_postgres() -> None:
    port = int(setting("POSTGRES_PORT"))
    if postgres_running():
        print(f"PostgreSQL is already running on port {port}")
    else:
        if port_is_open(port):
            raise LocalDatabaseError(f"Port {port} is in use. Change POSTGRES_PORT in .env")
        if not (POSTGRES_DATA / "PG_VERSION").exists():
            create_postgres_cluster()
        LOGS.mkdir(parents=True, exist_ok=True)
        log = LOGS / "postgres.log"
        # DEVNULL matters on Windows: the server would otherwise keep this script's output open.
        subprocess.run(
            [
                postgres_program("pg_ctl"),
                "start",
                "-w",
                "-D",
                str(POSTGRES_DATA),
                "-l",
                str(log),
                "-o",
                f"-p {port} -c listen_addresses={HOST}",
            ],
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        wait_for_port(port, "PostgreSQL", log)
        print(f"PostgreSQL started on port {port}")
    create_postgres_database(port)


def create_postgres_cluster() -> None:
    POSTGRES_DATA.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        password_file = Path(folder) / "password"
        password_file.write_text(setting("POSTGRES_PASSWORD"), encoding="utf-8")
        result = subprocess.run(
            [
                postgres_program("initdb"),
                "-D",
                str(POSTGRES_DATA),
                f"--username={setting('POSTGRES_USER')}",
                f"--pwfile={password_file}",
                "--auth=scram-sha-256",
                "--encoding=UTF8",
                "--locale=C",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    if result.returncode != 0:
        raise LocalDatabaseError(f"initdb failed: {result.stderr.strip()}")
    print(f"Created a PostgreSQL data folder in {POSTGRES_DATA}")


def create_postgres_database(port: int) -> None:
    name = setting("POSTGRES_DB")
    with psycopg.connect(
        host=HOST,
        port=port,
        user=setting("POSTGRES_USER"),
        password=setting("POSTGRES_PASSWORD"),
        dbname="postgres",
        autocommit=True,
        connect_timeout=10,
    ) as connection:
        found = connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))
        if found.fetchone() is None:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            print(f"Created database {name}")


def stop_postgres() -> None:
    if not postgres_running():
        print("PostgreSQL is not running")
        return
    subprocess.run(
        [postgres_program("pg_ctl"), "stop", "-w", "-m", "fast", "-D", str(POSTGRES_DATA)],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    print("PostgreSQL stopped")


# --- MongoDB ---


def mongod_program() -> str:
    bundled = TOOLS / "mongodb" / "bin" / f"mongod{EXE}"
    if bundled.is_file():
        return str(bundled)
    found = shutil.which("mongod")
    if found:
        return found
    raise LocalDatabaseError(
        f"mongod was not found in {bundled.parent}. Run scripts/mongodb-install.ps1"
    )


def mongo_admin(port: int, *, signed_in: bool) -> MongoClient[dict[str, Any]]:
    return MongoClient(
        HOST,
        port,
        serverSelectionTimeoutMS=5000,
        directConnection=True,
        username=setting("MONGO_USER") if signed_in else None,
        password=setting("MONGO_PASSWORD") if signed_in else None,
    )


def start_mongodb() -> None:
    port = int(setting("MONGO_PORT"))
    if port_is_open(port):
        # Signing in proves that the server on this port is ours and not another program.
        try:
            with mongo_admin(port, signed_in=True) as client:
                client.admin.command("connectionStatus")
        except PyMongoError as exc:
            raise LocalDatabaseError(
                f"Port {port} is in use by something else. Change MONGO_PORT in .env"
            ) from exc
        print(f"MongoDB is already running on port {port}")
        return

    MONGODB_DATA.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    log = LOGS / "mongodb.log"
    # The server must outlive this script and the terminal that ran it.
    flags = (
        subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined,unused-ignore]
        if os.name == "nt"
        else 0
    )
    subprocess.Popen(
        [
            mongod_program(),
            f"--dbpath={MONGODB_DATA}",
            f"--port={port}",
            f"--bind_ip={HOST}",
            f"--logpath={log}",
            "--logappend",
            "--auth",
            # The default cache is half of all memory, which is too much for a small laptop.
            "--wiredTigerCacheSizeGB=0.25",
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        start_new_session=os.name != "nt",
    )
    wait_for_port(port, "MongoDB", log)
    create_mongodb_user(port)
    print(f"MongoDB started on port {port}")


def create_mongodb_user(port: int) -> None:
    """Create the admin user on first start.

    With --auth on and no users yet, MongoDB lets a local connection create the first one.
    """
    with mongo_admin(port, signed_in=False) as client:
        try:
            client.admin.command(
                "createUser",
                setting("MONGO_USER"),
                pwd=setting("MONGO_PASSWORD"),
                roles=["root"],
            )
            print("Created the MongoDB user")
        except OperationFailure:
            # A user already exists. The sign-in below proves it is the right one.
            pass
    try:
        with mongo_admin(port, signed_in=True) as client:
            client.admin.command("connectionStatus")
    except OperationFailure as exc:
        raise LocalDatabaseError(
            "MongoDB rejected MONGO_USER and MONGO_PASSWORD from .env. They must match the values "
            f"used when {MONGODB_DATA} was created"
        ) from exc


def stop_mongodb() -> None:
    port = int(setting("MONGO_PORT"))
    if not port_is_open(port):
        print("MongoDB is not running")
        return
    # The server closes the connection as it shuts down, which raises AutoReconnect.
    with mongo_admin(port, signed_in=True) as client, contextlib.suppress(AutoReconnect):
        client.admin.command("shutdown")
    print("MongoDB stopped")


def show_status() -> None:
    for name, key in (("PostgreSQL", "POSTGRES_PORT"), ("MongoDB", "MONGO_PORT")):
        port = int(setting(key))
        print(f"{name}: {'listening' if port_is_open(port) else 'not running'} on port {port}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the databases without Docker")
    parser.add_argument("action", choices=["start", "stop", "status"])
    parser.add_argument(
        "database", nargs="?", choices=["postgres", "mongodb", "all"], default="all"
    )
    args = parser.parse_args()
    actions = {
        "start": {"postgres": start_postgres, "mongodb": start_mongodb},
        "stop": {"postgres": stop_postgres, "mongodb": stop_mongodb},
    }
    try:
        if args.action == "status":
            show_status()
            return 0
        for name, action in actions[args.action].items():
            if args.database in (name, "all"):
                action()
    except LocalDatabaseError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
