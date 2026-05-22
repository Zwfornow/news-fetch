"""基础解析器"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional
from bs4 import BeautifulSoup
from datetime import datetime
import re


@dataclass
class NewsArticle:
    """新闻文章数据模型"""
    name: str  # 新闻标题
    time: str  # 发布时间
    content: str  # 新闻内容


class BaseNewsParser(ABC):
    """新闻解析器基类"""
    
    @abstractmethod
    def parse_websites(self, html: str, num_articles: int = 5) -> List[NewsArticle]:
        """
        从网站首页解析多篇新闻
        
        Args:
            html: 网页 HTML 源码
            num_articles: 期望返回的新闻数量
            
        Returns:
            新闻列表
        """
        pass
    
    @abstractmethod
    def parse_article(self, html: str) -> Optional[NewsArticle]:
        """
        解析单篇新闻文章
        
        Args:
            html: 文章页面 HTML 源码
            
        Returns:
            新闻对象或 None（解析失败）
        """
        pass
    
    @abstractmethod
    def get_source_name(self) -> str:
        """获取新闻源名称"""
        pass
    
    def clean_text(self, text: str) -> str:
        """清理文本：移除多余空白和特殊字符"""
        if not text:
            return ""
        # 移除换行符并规范化空白
        text = " ".join(text.split())
        # 移除常见的冗余字符
        text = text.replace("\u3000", " ")  # 全角空格
        return text.strip()
    
    def _extract_title(self, soup: BeautifulSoup) -> str:
        """
        标题提取规则
        1. 优先取 meta property="og:title" 的 content
        2. 否则取 <title> 标签文本
        返回 title 字段（空字符串表示未找到）
        """
        # 尝试 og:title
        og_title = soup.select_one("meta[property='og:title']")
        if og_title and og_title.get("content"):
            return self.clean_text(og_title.get("content"))
        
        # 尝试 title 标签
        title_elem = soup.select_one("title")
        if title_elem:
            return self.clean_text(title_elem.get_text())
        
        return ""
    
    def _parse_time(self, time_str: str) -> str:
        """
        解析时间字符串并转换为 %Y-%m-%d %H:%M 格式
        支持多种格式：
        - ISO 8601: 2026-05-19T15:33:18+09:00
        - 日本时间: 5/19(火)15:33
        - 日本日期: 2026年5月19日
        - 标准格式: 2026-05-19 15:33
        """
        if not time_str:
            return ""
        
        time_str = time_str.strip()
        
        # 格式1: ISO 8601 格式 (2026-05-19T15:33:18+09:00 或 2026-05-19T15:33:18Z)
        try:
            # 尝试解析 ISO 格式
            if 'T' in time_str:
                # 移除时区信息
                if '+' in time_str:
                    time_str_clean = time_str.split('+')[0]
                elif time_str.endswith('Z'):
                    time_str_clean = time_str[:-1]
                else:
                    time_str_clean = time_str
                
                # 解析为 datetime 对象
                dt = datetime.fromisoformat(time_str_clean)
                return dt.strftime("%Y-%m-%d %H:%M")
        except Exception:
            pass
        
        # 格式2: 日本时间格式 (5/19(火)15:33 或 5/19 15:33)
        match = re.match(r'(\d{1,2})/(\d{1,2})(?:\([^)]+\))?(\d{1,2}):(\d{2})', time_str)
        if match:
            month = int(match.group(1))
            day = int(match.group(2))
            hour = int(match.group(3))
            minute = int(match.group(4))
            # 使用当前年份
            year = datetime.now().year
            try:
                dt = datetime(year, month, day, hour, minute)
                return dt.strftime("%Y-%m-%d %H:%M")
            except ValueError:
                pass
        
        # 格式3: 日本日期格式 (2026年5月19日 或 2026年5月19日 15:33)
        match = re.match(r'(\d{4})年(\d{1,2})月(\d{1,2})日(?:\s*(\d{1,2}):(\d{2}))?', time_str)
        if match:
            year = int(match.group(1))
            month = int(match.group(2))
            day = int(match.group(3))
            hour = int(match.group(4)) if match.group(4) else 0
            minute = int(match.group(5)) if match.group(5) else 0
            try:
                dt = datetime(year, month, day, hour, minute)
                return dt.strftime("%Y-%m-%d %H:%M")
            except ValueError:
                pass
        
        # 格式4: 标准格式 (2026-05-19 15:33 或 2026-05-19 15:33:18)
        try:
            # 尝试解析标准格式
            dt = datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S")
            return dt.strftime("%Y-%m-%d %H:%M")
        except ValueError:
            pass
        
        try:
            dt = datetime.strptime(time_str, "%Y-%m-%d %H:%M")
            return dt.strftime("%Y-%m-%d %H:%M")
        except ValueError:
            pass
        
        # 格式5: 其他日期格式 (2026-05-19)
        try:
            dt = datetime.strptime(time_str, "%Y-%m-%d")
            return dt.strftime("%Y-%m-%d %H:%M")
        except ValueError:
            pass
        
        # 如果无法解析，返回原始字符串
        return time_str
    
    def _extract_time(self, soup: BeautifulSoup) -> str:
        """
        发布时间提取规则
        1. 依次尝试 meta 的常见属性：article:published_time、pubdate、publishdate、date
          （包括 property 或 name）
        2. 若无则找 <time> 标签文本
        3. 将提取的时间解析为 %Y-%m-%d %H:%M 格式
        返回 time 字段（格式化后的时间字符串）
        """
        # meta 标签属性名称列表（property 和 name 两种）
        meta_attrs = [
            ("property", "article:published_time"),
            ("property", "article:published"),
            ("name", "article:published_time"),
            ("name", "pubdate"),
            ("name", "publishdate"),
            ("name", "date"),
            ("property", "pubdate"),
            ("property", "publishdate"),
            ("property", "date"),
        ]
        
        raw_time = ""
        
        for attr_name, attr_value in meta_attrs:
            meta = soup.select_one(f"meta[{attr_name}='{attr_value}']")
            if meta and meta.get("content"):
                raw_time = meta.get("content")
                break
        
        # 尝试 time 标签
        if not raw_time:
            time_elem = soup.select_one("time")
            if time_elem:
                # 优先取 datetime 属性
                if time_elem.get("datetime"):
                    raw_time = time_elem.get("datetime")
                else:
                    # 否则取文本内容
                    text = self.clean_text(time_elem.get_text())
                    if text:
                        raw_time = text
        
        # 解析并格式化时间
        if raw_time:
            return self._parse_time(raw_time)
        
        return ""
    
    def _is_in_excluded_section(self, element) -> bool:
        """
        检查元素是否在应该被排除的区域内
        """
        # 广告相关
        if element.find_parent(id=re.compile(r'ad_|Ad_')):
            return True
        if element.find_parent(class_=re.compile(r'ad-|Ad-|p-ad-')):
            return True
        
        # 推荐阅读
        if element.find_parent(class_=re.compile(r'related|recommend|manual-related|inline')):
            return True
        
        # Google 新闻推荐
        if element.find_parent(class_=re.compile(r'google-news|p-article-google')):
            return True
        
        # 相关标签
        if element.find_parent(class_=re.compile(r'related-tag|p-related-tag')):
            return True
        
        # picture / figure / figcaption 内的内容（图片说明、缩略图文字等，不属于正文）
        if element.find_parent(("picture", "figure", "figcaption")):
            return True

        # 图片链接内的说明文字：<p> 被 <a> 包裹，且该 <a> 内同时含有 <picture> 或 <img>
        # 典型结构：<a><div><picture/></div><p>写真説明</p></a>
        parent_a = element.find_parent("a")
        if parent_a and (parent_a.find("picture") or parent_a.find("img")):
            return True

        return False
    
    def _is_valid_paragraph(self, text: str) -> bool:
        """
        检查段落是否有效（排除无关的标记和链接）
        """
        if not text or len(text) < 5:
            return False
        
        # 排除图像标记 (※写真はイメージ, ※写真 等)
        if text.startswith('※'):
            return False
        
        # 排除仅包含链接标记的文本 (【写真】等)
        if text.startswith('【') and text.endswith('】'):
            return False
        
        # 排除"出典"（来源）标记
        if text.startswith('出典'):
            return False
        
        # 排除仅包含数字和日期的行
        if re.match(r'^[\d\-年月日]+$', text):
            return False

        # 排除图片说明文字：结尾含有 ［写真 xxx］ / （写真：xxx） / 【写真：xxx】 等图片来源标记
        if re.search(r'[（\[【\uff3b](?:写真|Photo|撮影|提供|画像)[^）\]】\uff3d]{0,40}[）\]】\uff3d]\s*$', text):
            return False

        return True
    
    def _extract_content_precise(self, soup: BeautifulSoup) -> str:
        """
        精确的新闻正文提取规则
        1. 优先定位 <article> 或 <div class="p-main-contents"> 容器
        2. 提取并清理p标签内容
        3. 移除【写真】等链接标记
        4. 按段落结构分隔内容
        """
        paragraphs = []
        
        # 第一步：查找主要内容容器
        content_container = None
        
        # 优先查找 p-main-contents
        content_container = soup.select_one("div.p-main-contents")
        
        # 其次查找 article
        if not content_container:
            content_container = soup.select_one("article")
        
        # 其次尝试其他常见容器
        if not content_container:
            selectors = [
                "div[class*='article-body']",
                "div[class*='article-content']",
                "div[class*='news-content']",
                "div[class*='main-content']",
                "div.content",
            ]
            for selector in selectors:
                content_container = soup.select_one(selector)
                if content_container:
                    break
        
        if not content_container:
            return ""
        
        # 第二步：在容器内提取所有 p 标签（包括嵌套的）
        p_elements = content_container.find_all("p")
        
        for element in p_elements:
            # 跳过被排除的区域
            if self._is_in_excluded_section(element):
                continue
            
            # 跳过仅包含时间的p标签
            if re.match(r'^\d+/\d+', element.get_text(strip=True)):
                continue
            
            # 跳过图像标记p标签
            if element.get_text(strip=True).startswith('※'):
                continue
            
            # 移除脚本、样式、图片及图片说明节点
            for remove_tag in element(["script", "style", "picture", "figure", "figcaption"]):
                remove_tag.decompose()
            
            # 移除【写真】等链接（完整移除链接元素）
            for link in element.find_all("a"):
                link_text = link.get_text(strip=True)
                # 如果链接包含【写真】或【图】，移除整个链接
                if ("【" in link_text and "写真" in link_text) or \
                   ("【" in link_text and "图" in link_text):
                    link.decompose()
            
            # 获取文本
            text = element.get_text()
            
            # 第一步：移除全角空格和制表符
            text = text.replace('\u3000', '')  # 移除全角空格
            text = text.replace('\t', '')  # 移除制表符
            text = text.replace('\r', '')  # 移除回车符
            
            # 第二步：规范化换行符
            # 先处理多个连续的换行
            text = re.sub(r'\n\s*\n', '\n\n', text)
            
            # 第三步：按双换行符分隔段落
            parts = text.split('\n\n')
            
            for part in parts:
                # 清理每个部分
                cleaned = self.clean_text(part)
                if self._is_valid_paragraph(cleaned):
                    paragraphs.append(cleaned)
        
        # 用双换行符连接段落
        if paragraphs:
            content = "\n\n".join(paragraphs)
            # 清理多余的换行
            content = re.sub(r'\n\n\n+', '\n\n', content)
            return content
        
        return ""
    
    def _extract_content(self, soup: BeautifulSoup) -> str:
        """
        正文内容提取规则 - 先尝试精确提取，失败则回退到通用提取
        1. 优先使用 _extract_content_precise() 进行精确提取
        2. 如果结果为空，回退到通用提取
        返回 content 字段（大段纯文本，段落以空行分隔）
        """
        # 先尝试精确提取
        content = self._extract_content_precise(soup)
        if content:
            return content
        
        # 回退到通用提取
        paragraphs = []
        content_container = None
        
        # 规则1: 优先取 <article> 标签
        article_elem = soup.select_one("article")
        if article_elem:
            content_container = article_elem
        
        # 规则2: 尝试常见容器选择器
        if not content_container:
            selectors = [
                "div[class*='article']",
                "div[class*='content']",
                "div[class*='body']",
                "div[id*='article']",
                "div[id*='content']",
            ]
            for selector in selectors:
                content_container = soup.select_one(selector)
                if content_container:
                    break
        
        # 从容器中提取段落
        if content_container:
            p_elements = content_container.find_all("p", recursive=True)
        else:
            # 规则3: 回退到全页面所有 <p>
            p_elements = soup.find_all("p")
        
        # 提取段落文本
        for p in p_elements:
            # 跳过被排除的区域
            if self._is_in_excluded_section(p):
                continue
            
            # 移除脚本、样式、图片及图片说明节点
            for remove_tag in p(["script", "style", "picture", "figure", "figcaption"]):
                remove_tag.decompose()
            
            # 移除链接中的特殊标记
            for link in p.find_all("a"):
                link_text = link.get_text(strip=True)
                if link_text.startswith("【") and link_text.endswith("】"):
                    link.decompose()
            
            text = self.clean_text(p.get_text())
            
            # 使用统一的过滤规则
            if self._is_valid_paragraph(text):
                paragraphs.append(text)
        
        # 用双换行符连接段落
        if paragraphs:
            return "\n\n".join(paragraphs)
        
        return ""
