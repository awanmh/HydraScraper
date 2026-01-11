import os
import redis
import json
from app.common.models import CrawlTask

# Configuration
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_QUEUE_KEY = "hydra:urls"

# Target URLs (Mock list for demonstration)
TARGET_URLS = [
    "https://example.com",
    "https://www.python.org",
    "https://news.ycombinator.com",
    "https://httpbin.org/html",
    "https://www.iana.org/domains/reserved"
]

def main():
    print(f"Connecting to Redis at {REDIS_HOST}:{REDIS_PORT}...")
    import time
    for i in range(5):
        try:
            r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
            r.ping()
            print("Connected to Redis.")
            break
        except redis.ConnectionError as e:
            print(f"Failed to connect to Redis (Attempt {i+1}/5): {e}")
            time.sleep(2)
    else:
        print("Could not connect to Redis after retries.")
        return

    print("Seeding URLs...")
    for url in TARGET_URLS:
        try:
            task = CrawlTask(url=url)
            # Push task as JSON string to the list
            r.rpush(REDIS_QUEUE_KEY, task.model_dump_json())
            print(f"Pushed: {url}")
        except Exception as e:
            print(f"Error pushing {url}: {e}")

    print("Seeding complete.")

if __name__ == "__main__":
    main()
