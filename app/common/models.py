from pydantic import BaseModel, HttpUrl
from typing import List, Optional, Dict
from datetime import datetime

class CrawlTask(BaseModel):
    url: HttpUrl

class CrawlResult(BaseModel):
    url: str
    title: Optional[str] = None
    emails: List[str] = []
    tech_stack: List[str] = []
    created_at: datetime = datetime.now()
