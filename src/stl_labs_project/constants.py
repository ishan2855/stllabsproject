import os

MONGODB_URL = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
DATABASE_NAME = "stllabs"
DB_CONNECTION_TIMEOUT = 5000
RAW_DB_COLLECTION = "logs"
NORMALIZED_DB_COLLECTION = "normalized_logs"
MODEL_ID = 'claude-sonnet-4-20250514'