"""All settings in one place. Override any of them with environment variables."""
import os
from pathlib import Path

OWNER_NAME = "Deepika Sharma"
APP_NAME = f"{OWNER_NAME}'s Knowledge Assistant"

DB_PATH = os.getenv("DB_PATH", str(Path(__file__).with_name("knowledge.db")))
# "local" needs no accounts. "bedrock" uses AWS models.
MODE = os.getenv("MODE", "local").lower()
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
CHAT_MODEL = os.getenv("BEDROCK_CHAT_MODEL", "amazon.nova-lite-v1:0")
EMBED_MODEL = os.getenv("BEDROCK_EMBED_MODEL", "amazon.titan-embed-text-v2:0")

MIN_SCORE = {"local": 0.10, "bedrock": 0.25}
TOP_K = 4
MEMORY_TURNS = 6
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
