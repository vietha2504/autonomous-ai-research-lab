
from pathlib import Path
from dotenv import load_dotenv
from logging_config import setup_logger
import os


BASE_DIR = Path(__file__).resolve().parent


def main():
    load_dotenv(BASE_DIR / ".env")

    logger = setup_logger()

    print("=" * 45)
    print("AUTONOMOUS AI RESEARCH LAB")
    print("=" * 45)

    logger.info("Research Lab started")
    logger.info(f"Project directory: {BASE_DIR}")
    logger.info(f"Environment: {os.getenv('APP_ENV', 'not configured')}")
    logger.info("System status: READY")


if __name__ == "__main__":
    main()
    