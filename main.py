
from pathlib import Path

from config.settings import settings
from logging_config import setup_logger


BASE_DIR = Path(__file__).resolve().parent


def main():
    logger = setup_logger()

    print("=" * 45)
    print("AUTONOMOUS AI RESEARCH LAB")
    print("=" * 45)

    logger.info("Research Lab started")
    logger.info(f"Project directory: {BASE_DIR}")
    logger.info(f"Environment: {settings.app_env}")
    logger.info(f"System status: READY")


if __name__ == "__main__":
    main()
