import asyncio
import os
import uvloop
import json
import logging
import random
import re
import aiohttp
import asyncpg
import redis.asyncio as redis
from bs4 import BeautifulSoup
from app.common.models import CrawlResult

# Setup UV Loop
asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())

# Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

# Config
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_QUEUE_KEY = "hydra:urls"
POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "postgres")
POSTGRES_DB = os.getenv("POSTGRES_DB", "postgres")
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
PG_DSN = f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:5432/{POSTGRES_DB}"
MAX_CONCURRENCY = int(os.getenv("MAX_CONCURRENCY", 10))
PROXY_LIST = os.getenv("PROXY_LIST", "").split(",") if os.getenv("PROXY_LIST") else []

# User Agents
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0.3 Safari/605.1.15",
    "Mozilla/5.0 (Linux; Android 10; SM-G981B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/80.0.3987.162 Mobile Safari/537.36",
    # Add more...
]

class AsyncCrawler:
    def __init__(self):
        self.redis = None
        self.pg_pool = None
        self.session = None
        self.sem = asyncio.Semaphore(MAX_CONCURRENCY)

    async def setup(self):
        logger.info(f"Connecting to Redis at {REDIS_HOST}:{REDIS_PORT}")
        self.redis = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
        
        logger.info(f"Connecting to PostgreSQL at {POSTGRES_HOST}")
        attempts = 0
        while attempts < 10:
            try:
                self.pg_pool = await asyncpg.create_pool(PG_DSN)
                break
            except Exception as e:
                logger.warning(f"DB Connect failed, retrying ({attempts}): {e}")
                await asyncio.sleep(2)
                attempts += 1
        if not self.pg_pool:
            raise Exception("Could not connect to PostgreSQL")
        
        # Configure aiohttp with connection pooling limits suitable for high concurrency
        connector = aiohttp.TCPConnector(limit=MAX_CONCURRENCY * 2, ttl_dns_cache=300)
        self.session = aiohttp.ClientSession(connector=connector)

    async def get_random_headers(self):
        return {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5"
        }

    async def get_proxy(self):
        if not PROXY_LIST:
            return None
        # Simple random rotation. 
        # For production use a Proxy Rotator service endpoint.
        p = random.choice(PROXY_LIST)
        return p if p.strip() else None

    async def fetch(self, url: str) -> str:
        headers = await self.get_random_headers()
        proxy = await self.get_proxy()
        
        try:
            # Respect Semaphore here if needed, or outside. 
            # Doing it outside (in process_job_wrapper) controls total active tasks.
            async with self.session.get(url, headers=headers, proxy=proxy, timeout=15) as response:
                response.raise_for_status()
                return await response.text()
        except Exception as e:
            # logger.error handled in caller
            raise

    def parse(self, html: str, url: str) -> CrawlResult:
        soup = BeautifulSoup(html, 'html.parser')
        title = soup.title.string.strip() if(soup.title and soup.title.string) else "No Title"
        emails = list(set(re.findall(r"[a-z0-9\.\-+_]+@[a-z0-9\.\-+_]+\.[a-z]+", html, re.I)))
        tech_stack = []
        if soup.find("meta", attrs={"name": "generator"}):
            tech_stack.append(soup.find("meta", attrs={"name": "generator"}).get("content", ""))
        
        return CrawlResult(
            url=url,
            title=title,
            emails=emails,
            tech_stack=tech_stack
        )

    async def save(self, result: CrawlResult):
        query = """
        INSERT INTO crawled_data (url, title, emails, tech_stack, created_at)
        VALUES ($1, $2, $3::jsonb, $4::jsonb, $5)
        ON CONFLICT (url) DO UPDATE 
        SET title = EXCLUDED.title, emails = EXCLUDED.emails, tech_stack = EXCLUDED.tech_stack, created_at = EXCLUDED.created_at
        """
        async with self.pg_pool.acquire() as conn:
            await conn.execute(
                query,
                result.url,
                result.title,
                json.dumps(result.emails),
                json.dumps(result.tech_stack),
                result.created_at
            )

    async def process_job_wrapper(self, raw_data_tuple):
        """
        Wrapper to handle semaphore, parsing, execution and error/retry logic.
        raw_data_tuple is (key, value) from blpop.
        """
        async with self.sem:
            key, data_str = raw_data_tuple
            url = None
            retry_count = 0
            
            try:
                task_data = json.loads(data_str)
                # Handle both simple URL strings or dict with metadata
                if isinstance(task_data, str):
                    url = task_data
                else:
                    url = task_data.get('url')
                    retry_count = task_data.get('retries', 0)

                if not url:
                    return

                logger.info(f"Processing {url} (Try {retry_count+1})")
                
                # Polite delay
                await asyncio.sleep(random.uniform(0.5, 2.0))
                
                html = await self.fetch(url)
                result = self.parse(html, url)
                await self.save(result)
                logger.info(f"Success: {url}")

            except Exception as e:
                logger.error(f"Failed {url}: {e}")
                
                # Retry Logic
                if retry_count < 3 and url:
                    logger.info(f"Re-queueing {url}")
                    new_payload = json.dumps({'url': url, 'retries': retry_count + 1})
                    # Push back to RIGHT of queue (FIFO) or LEFT (Priority). 
                    # Usually back to list to retry later.
                    try:
                        await self.redis.rpush(REDIS_QUEUE_KEY, new_payload)
                    except Exception as re:
                        logger.error(f"Failed to re-queue {url}: {re}")
                else:
                    logger.error(f"Dropped {url} after max retries")

    async def run(self):
        await self.setup()
        logger.info(f"Worker started with concurrency {MAX_CONCURRENCY}")
        
        while True:
            try:
                # We need to not block forever on blpop if we want to check other things,
                # but blpop is fine. To support concurrency, we pop, then spawn task.
                # However, if we pop faster than we process, we might flood memory with tasks waiting on Semaphore.
                # Better: Check Semaphore availability first? 
                # No, standard pattern:
                # 1. Acquire Semaphore (wait if full)
                # 2. Pop from Redis
                # 3. Spawn Task (which releases semaphore when done)
                
                await self.sem.acquire()
                
                # Use a timeout so we can occasionally check for shutdown signals or log
                # But if we used blpop with timeout, we must release semaphore if no job found!
                
                # Important: strict order.
                # If we acquire sem, we MUST eventually release it.
                # If blpop simple times out, we release and continue.
                
                try:
                    raw = await self.redis.blpop(REDIS_QUEUE_KEY, timeout=2)
                    if raw:
                        # Hand off to background task
                        # Do NOT await here, otherwise it's sequential.
                        asyncio.create_task(self.process_job_wrapper(raw))
                    else:
                        # No job, release semaphore immediately
                        self.sem.release()
                except Exception:
                    # If redis fails or other error in pop
                    self.sem.release()
                    logger.error("Redis pop error", exc_info=True)
                    await asyncio.sleep(1)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Main loop error: {e}")
                await asyncio.sleep(1)

        await self.cleanup()

    async def cleanup(self):
        if self.session:
            await self.session.close()
        if self.pg_pool:
            await self.pg_pool.close()
        if self.redis:
            await self.redis.close()

async def main_entry():
    crawler = AsyncCrawler()
    await crawler.run()

if __name__ == "__main__":
    asyncio.run(main_entry())
