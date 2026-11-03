import os

DATABASE_URL = os.environ["DATABASE_URL"]
REDIS_URL = os.environ["REDIS_URL"]
QUEUE_KEY = "jobs:queue"
PROCESSING_KEY = "jobs:processing"
MAX_ATTEMPTS = 3
API_KEY = os.environ["API_KEY"]