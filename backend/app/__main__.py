"""Run the API with the host and port from .env:  python -m app [--reload]"""

import argparse

import uvicorn

from app.core.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Shramii AI API")
    parser.add_argument("--reload", action="store_true", help="restart when the code changes")
    args = parser.parse_args()
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=args.reload,
        # app.core.logging sets up every logger, including uvicorn's
        log_config=None,
    )


if __name__ == "__main__":
    main()
