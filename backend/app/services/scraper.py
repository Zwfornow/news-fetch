"""HTML 爬取服务"""
import random
from typing import Optional
import requests
from requests.exceptions import SSLError
from urllib3.exceptions import InsecureRequestWarning
import urllib3
from app.config import settings


urllib3.disable_warnings(InsecureRequestWarning)


class HTMLScraper:
    """HTML 爬取器"""
    
    def __init__(self):
        self.timeout = settings.REQUEST_TIMEOUT
        self.user_agents = settings.USER_AGENTS
    
    def fetch_html(self, url: str, retries: int = 3) -> Optional[str]:
        """
        获取页面 HTML 源码
        
        Args:
            url: 目标 URL
            retries: 重试次数
            
        Returns:
            HTML 内容或 None（失败）
        """
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        
        for attempt in range(retries):
            try:
                headers = {
                    "User-Agent": random.choice(self.user_agents),
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "ja,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
                    "Cache-Control": "no-cache",
                    "Pragma": "no-cache",
                    "Referer": url,
                }
                
                response = requests.get(url, headers=headers, timeout=self.timeout)
                response.raise_for_status()
                
                # 设置正确的编码
                response.encoding = response.apparent_encoding or "utf-8"
                return response.text
            except SSLError as e:
                print(f"[Attempt {attempt + 1}] SSL 错误，尝试跳过证书校验: {url}")
                try:
                    response = requests.get(
                        url,
                        headers=headers,
                        timeout=self.timeout,
                        verify=False,
                    )
                    response.raise_for_status()
                    response.encoding = response.apparent_encoding or "utf-8"
                    if response.text:
                        return response.text
                except Exception as fallback_error:
                    print(f"[Attempt {attempt + 1}] SSL 回退失败: {fallback_error}")
                
            except requests.Timeout:
                print(f"[Attempt {attempt + 1}] 请求超时: {url}")
            except requests.ConnectionError:
                print(f"[Attempt {attempt + 1}] 连接失败: {url}")
            except requests.HTTPError as e:
                print(f"[Attempt {attempt + 1}] HTTP 错误 {e.response.status_code}: {url}")
                if e.response.status_code == 404:
                    return None
            except Exception as e:
                print(f"[Attempt {attempt + 1}] 未知错误: {e}")
        
        return None
    
    def fetch_and_validate(self, url: str) -> tuple[bool, Optional[str]]:
        """
        获取并验证 HTML
        
        Returns:
            (是否成功, HTML内容)
        """
        html = self.fetch_html(url)
        if html is None:
            return False, None
        if len(html) < 100:
            return False, None
        return True, html


# 全局实例
scraper = HTMLScraper()
