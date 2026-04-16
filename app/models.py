from pydantic import BaseModel, HttpUrl
from typing import Optional, Dict, Any


class ScrapeRequest(BaseModel):
    url: HttpUrl
    extract_all: Optional[bool] = False


class ScrapeResponse(BaseModel):
    success: bool
    data: Dict[str, Any]
    proxy_used: Optional[str] = "None"
    elapsed_ms: float
