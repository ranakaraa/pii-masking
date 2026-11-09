import os

DATABASE_URL = os.environ["DATABASE_URL"]
REDIS_URL = os.environ["REDIS_URL"]
QUEUE_KEY = "jobs:queue"
PROCESSING_KEY = "jobs:processing"
MAX_ATTEMPTS = 3
API_KEY = os.environ["API_KEY"]
ENABLE_NER = os.environ.get("ENABLE_NER", "false").lower() == "true"
NER_MODEL = "akdeniz27/bert-base-turkish-cased-ner"
NER_MIN_SCORE = 0.8
JOB_RETENTION_HOURS = int(os.environ.get("JOB_RETENTION_HOURS", "24"))