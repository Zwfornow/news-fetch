"""配置管理"""
from typing import List


class Settings:
    """应用配置"""
    
    # FastAPI
    DEBUG: bool = True
    API_TITLE: str = "新闻提取器 (News Extractor) API"
    API_VERSION: str = "1.0.0"
    
    # 爬虫配置
    REQUEST_TIMEOUT: int = 10
    USER_AGENTS: List[str] = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
    ]
    
    # 支持的新闻源
    SUPPORTED_SOURCES = {
        "yahoo": "news.yahoo.co.jp",
        "nhk": "www3.nhk.or.jp/news/",
        "nikkei": "nikkei.com",
        "yomiuri": "yomiuri.co.jp",
        "asahi": "asahi.com",
        "mainichi": "mainichi.jp",
        "sankei": "sankei.com",
        "jiji": "jiji.com",
        "ntv": "news.ntv.co.jp",
        "tbs": "newsdig.tbs.co.jp",
        "fnn": "fnn.jp",
        "tv_asahi": "news.tv-asahi.co.jp",
    }


settings = Settings()
