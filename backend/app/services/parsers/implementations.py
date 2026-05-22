"""Yahoo Japan News 解析器"""
import json
import re
from dataclasses import dataclass
from html import unescape
from typing import List, Optional
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from app.services.parsers.base import BaseNewsParser, NewsArticle


def _homepage_candidate_limit(num_articles: int) -> int:
    """首页候选抓取上限，给过滤和失败重试预留足够空间。"""
    return max(num_articles * 4, 30)


def _normalize_href(base_url: str, href: str) -> str:
    """将相对路径标准化为绝对 URL。"""
    if not href:
        return ""
    if href.startswith("http://") or href.startswith("https://"):
        return href
    return urljoin(base_url, href)


def _detect_base_url(soup: BeautifulSoup, fallback_url: str = "") -> str:
    """从页面元信息推断当前页面基准 URL。"""
    candidates = [
        soup.select_one("meta[property='og:url']"),
        soup.select_one("link[rel='canonical']"),
        soup.select_one("base[href]"),
    ]

    for candidate in candidates:
        if not candidate:
            continue
        value = candidate.get("content") or candidate.get("href") or ""
        if value.startswith(("http://", "https://")):
            return value

    return fallback_url


def _has_valid_article_content(article: Optional[NewsArticle]) -> bool:
    """过滤掉占位正文、空正文和明显过短（付费墙截断）的正文。"""
    if not article:
        return False

    content = (article.content or "").strip()
    if not content:
        return False

    invalid_contents = {
        "内容加载中...",
        "内容获取失败，请访问原文查看",
        "内容无法提取",
    }
    if content in invalid_contents:
        return False

    # 内容长度过短通常意味着付费墙截断，至少需要 30 个字符才视为有效
    if len(content) < 30:
        return False

    return True


def _fetch_article_with_parser(
    parser: BaseNewsParser,
    href: str,
    *,
    fallback_title: str = "",
    fallback_time: str = "不详",
) -> Optional[NewsArticle]:
    """抓取文章详情页并复用单篇解析逻辑。"""
    from app.services.scraper import scraper

    success, article_html = scraper.fetch_and_validate(href)
    if not success or not article_html:
        return None

    article = parser.parse_article(article_html)
    if not _has_valid_article_content(article):
        return None

    title = article.name if article.name and article.name != "无标题" else fallback_title
    time = article.time if article.time and article.time != "不详" else fallback_time
    if not title:
        return None

    return NewsArticle(
        name=parser.clean_text(title),
        time=time or "不详",
        content=article.content.strip(),
    )


@dataclass(frozen=True)
class SiteParserConfig:
    source_name: str
    base_url: str
    homepage_link_selectors: tuple[str, ...]
    article_href_keywords: tuple[str, ...] = ()
    article_href_patterns: tuple[str, ...] = ()
    article_title_selectors: tuple[str, ...] = ("h1",)
    homepage_title_selectors: tuple[str, ...] = ()
    track_title_attr: Optional[str] = None
    excluded_href_keywords: tuple[str, ...] = ()
    # 首页 HTML 中标识付费内容的祖先 CSS class 名（精确匹配任意一个即跳过该链接）
    paywall_ancestor_classes: tuple[str, ...] = ()


class ConfigurableNewsParser(BaseNewsParser):
    """可配置的站点新闻解析器。"""

    config: SiteParserConfig

    def parse_websites(self, html: str, num_articles: int = 5) -> List[NewsArticle]:
        articles = []
        candidate_limit = _homepage_candidate_limit(num_articles)
        try:
            soup = BeautifulSoup(html, "html.parser")
            seen_hrefs = set()
            candidates: list[tuple[str, str]] = []

            for selector in self.config.homepage_link_selectors:
                items = soup.select(selector)
                self._collect_candidates(items, seen_hrefs, candidates, candidate_limit)

                if len(candidates) >= candidate_limit:
                    break

            if len(candidates) < candidate_limit:
                self._collect_candidates(
                    soup.find_all("a", href=True),
                    seen_hrefs,
                    candidates,
                    candidate_limit,
                )

            if len(candidates) < candidate_limit:
                regex_candidates = self._extract_candidates_from_html(html, candidate_limit)
                for title, href in regex_candidates:
                    normalized_href = _normalize_href(self.config.base_url, href)
                    if (
                        not normalized_href
                        or normalized_href in seen_hrefs
                        or not self._is_valid_article_href(normalized_href)
                    ):
                        continue
                    clean_title = self.clean_text(title)
                    if len(clean_title) <= 5:
                        continue
                    seen_hrefs.add(normalized_href)
                    candidates.append((clean_title, normalized_href))
                    if len(candidates) >= candidate_limit:
                        break

            for title, href in candidates:
                if len(articles) >= num_articles:
                    break

                try:
                    article = _fetch_article_with_parser(
                        self,
                        href,
                        fallback_title=title,
                        fallback_time="不详",
                    )
                    if article:
                        articles.append(article)
                except Exception as error:
                    print(f"获取文章内容失败 {href}: {error}")

            return articles[:num_articles]
        except Exception as error:
            print(f"{self.get_source_name()} 解析器错误: {error}")
            return []

    def parse_article(self, html: str) -> Optional[NewsArticle]:
        try:
            soup = BeautifulSoup(html, "html.parser")
            name = self._extract_title(soup)
            time = self._extract_time(soup)
            content = self._extract_content(soup)

            if not name:
                for selector in self.config.article_title_selectors:
                    title = soup.select_one(selector)
                    if title:
                        name = self.clean_text(title.get_text())
                        break

            return NewsArticle(
                name=name or "无标题",
                time=time or "不详",
                content=content or "内容无法提取",
            )
        except Exception as error:
            print(f"{self.get_source_name()} 文章解析失败: {error}")
            return None

    def get_source_name(self) -> str:
        return self.config.source_name

    def _collect_candidates(self, items, seen_hrefs, candidates, candidate_limit: int) -> None:
        for item in items:
            if len(candidates) >= candidate_limit:
                break

            href = _normalize_href(self.config.base_url, item.get("href", ""))
            if not href or href in seen_hrefs or not self._is_valid_article_href(href):
                continue

            # 跳过首页 HTML 中已标记为付费内容的链接
            if self.config.paywall_ancestor_classes and self._has_paywall_ancestor(item):
                continue

            title = self._extract_homepage_title(item)
            if len(title) <= 5:
                continue

            seen_hrefs.add(href)
            candidates.append((title, href))

    def _has_paywall_ancestor(self, tag) -> bool:
        """检查链接是否被付费内容祖先节点包裹。"""
        node = tag
        for _ in range(6):
            cls_set = set(node.get("class", []))
            if cls_set & set(self.config.paywall_ancestor_classes):
                return True
            if node.parent is None:
                break
            node = node.parent
        return False

    def _is_valid_article_href(self, href: str) -> bool:
        href_lower = href.lower()
        if href_lower.startswith(("javascript:", "mailto:", "tel:")):
            return False

        parsed_href = urlparse(href)
        parsed_base = urlparse(self.config.base_url)
        if parsed_href.netloc and parsed_base.netloc and parsed_href.netloc != parsed_base.netloc:
            return False

        if self.config.excluded_href_keywords and any(
            keyword in href_lower for keyword in self.config.excluded_href_keywords
        ):
            return False

        if self.config.article_href_patterns and any(
            re.search(pattern, href, re.IGNORECASE) for pattern in self.config.article_href_patterns
        ):
            return True

        if self.config.article_href_keywords:
            return any(keyword in href for keyword in self.config.article_href_keywords)

        return False

    def _extract_homepage_title(self, item) -> str:
        for selector in self.config.homepage_title_selectors:
            title_node = item.select_one(selector)
            if title_node:
                text = self.clean_text(title_node.get_text())
                if text:
                    return text

        if self.config.track_title_attr:
            raw_track = item.get(self.config.track_title_attr, "")
            if raw_track:
                try:
                    track_data = json.loads(unescape(raw_track))
                    for key in ("title", "headline", "name"):
                        value = track_data.get(key)
                        if isinstance(value, str) and value.strip():
                            return self.clean_text(value)
                except Exception:
                    pass

        for attr_name in ("title", "aria-label", "data-title", "data-title-text"):
            attr_value = item.get(attr_name, "")
            if attr_value:
                text = self.clean_text(attr_value)
                if text:
                    return text

        return self.clean_text(item.get_text())

    def _extract_candidates_from_html(self, html: str, candidate_limit: int) -> list[tuple[str, str]]:
        return []


class YahooNewsParser(BaseNewsParser):
    """Yahoo Japan News 解析器"""

    _BASE_URL = "https://news.yahoo.co.jp"

    # 首页候选不足时，按顺序依次抓取以下分类页补充
    _FALLBACK_SECTION_URLS: tuple[str, ...] = (
        "https://news.yahoo.co.jp/categories/domestic",
        "https://news.yahoo.co.jp/categories/world",
        "https://news.yahoo.co.jp/categories/business",
        "https://news.yahoo.co.jp/categories/it",
        "https://news.yahoo.co.jp/categories/science",
    )

    def _collect_from_soup(
        self,
        src_soup: BeautifulSoup,
        collected: list,
        seen_hrefs: set,
        candidate_limit: int,
    ) -> None:
        """从页面中收集 /articles/ 候选链接（去重、文本长度过滤）。"""
        for link in src_soup.find_all("a", href=True):
            if len(collected) >= candidate_limit:
                break
            href: str = link.get("href", "")
            text: str = link.get_text(strip=True)

            if "/articles/" not in href:
                continue
            if not (10 < len(text) < 300):
                continue

            # 补全相对路径
            if not href.startswith("http"):
                href = self._BASE_URL + href if href.startswith("/") else f"{self._BASE_URL}/{href}"

            if href in seen_hrefs:
                continue
            seen_hrefs.add(href)
            collected.append((text, href))

    def parse_websites(self, html: str, num_articles: int = 5) -> List[NewsArticle]:
        """从 Yahoo News 首页（及分类页兜底）解析新闻列表"""
        articles = []
        candidate_limit = _homepage_candidate_limit(num_articles)
        try:
            soup = BeautifulSoup(html, "html.parser")
            collected: list[tuple[str, str]] = []
            seen_hrefs: set[str] = set()

            # 第一步：从首页收集
            self._collect_from_soup(soup, collected, seen_hrefs, candidate_limit)

            # 第二步：候选不足时依次抓取分类页补充
            if len(collected) < candidate_limit:
                from app.services.scraper import scraper
                for section_url in self._FALLBACK_SECTION_URLS:
                    if len(collected) >= candidate_limit:
                        break
                    ok, section_html = scraper.fetch_and_validate(section_url)
                    if ok and section_html:
                        self._collect_from_soup(
                            BeautifulSoup(section_html, "html.parser"),
                            collected,
                            seen_hrefs,
                            candidate_limit,
                        )

            # 第三步：逐条抓取详情页
            for text, href in collected:
                if len(articles) >= num_articles:
                    break
                try:
                    article_obj = _fetch_article_with_parser(
                        self,
                        href,
                        fallback_title=self.clean_text(text),
                        fallback_time="不详",
                    )
                    if article_obj:
                        articles.append(article_obj)
                except Exception as e:
                    print(f"获取 Yahoo 文章内容失败 {href}: {e}")

            return articles[:num_articles]

        except Exception as e:
            print(f"Yahoo 解析器错误: {e}")
            return []

    def parse_article(self, html: str) -> Optional[NewsArticle]:
        """解析 Yahoo 单篇文章"""
        try:
            soup = BeautifulSoup(html, "html.parser")

            name = self._extract_title(soup)
            time = self._extract_time(soup)
            content = self._extract_content(soup)

            if not name:
                title = soup.select_one("h1")
                if title:
                    name = self.clean_text(title.get_text())

            return NewsArticle(name=name or "无标题", time=time or "不详", content=content or "内容无法提取")

        except Exception as e:
            print(f"Yahoo 文章解析失败: {e}")
            return None

    def get_source_name(self) -> str:
        return "Yahoo Japan News"


class NHKNewsParser(BaseNewsParser):
    """NHK News Web 解析器 — 基于公开 RSS 自抓取，不依赖 SPA 首页"""

    # NHK 公开 RSS 按类别依次尝试（cat0=全ニュース，cat3=政治，cat4=経済，cat5=国際，cat1=社会）
    _RSS_FEEDS: tuple[str, ...] = (
        "https://www3.nhk.or.jp/rss/news/cat0.xml",
        "https://www3.nhk.or.jp/rss/news/cat3.xml",
        "https://www3.nhk.or.jp/rss/news/cat4.xml",
        "https://www3.nhk.or.jp/rss/news/cat5.xml",
        "https://www3.nhk.or.jp/rss/news/cat1.xml",
    )

    def _collect_from_rss(
        self,
        rss_xml: str,
        collected: list,
        seen_hrefs: set,
        candidate_limit: int,
    ) -> None:
        """从 RSS 2.0 XML 中提取文章链接、标题和发布时间。"""
        # 使用正则匹配每个 <item>，规避 xml.etree 对 <link> 的空元素误解析
        items = re.findall(r"<item>(.*?)</item>", rss_xml, re.DOTALL)
        for item_xml in items:
            if len(collected) >= candidate_limit:
                break

            title_m = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", item_xml, re.DOTALL)
            link_m = re.search(r"<link>\s*(https?://[^\s<]+)\s*</link>", item_xml)
            pubdate_m = re.search(r"<pubDate>(.*?)</pubDate>", item_xml, re.DOTALL)

            if not link_m or not title_m:
                continue

            href = link_m.group(1).strip()
            title = re.sub(r"\s+", " ", title_m.group(1).strip())
            pubdate = pubdate_m.group(1).strip() if pubdate_m else "不详"

            if not href or href in seen_hrefs or len(title) <= 5:
                continue

            seen_hrefs.add(href)
            collected.append((title, href, pubdate))

    def parse_websites(self, html: str, num_articles: int = 5) -> List[NewsArticle]:
        """从 NHK 公开 RSS 依次抓取文章列表（忽略传入的 html 参数）"""
        from app.services.scraper import scraper

        articles = []
        # 路由会传入 candidate_count（最大 30），但 NHK RSS 每个 feed 约 7-10 条，
        # 且文章详情成功率高，限制最多抓取 10 篇即可保证用户需求。
        fetch_limit = min(num_articles, 10)
        candidate_limit = _homepage_candidate_limit(fetch_limit)
        collected: list[tuple[str, str, str]] = []
        seen_hrefs: set[str] = set()

        for rss_url in self._RSS_FEEDS:
            if len(collected) >= candidate_limit:
                break
            ok, rss_xml = scraper.fetch_and_validate(rss_url)
            if ok and rss_xml:
                self._collect_from_rss(rss_xml, collected, seen_hrefs, candidate_limit)

        for title, href, pubdate in collected:
            if len(articles) >= fetch_limit:
                break
            try:
                article = _fetch_article_with_parser(
                    self,
                    href,
                    fallback_title=title,
                    fallback_time=pubdate,
                )
                if article:
                    articles.append(article)
            except Exception as e:
                print(f"获取 NHK 文章内容失败 {href}: {e}")

        return articles

    def parse_article(self, html: str) -> Optional[NewsArticle]:
        """解析 NHK 单篇文章"""
        try:
            soup = BeautifulSoup(html, "html.parser")

            name = self._extract_title(soup)
            time = self._extract_time(soup)
            content = self._extract_content(soup)

            if not name:
                title = soup.select_one("h1.nw-article-title, h1")
                if title:
                    name = self.clean_text(title.get_text())

            return NewsArticle(name=name or "无标题", time=time or "不详", content=content or "内容无法提取")

        except Exception as e:
            print(f"NHK 文章解析失败: {e}")
            return None

    def get_source_name(self) -> str:
        return "NHK News Web"


class GenericNewsParser(BaseNewsParser):
    """通用新闻解析器（用于其他网站）"""
    
    def parse_websites(self, html: str, num_articles: int = 5) -> List[NewsArticle]:
        """通用网站新闻列表解析"""
        articles = []
        candidate_limit = _homepage_candidate_limit(num_articles)
        try:
            soup = BeautifulSoup(html, "html.parser")
            base_url = _detect_base_url(soup)
            
            # 尝试多种常见的新闻项选择器
            selectors = [
                "article a",
                "div.news-item a",
                "li.article-item a",
                "a[data-news-url]",
            ]
            
            news_items = []
            for selector in selectors:
                news_items = soup.select(selector)
                if news_items:
                    break
            
            # 过度收集以补偿被过滤的项目
            news_items = news_items[:candidate_limit]
            seen_hrefs = set()  # 去重
            
            for item in news_items:
                if len(articles) >= num_articles:
                    break
                    
                try:
                    # 尝试提取标题
                    name = self.clean_text(item.get_text())
                    if name and len(name) > 5:
                        # 提取文章链接
                        href = item.get('href', '')
                        if href and base_url:
                            href = _normalize_href(base_url, href)
                        
                        # 去重检查
                        if href in seen_hrefs:
                            continue
                        seen_hrefs.add(href)
                        
                        try:
                            if href:
                                article_obj = _fetch_article_with_parser(
                                    self,
                                    href,
                                    fallback_title=name,
                                    fallback_time="不详",
                                )
                                if article_obj:
                                    articles.append(article_obj)
                        except Exception as e:
                            print(f"获取文章内容失败 {href}: {e}")
                
                except Exception:
                    continue
            
            return articles[:num_articles]
        
        except Exception as e:
            print(f"通用解析器错误: {e}")
            return []
    
    def parse_article(self, html: str) -> Optional[NewsArticle]:
        """通用文章解析"""
        try:
            soup = BeautifulSoup(html, "html.parser")
            
            # 使用基类提供的标准提取方法
            name = self._extract_title(soup)
            time = self._extract_time(soup)
            content = self._extract_content(soup)
            
            # 如果没有获取到标题，尝试通用选择器
            if not name:
                title_selectors = ["h1", "h2.title", "div.article-title"]
                for selector in title_selectors:
                    title = soup.select_one(selector)
                    if title:
                        name = self.clean_text(title.get_text())
                        break
            
            return NewsArticle(
                name=name or "无标题",
                time=time or "不详",
                content=content or "内容无法提取"
            )
        
        except Exception as e:
            print(f"通用文章解析失败: {e}")
            return None
    


class YomiuriNewsParser(BaseNewsParser):
    """读卖新闻(Yomiuri)解析器"""

    # 首页候选不足时按顺序尝试的分类页
    _FALLBACK_SECTION_URLS: tuple[str, ...] = (
        "https://www.yomiuri.co.jp/national/",
        "https://www.yomiuri.co.jp/politics/",
        "https://www.yomiuri.co.jp/economy/",
        "https://www.yomiuri.co.jp/world/",
    )

    def parse_websites(self, html: str, num_articles: int = 5) -> List[NewsArticle]:
        """从读卖新闻首页（及分类页兜底）解析新闻列表"""
        articles = []
        candidate_limit = _homepage_candidate_limit(num_articles)
        try:
            soup = BeautifulSoup(html, "html.parser")

            # 读卖新闻的选择器（根据网站特有结构）
            # 尝试多个可能的容器和链接选择器
            selectors_config = [
                (None, "div.m-topicList a"),
                (None, "div.m-newsItem a"),
                (None, "ul.m-articleList a"),
                (None, "a[href*='/news/']"),
                (None, "a[href*='/article/']"),
            ]

            collected: list[tuple[str, str]] = []
            seen_hrefs: set[str] = set()

            def _collect_from_soup(src_soup: BeautifulSoup) -> None:
                for _, link_sel in selectors_config:
                    items = src_soup.select(link_sel)
                    if not items:
                        continue
                    for item in items:
                        if len(collected) >= candidate_limit:
                            return
                        text = item.get_text(strip=True)
                        href = item.get("href", "")
                        if len(text) <= 10 or not href:
                            continue
                        if not href.startswith("http"):
                            href = ("https://www.yomiuri.co.jp" + href
                                    if href.startswith("/")
                                    else "https://www.yomiuri.co.jp/" + href)
                        # 只保留读卖域名内的链接
                        if "yomiuri.co.jp" not in href:
                            continue
                        if href not in seen_hrefs:
                            seen_hrefs.add(href)
                            collected.append((text, href))
                    if len(collected) >= candidate_limit:
                        return

            # 先从首页收集
            _collect_from_soup(soup)

            # 首页候选不足时，依次抓取分类页补充
            if len(collected) < candidate_limit:
                from app.services.scraper import scraper
                for section_url in self._FALLBACK_SECTION_URLS:
                    if len(collected) >= candidate_limit:
                        break
                    ok, section_html = scraper.fetch_and_validate(section_url)
                    if ok and section_html:
                        _collect_from_soup(BeautifulSoup(section_html, "html.parser"))

            # 处理收集到的新闻项
            for text, href in collected:
                if len(articles) >= num_articles:
                    break
                try:
                    name = self.clean_text(text)
                    article_obj = _fetch_article_with_parser(
                        self, href, fallback_title=name, fallback_time="不详"
                    )
                    if article_obj:
                        articles.append(article_obj)
                except Exception as e:
                    print(f"获取读卖文章内容失败 {href}: {e}")
                    continue

            return articles[:num_articles]

        except Exception as e:
            print(f"读卖解析器错误: {e}")
            return []

    def parse_article(self, html: str) -> Optional[NewsArticle]:
        """解析读卖单篇文章"""
        try:
            soup = BeautifulSoup(html, "html.parser")
            
            # 使用基类提供的标准提取方法
            name = self._extract_title(soup)
            time = self._extract_time(soup)
            content = self._extract_content(soup)
            
            # 如果没有获取到标题，尝试特定的选择器
            if not name:
                # 尝试读卖特有的选择器
                title_selectors = [
                    "h1.m-articleTitle",
                    "h1.articleTitle",
                    "h1.tt-h1",
                    "h1",
                ]
                for selector in title_selectors:
                    title = soup.select_one(selector)
                    if title:
                        name = self.clean_text(title.get_text())
                        break
            
            return NewsArticle(
                name=name or "无标题",
                time=time or "不详",
                content=content or "内容无法提取"
            )
        
        except Exception as e:
            print(f"读卖文章解析失败: {e}")
            return None
    
    def get_source_name(self) -> str:
        return "Yomiuri Online"


class NikkeiNewsParser(ConfigurableNewsParser):
    config = SiteParserConfig(
        source_name="Nikkei",
        base_url="https://www.nikkei.com/",
        homepage_link_selectors=("a[href*='/article/']", "h3 a"),
        article_href_keywords=("/article/",),
        article_title_selectors=("h1", "h1[data-title]", "title"),
        homepage_title_selectors=("h3", "[class*='title']", "span"),
        track_title_attr="data-rn-track-value",
        # 非空占位值，使 _collect_candidates 触发 _has_paywall_ancestor 调用；
        # 实际检测逻辑在下方重写的 _has_paywall_ancestor 中实现。
        paywall_ancestor_classes=("_nikkei_paywall_trigger_",),
    )

    # 首页候选不足或付费文章被过滤后，依次抓取以下分类页补充免费文章
    _FALLBACK_SECTION_URLS: tuple[str, ...] = (
        "https://www.nikkei.com/news/category",              # 速報
        "https://www.nikkei.com/news/category/economy/",     # 経済
        "https://www.nikkei.com/news/category/politics/",    # 政治
        "https://www.nikkei.com/news/category/business/",    # ビジネス
        "https://www.nikkei.com/news/category/international/",  # 国際
        "https://www.nikkei.com/news/category/technology/",  # テック
    )

    def _has_paywall_ancestor(self, tag) -> bool:
        """检测首页文章链接是否为付费限定 — 使用日经稳定的 DOM 标记。"""
        node = tag
        for _ in range(6):
            if not node.parent:
                break
            node = node.parent
            # 最稳定标记：会員限定記事图标（alt 文本不随 CSS hash 变动）
            if node.find("img", alt="会員限定記事"):
                return True
            # 备用：子元素 class 名含 lockIcon
            for child in node.children:
                if not hasattr(child, "get"):
                    continue
                classes = " ".join(child.get("class", []))
                if "lockIcon" in classes:
                    return True
        return False

    def parse_websites(self, html: str, num_articles: int = 5) -> List[NewsArticle]:
        """从日经首页（及分类页兜底）解析新闻列表，优先展示未加锁文章"""
        articles = []
        candidate_limit = _homepage_candidate_limit(num_articles)
        try:
            soup = BeautifulSoup(html, "html.parser")
            seen_hrefs: set[str] = set()
            candidates: list[tuple[str, str]] = []

            # 第一步：从首页收集（_collect_candidates 已调用 _has_paywall_ancestor 过滤付费文章）
            for selector in self.config.homepage_link_selectors:
                self._collect_candidates(soup.select(selector), seen_hrefs, candidates, candidate_limit)
                if len(candidates) >= candidate_limit:
                    break

            # 第二步：候选不足时依次抓取分类页补充
            if len(candidates) < candidate_limit:
                from app.services.scraper import scraper
                for section_url in self._FALLBACK_SECTION_URLS:
                    if len(candidates) >= candidate_limit:
                        break
                    ok, section_html = scraper.fetch_and_validate(section_url)
                    if not ok or not section_html:
                        continue
                    section_soup = BeautifulSoup(section_html, "html.parser")
                    for selector in self.config.homepage_link_selectors:
                        self._collect_candidates(
                            section_soup.select(selector), seen_hrefs, candidates, candidate_limit
                        )
                        if len(candidates) >= candidate_limit:
                            break

            # 第三步：逐条抓取详情页（parse_article 对截断内容返回 None，再次过滤）
            for title, href in candidates:
                if len(articles) >= num_articles:
                    break
                try:
                    article = _fetch_article_with_parser(
                        self, href, fallback_title=title, fallback_time="不详"
                    )
                    if article:
                        articles.append(article)
                except Exception as e:
                    print(f"获取日经文章内容失败 {href}: {e}")

            return articles[:num_articles]
        except Exception as e:
            print(f"日经解析器错误: {e}")
            return []

    # 付费墙关键词：出现在文章正文中说明内容被截断
    _PAYWALL_KEYWORDS: tuple[str, ...] = (
        "ログイン",
        "会員登録",
        "有料会員",
        "日経電子版に登録",
        "日経電子版をご利用ください",
        "続きを読むには",
        "残り",
    )
    _PAYWALL_PATTERN = re.compile(r'残り\d+文字')

    def parse_article(self, html: str) -> Optional[NewsArticle]:
        try:
            soup = BeautifulSoup(html, "html.parser")
            name = self._extract_title(soup)
            time = self._extract_time(soup)

            article_el = soup.select_one("article")
            if article_el:
                # 移除付费/登录提示区块（通常是较小的 div/section/aside）
                for section in article_el.find_all(["div", "section", "aside"]):
                    section_text = section.get_text(strip=True)
                    if len(section_text) < 300 and any(kw in section_text for kw in self._PAYWALL_KEYWORDS):
                        section.decompose()

                paragraphs = []
                for p in article_el.find_all("p"):
                    if self._is_in_excluded_section(p):
                        continue
                    text = self.clean_text(p.get_text())
                    if not text or len(text) < 10:
                        continue
                    # 跳过含有付费墙残余标记的段落
                    if self._PAYWALL_PATTERN.search(text):
                        continue
                    if any(kw in text for kw in self._PAYWALL_KEYWORDS):
                        continue
                    if self._is_valid_paragraph(text):
                        paragraphs.append(text)

                content = "\n\n".join(paragraphs) if paragraphs else ""
            else:
                content = self._extract_content(soup)

            # 内容过短说明几乎全部被付费墙遮挡，跳过该文章
            if not content or len(content.strip()) < 30:
                return None

            return NewsArticle(
                name=name or "无标题",
                time=time or "不详",
                content=content,
            )
        except Exception as error:
            print(f"Nikkei 文章解析失败: {error}")
            return None


class AsahiNewsParser(ConfigurableNewsParser):
    config = SiteParserConfig(
        source_name="Asahi Shimbun",
        base_url="https://www.asahi.com/",
        homepage_link_selectors=("a[href*='/articles/']", ".Title a", "h3 a"),
        article_href_keywords=("/articles/",),
        article_href_patterns=(r"/articles/[A-Za-z0-9]+\.html",),
        article_title_selectors=("h1", "[class*='Title']", "title"),
        homepage_title_selectors=("h3", "[class*='Title']", "span"),
        excluded_href_keywords=("/special/", "/gallery/", "/video/"),
    )

    # 首页候选不足时，按顺序抓取以下 sitemap 补充（sitemap 同时提供标题和日期）
    _FALLBACK_SITEMAP_URLS: tuple[str, ...] = (
        "https://www.asahi.com/sitemap/sitemap_national.xml",
        "https://www.asahi.com/sitemap/sitemap_business.xml",
        "https://www.asahi.com/sitemap/sitemap_politics.xml",
        "https://www.asahi.com/sitemap/sitemap_international.xml",
    )

    def _has_paywall_ancestor(self, tag) -> bool:
        """检测首页文章链接是否为付费限定。

        朝日使用金色钥匙图标 <img alt="有料記事"> 标记付费文章，
        该图标位于直接包裹 <a> 的 div.c-articleModule 内（Level 1），
        只向上遍历 4 层，避免误匹配页面远处兄弟节点中的图标。
        """
        node = tag
        for _ in range(4):
            if not node.parent:
                break
            node = node.parent
            if node.find("img", {"alt": "有料記事"}):
                return True
        return False

    def _collect_from_sitemap(
        self,
        sitemap_url: str,
        collected: list,
        seen_urls: set,
        candidate_limit: int,
    ) -> None:
        """从朝日 sitemap XML 中提取文章规范 URL 与标题。"""
        from app.services.scraper import scraper

        ok, xml_text = scraper.fetch_and_validate(sitemap_url)
        if not ok or not xml_text:
            return

        for item_xml in re.findall(r"<url>(.*?)</url>", xml_text, re.DOTALL):
            if len(collected) >= candidate_limit:
                break

            loc_m = re.search(r"<loc>(https?://[^<]+)</loc>", item_xml)
            title_m = re.search(r"<news:title>(.*?)</news:title>", item_xml, re.DOTALL)
            if not loc_m:
                continue

            url = loc_m.group(1).strip()
            if not self._is_valid_article_href(url):
                continue
            if url in seen_urls:
                continue

            title = self.clean_text(title_m.group(1)) if title_m else ""
            if len(title) <= 3:
                continue

            seen_urls.add(url)
            collected.append((title, url))

    def parse_websites(self, html: str, num_articles: int = 5) -> List[NewsArticle]:
        """从朝日新闻首页（及 sitemap 兜底）解析新闻列表，自动过滤付费文章。"""
        articles = []
        candidate_limit = _homepage_candidate_limit(num_articles)
        try:
            soup = BeautifulSoup(html, "html.parser")

            # 预扫描：以规范 URL（去掉查询参数）为粒度建立付费文章集合
            # 同一篇付费文章可能在多个区块出现（如主内容区+排行榜），
            # 以 URL 维度统一排除，避免从非付费区块误收录。
            paid_urls: set[str] = set()
            for link in soup.find_all("a", href=True):
                href = _normalize_href(self.config.base_url, link.get("href", ""))
                if "/articles/" not in href:
                    continue
                if self._has_paywall_ancestor(link):
                    paid_urls.add(href.split("?")[0])

            seen_urls: set[str] = set()
            candidates: list[tuple[str, str]] = []

            # 第一步：从首页收集候选（去重 + 跳过付费 URL）
            for link in soup.find_all("a", href=True):
                if len(candidates) >= candidate_limit:
                    break
                href = _normalize_href(self.config.base_url, link.get("href", ""))
                if not href or not self._is_valid_article_href(href):
                    continue
                canonical = href.split("?")[0]
                if canonical in seen_urls or canonical in paid_urls:
                    continue
                title = self._extract_homepage_title(link)
                if len(title) <= 5:
                    continue
                seen_urls.add(canonical)
                candidates.append((title, canonical))

            # 第二步：候选不足时依次抓取 sitemap 补充
            if len(candidates) < candidate_limit:
                for sitemap_url in self._FALLBACK_SITEMAP_URLS:
                    if len(candidates) >= candidate_limit:
                        break
                    self._collect_from_sitemap(
                        sitemap_url, candidates, seen_urls, candidate_limit
                    )

            # 第三步：逐条抓取详情页（parse_article 对付费文章返回 None，二次过滤）
            for title, href in candidates:
                if len(articles) >= num_articles:
                    break
                try:
                    article = _fetch_article_with_parser(
                        self, href, fallback_title=title, fallback_time="不详"
                    )
                    if article:
                        articles.append(article)
                except Exception as e:
                    print(f"获取朝日文章内容失败 {href}: {e}")

            return articles[:num_articles]
        except Exception as e:
            print(f"朝日解析器错误: {e}")
            return []

    def parse_article(self, html: str) -> Optional[NewsArticle]:
        """解析朝日单篇文章：精准提取正文，付费文章返回 None。"""
        try:
            soup = BeautifulSoup(html, "html.parser")
            name = self._extract_title(soup)
            time = self._extract_time(soup)

            main = soup.find("main", id="main")
            if not main:
                # 无 main 标签时回退到通用提取
                content = self._extract_content(soup)
                return NewsArticle(
                    name=name or "无标题",
                    time=time or "不详",
                    content=content or "内容无法提取",
                )

            # 检测付费墙：朝日付费文章在 main 内有包含 "この記事は有料記事です" 的短 div
            for div in main.find_all("div"):
                div_text = div.get_text(strip=True)
                if "この記事は有料記事です" in div_text and len(div_text) < 400:
                    return None  # 付费文章，跳过

            # 定位文章正文区域：main 的直接子 div 中，找第一个包含实质性 <p> 段落的 div
            # 朝日使用混淆 CSS 类名（如 nfyQp），无法依赖固定类名，故用内容特征定位
            body_div = None
            for child in main.find_all("div", recursive=False):
                content_ps = [
                    p for p in child.find_all("p")
                    if len(p.get_text(strip=True)) > 30
                    and "PrIcon" not in p.get("class", [])
                    and not p.find_parent(("figure", "figcaption", "picture"))
                ]
                if len(content_ps) >= 2:
                    body_div = child
                    break

            if not body_div:
                content = self._extract_content(soup)
                return NewsArticle(
                    name=name or "无标题",
                    time=time or "不详",
                    content=content or "内容无法提取",
                )

            # 从正文区域提取段落，遇到 _gtm_LastLine（文章结尾哨兵）停止
            paragraphs = []
            for p in body_div.find_all("p"):
                if p.get("id") == "_gtm_LastLine":
                    break
                if self._is_in_excluded_section(p):
                    continue
                # 移除 p 内残余的媒体标签
                for remove_tag in p(["script", "style", "picture", "figure", "figcaption"]):
                    remove_tag.decompose()
                text = self.clean_text(p.get_text())
                if self._is_valid_paragraph(text):
                    paragraphs.append(text)

            content = "\n\n".join(paragraphs)

            # 内容过短说明付费墙截断，跳过
            if not content or len(content.strip()) < 30:
                return None

            return NewsArticle(
                name=name or "无标题",
                time=time or "不详",
                content=content,
            )
        except Exception as e:
            print(f"朝日文章解析失败: {e}")
            return None

    # 首页候选不足时，按顺序抓取以下 sitemap 补充（sitemap 包含标题，无需额外抓取首页）
    _FALLBACK_SITEMAP_URLS: tuple[str, ...] = (
        "https://www.asahi.com/sitemap/sitemap_national.xml",
        "https://www.asahi.com/sitemap/sitemap_business.xml",
        "https://www.asahi.com/sitemap/sitemap_politics.xml",
        "https://www.asahi.com/sitemap/sitemap_international.xml",
    )

    def _has_paywall_ancestor(self, tag) -> bool:
        """检测首页文章链接是否为付费限定 — 朝日使用金色钥匙图标标记付费内容。

        付费文章的钥匙图标位于直接包裹 <a> 的 div.c-articleModule 内（Level 1），
        只需向上遍历 4 层，避免误匹配远处兄弟节点中的图标。
        """
        node = tag
        for _ in range(4):
            if not node.parent:
                break
            node = node.parent
            # 稳定标记：付费文章含有 alt="有料記事" 的金色钥匙图标
            if node.find("img", {"alt": "有料記事"}):
                return True
        return False

    def _collect_from_sitemap(
        self,
        sitemap_url: str,
        collected: list,
        seen_hrefs: set,
        candidate_limit: int,
    ) -> None:
        """从朝日 sitemap XML 中提取文章 URL 与标题。"""
        from app.services.scraper import scraper

        ok, xml_text = scraper.fetch_and_validate(sitemap_url)
        if not ok or not xml_text:
            return

        for item_xml in re.findall(r"<url>(.*?)</url>", xml_text, re.DOTALL):
            if len(collected) >= candidate_limit:
                break

            loc_m = re.search(r"<loc>(https?://[^<]+)</loc>", item_xml)
            title_m = re.search(r"<news:title>(.*?)</news:title>", item_xml, re.DOTALL)
            if not loc_m:
                continue

            url = loc_m.group(1).strip()
            if not self._is_valid_article_href(url):
                continue
            if url in seen_hrefs:
                continue

            title = self.clean_text(title_m.group(1)) if title_m else ""
            if len(title) <= 3:
                continue

            seen_hrefs.add(url)
            collected.append((title, url))

    def parse_websites(self, html: str, num_articles: int = 5) -> List[NewsArticle]:
        """从朝日新闻首页（及 sitemap 兜底）解析新闻列表，自动过滤付费文章。"""
        articles = []
        candidate_limit = _homepage_candidate_limit(num_articles)
        try:
            soup = BeautifulSoup(html, "html.parser")
            seen_hrefs: set[str] = set()
            candidates: list[tuple[str, str]] = []

            # 第一步：从首页收集（_collect_candidates 已调用 _has_paywall_ancestor 跳过付费链接）
            for selector in self.config.homepage_link_selectors:
                self._collect_candidates(
                    soup.select(selector), seen_hrefs, candidates, candidate_limit
                )
                if len(candidates) >= candidate_limit:
                    break

            # 第二步：候选不足时依次抓取 sitemap 补充
            if len(candidates) < candidate_limit:
                for sitemap_url in self._FALLBACK_SITEMAP_URLS:
                    if len(candidates) >= candidate_limit:
                        break
                    self._collect_from_sitemap(
                        sitemap_url, candidates, seen_hrefs, candidate_limit
                    )

            # 第三步：逐条抓取详情页（parse_article 对付费文章返回 None，再次兜底过滤）
            for title, href in candidates:
                if len(articles) >= num_articles:
                    break
                try:
                    article = _fetch_article_with_parser(
                        self, href, fallback_title=title, fallback_time="不详"
                    )
                    if article:
                        articles.append(article)
                except Exception as e:
                    print(f"获取朝日文章内容失败 {href}: {e}")

            return articles[:num_articles]
        except Exception as e:
            print(f"朝日解析器错误: {e}")
            return []

    def parse_article(self, html: str) -> Optional[NewsArticle]:
        """解析朝日单篇文章：精准提取正文，付费文章返回 None。"""
        try:
            soup = BeautifulSoup(html, "html.parser")
            name = self._extract_title(soup)
            time = self._extract_time(soup)

            main = soup.find("main", id="main")
            if not main:
                # 无 main 标签时回退到通用提取
                content = self._extract_content(soup)
                return NewsArticle(
                    name=name or "无标题",
                    time=time or "不详",
                    content=content or "内容无法提取",
                )

            # 检测付费墙：朝日付费文章在 main 内有包含 "この記事は有料記事です" 的短 div
            for div in main.find_all("div"):
                div_text = div.get_text(strip=True)
                if "この記事は有料記事です" in div_text and len(div_text) < 400:
                    return None  # 付费文章，跳过

            # 定位文章正文区域：main 的直接子 div 中，找第一个包含实质性 <p> 段落的 div
            # 朝日使用混淆 CSS 类名（如 nfyQp），无法依赖固定类名，故用内容特征定位
            body_div = None
            for child in main.find_all("div", recursive=False):
                content_ps = [
                    p for p in child.find_all("p")
                    if len(p.get_text(strip=True)) > 30
                    and "PrIcon" not in p.get("class", [])
                    and not p.find_parent(("figure", "figcaption", "picture"))
                ]
                if len(content_ps) >= 2:
                    body_div = child
                    break

            if not body_div:
                content = self._extract_content(soup)
                return NewsArticle(
                    name=name or "无标题",
                    time=time or "不详",
                    content=content or "内容无法提取",
                )

            # 从正文区域提取段落，遇到 _gtm_LastLine（文章结尾哨兵）停止
            paragraphs = []
            for p in body_div.find_all("p"):
                if p.get("id") == "_gtm_LastLine":
                    break
                if self._is_in_excluded_section(p):
                    continue
                # 移除 p 内残余的媒体标签
                for remove_tag in p(["script", "style", "picture", "figure", "figcaption"]):
                    remove_tag.decompose()
                text = self.clean_text(p.get_text())
                if self._is_valid_paragraph(text):
                    paragraphs.append(text)

            content = "\n\n".join(paragraphs)

            # 内容过短说明付费墙截断，跳过
            if not content or len(content.strip()) < 30:
                return None

            return NewsArticle(
                name=name or "无标题",
                time=time or "不详",
                content=content,
            )
        except Exception as e:
            print(f"朝日文章解析失败: {e}")
            return None


class MainichiNewsParser(ConfigurableNewsParser):
    config = SiteParserConfig(
        source_name="Mainichi Shimbun",
        base_url="https://mainichi.jp/",
        homepage_link_selectors=("a[href*='/articles/']", ".articletitle a", "h2 a"),
        article_href_keywords=("/articles/",),
        article_href_patterns=(r"/articles/\d{8}/",),
        article_title_selectors=("h1", "[class*='title']", "title"),
        homepage_title_selectors=(".articletitle", "h2", "span"),
        excluded_href_keywords=("/graphs/", "/feature/", "/podcasts/", "/info/"),
        # 首页中标识会员限定内容区块的祖先 class（topmember 特辑板块）
        paywall_ancestor_classes=(
            "topmemberremarkable-item",
            "topmemberremarkablelist",
            "topmemberremarkablelist-item",
            "icon-member-privilege",
        ),
    )

    # 兜底分类页：首页候选不足时依次抓取
    _FALLBACK_SECTION_URLS: tuple[str, ...] = (
        "https://mainichi.jp/flash/",          # 最新記事
        "https://mainichi.jp/seiji/",           # 政治
        "https://mainichi.jp/biz/",             # 経済
        "https://mainichi.jp/international/",   # 国際
        "https://mainichi.jp/society/",         # 社会
    )

    def parse_websites(self, html: str, num_articles: int = 5) -> List[NewsArticle]:
        """从每日新闻首页（及分类页兜底）解析新闻列表，过滤付费文章。"""
        articles = []
        candidate_limit = _homepage_candidate_limit(num_articles)
        try:
            soup = BeautifulSoup(html, "html.parser")
            seen_hrefs: set[str] = set()
            candidates: list[tuple[str, str]] = []

            # 第一步：从首页收集（_collect_candidates 已通过 _has_paywall_ancestor 过滤付费区块）
            for selector in self.config.homepage_link_selectors:
                self._collect_candidates(
                    soup.select(selector), seen_hrefs, candidates, candidate_limit
                )
                if len(candidates) >= candidate_limit:
                    break

            # 第二步：候选不足时依次抓取分类页补充
            if len(candidates) < candidate_limit:
                from app.services.scraper import scraper
                for section_url in self._FALLBACK_SECTION_URLS:
                    if len(candidates) >= candidate_limit:
                        break
                    ok, section_html = scraper.fetch_and_validate(section_url)
                    if not ok or not section_html:
                        continue
                    section_soup = BeautifulSoup(section_html, "html.parser")
                    for selector in self.config.homepage_link_selectors:
                        self._collect_candidates(
                            section_soup.select(selector), seen_hrefs, candidates, candidate_limit
                        )
                        if len(candidates) >= candidate_limit:
                            break

            # 第三步：逐条抓取详情页（parse_article 对付费文章返回 None，二次过滤）
            for title, href in candidates:
                if len(articles) >= num_articles:
                    break
                try:
                    article = _fetch_article_with_parser(
                        self, href, fallback_title=title, fallback_time="不详"
                    )
                    if article:
                        articles.append(article)
                except Exception as e:
                    print(f"获取每日文章内容失败 {href}: {e}")

            return articles[:num_articles]
        except Exception as e:
            print(f"每日新闻解析器错误: {e}")
            return []

    def parse_article(self, html: str) -> Optional[NewsArticle]:
        """解析每日新闻单篇文章：从 JSON-LD datePublished 提取时间，付费文章返回 None。"""
        try:
            soup = BeautifulSoup(html, "html.parser")
            name = self._extract_title(soup)

            # 1. 时间：优先从 JSON-LD datePublished 提取
            time_str = ""
            for script in soup.find_all("script", type="application/ld+json"):
                try:
                    data = json.loads(script.string or "")
                    if isinstance(data, dict) and "datePublished" in data:
                        time_str = self._parse_time(data["datePublished"])
                        break
                except Exception:
                    pass

            # 兜底：cXenseParse 发布时间 meta 或 article:modified_time
            if not time_str:
                for m_name, m_attr in (
                    ("cXenseParse:recs:publishtime", "name"),
                    ("article:modified_time", "property"),
                ):
                    meta = soup.select_one(f"meta[{m_attr}='{m_name}']")
                    if meta and meta.get("content"):
                        time_str = self._parse_time(meta.get("content", ""))
                        if time_str:
                            break

            # 兜底：基类通用逻辑
            if not time_str:
                time_str = self._extract_time(soup)

            # 2. 付费墙检测：存在 .paywallpanel-wrapper 即为付费文章，跳过
            if soup.select_one(".paywallpanel-wrapper"):
                return None

            # 3. 正文提取：从 <article> 内收集段落
            article_el = soup.select_one("article")
            if article_el:
                paragraphs = []
                for p in article_el.find_all("p"):
                    if self._is_in_excluded_section(p):
                        continue
                    text = p.get_text(strip=True)
                    if self._is_valid_paragraph(text):
                        paragraphs.append(text)
                content = "\n".join(paragraphs) if paragraphs else self._extract_content(soup)
            else:
                content = self._extract_content(soup)

            if not content or len(content) < 30:
                return None

            return NewsArticle(
                name=name or "无标题",
                time=time_str or "不详",
                content=content,
            )
        except Exception as e:
            print(f"每日文章解析错误: {e}")
            return None


class SankeiNewsParser(ConfigurableNewsParser):
    config = SiteParserConfig(
        source_name="Sankei News",
        base_url="https://www.sankei.com/",
        homepage_link_selectors=("a[href*='/article/']", "h2 a", ".m-card__title a"),
        article_href_keywords=("/article/",),
        article_href_patterns=(r"/article/\d{8}-[A-Z0-9]+/?$",),
        article_title_selectors=("h1", "[class*='title']", "title"),
        homepage_title_selectors=("h2", "[class*='title']", "span"),
        excluded_href_keywords=("/photo/", "/premium/", "/ranking/", "/live/"),
    )


class JijiNewsParser(ConfigurableNewsParser):
    config = SiteParserConfig(
        source_name="Jiji Press",
        base_url="https://www.jiji.com/",
        homepage_link_selectors=("a[href*='/jc/article']", ".HomeTopHeadline a", "h3 a"),
        article_href_keywords=("/jc/article",),
        article_href_patterns=(r"/jc/article\?k=[^&#]+",),
        article_title_selectors=("h1", "[class*='ArticleTitle']", "title"),
        homepage_title_selectors=("[class*='Headline']", "h3", "span"),
        excluded_href_keywords=("bookpub.", "/jc/v", "/sp", "/news2k"),
    )


class NTVNewsParser(ConfigurableNewsParser):
    config = SiteParserConfig(
        source_name="Nippon TV News NNN",
        base_url="https://news.ntv.co.jp/",
        homepage_link_selectors=("a[href*='/category/']", "a.ArticleCard", ".news-list a"),
        article_href_keywords=("/category/",),
        article_href_patterns=(r"/category/[a-z-]+/[a-z0-9]+$",),
        article_title_selectors=("h1", "[class*='title']", "title"),
        homepage_title_selectors=("[class*='headline']", "h3", "[class*='title']", "span"),
        excluded_href_keywords=("/new/", "/live", "/feature", "/series/"),
    )


class FNNPrimeNewsParser(ConfigurableNewsParser):
    config = SiteParserConfig(
        source_name="FNN Prime Online",
        base_url="https://www.fnn.jp/",
        homepage_link_selectors=("a[href*='/articles/-/']", "h3 a", "a[href*='/articles/']"),
        article_href_keywords=("/articles/",),
        article_title_selectors=("h1", "[class*='title']", "title"),
        homepage_title_selectors=("h3", "[class*='title']", "span"),
    )


class TVAsahiNewsParser(ConfigurableNewsParser):
    config = SiteParserConfig(
        source_name="Tele-Asa News",
        base_url="https://news.tv-asahi.co.jp/",
        homepage_link_selectors=(),
        article_href_keywords=("/articles/",),
        article_title_selectors=("h1", "[class*='title']", "title"),
        homepage_title_selectors=("h3", "[class*='title']", "span"),
    )

    def parse_websites(self, html: str, num_articles: int = 5) -> List[NewsArticle]:
        from app.services.scraper import scraper

        articles = []
        try:
            success, sitemap_xml = scraper.fetch_and_validate("https://news.tv-asahi.co.jp/sitemap.xml")
            if not success or not sitemap_xml:
                return []

            matches = re.findall(
                r"<loc>(https://news\.tv-asahi\.co\.jp/[^<]+)</loc>.*?<news:title>([^<]+)</news:title>",
                sitemap_xml,
                re.DOTALL,
            )
            for href, title in matches[:_homepage_candidate_limit(num_articles)]:
                if len(articles) >= num_articles:
                    break

                try:
                    article = _fetch_article_with_parser(
                        self,
                        href,
                        fallback_title=title,
                        fallback_time="不详",
                    )
                    if article:
                        articles.append(article)
                except Exception as error:
                    print(f"获取 TVAsahi 文章失败 {href}: {error}")

            return articles[:num_articles]
        except Exception as error:
            print(f"TVAsahi 解析器错误: {error}")
            return []


class NikkeiCNNewsParser(ConfigurableNewsParser):
    config = SiteParserConfig(
        source_name="Nikkei Chinese",
        base_url="https://cn.nikkei.com/",
        homepage_link_selectors=("a[href$='.html']", "a[href*='-20']", "h3 a"),
        article_href_patterns=(
            r"/[^?#]+-20\d{2}-\d{2}-\d{2}[^?#]*\.html$",
            r"/[^?#]+/\d+-20\d{2}-\d{2}-\d{2}[^?#]*\.html$",
        ),
        article_title_selectors=("h1", "[class*='title']", "title"),
        homepage_title_selectors=("h3", "[class*='title']", "span"),
        track_title_attr="data-rn-track-value",
        excluded_href_keywords=("/column/", "/opinion/", "/images/", "/about/"),
    )


class KyodoCNNewsParser(ConfigurableNewsParser):
    config = SiteParserConfig(
        source_name="Kyodo Chinese",
        base_url="https://china.kyodonews.net/",
        homepage_link_selectors=("a[href*='/articles/-/']", ".main-news a", "h3 a"),
        article_href_keywords=("/articles/-/",),
        article_href_patterns=(r"/articles/-/\d+$",),
        article_title_selectors=("h1", "[class*='title']", "title"),
        homepage_title_selectors=("h3", "[class*='title']", "span"),
        excluded_href_keywords=("/list/", "/rss", "/search"),
    )


class NHKWorldZHParser(ConfigurableNewsParser):
    config = SiteParserConfig(
        source_name="NHK World Chinese",
        base_url="https://www3.nhk.or.jp/nhkworld/zh/news/",
        homepage_link_selectors=(),
        article_href_keywords=("/nhkworld/zh/news/",),
        article_href_patterns=(r"/nhkworld/zh/news/[^/]+/?$",),
        article_title_selectors=("h1", "[class*='title']", "title"),
        homepage_title_selectors=("h3", "[class*='title']", "span"),
    )

    def parse_websites(self, html: str, num_articles: int = 5) -> List[NewsArticle]:
        from app.services.scraper import scraper

        articles = []
        try:
            success, sitemap_xml = scraper.fetch_and_validate(
                "https://www3.nhk.or.jp/nhkworld/data/zh/news/sitemap.xml"
            )
            if not success or not sitemap_xml:
                return []

            hrefs = re.findall(r"<loc>(https://www3\.nhk\.or\.jp/nhkworld/zh/news/[^<]+)</loc>", sitemap_xml)
            for href in hrefs[:_homepage_candidate_limit(num_articles)]:
                if len(articles) >= num_articles:
                    break

                title = href.rstrip('/').split('/')[-1]
                try:
                    article = _fetch_article_with_parser(
                        self,
                        href,
                        fallback_title=title,
                        fallback_time="不详",
                    )
                    if article:
                        articles.append(article)
                except Exception as error:
                    print(f"获取 NHK World 中文文章失败 {href}: {error}")

            return articles[:num_articles]
        except Exception as error:
            print(f"NHK World 中文解析器错误: {error}")
            return []


class TBSNewsDigParser(ConfigurableNewsParser):
    config = SiteParserConfig(
        source_name="TBS NEWS DIG",
        base_url="https://newsdig.tbs.co.jp/",
        homepage_link_selectors=("a[href*='/articles/-/']",),
        article_href_keywords=("/articles/-/",),
        article_title_selectors=("h1", "[class*='title']", "title"),
        homepage_title_selectors=("h3", "span"),
    )

    def _extract_candidates_from_html(self, html: str, candidate_limit: int) -> list[tuple[str, str]]:
        candidates = []
        seen_hrefs = set()
        for href, title in re.findall(r'"(/articles/-/\d+)"[^\n]{0,400}?"title"\s*:\s*"([^"]+)"', html):
            normalized_href = _normalize_href(self.config.base_url, href)
            if normalized_href in seen_hrefs:
                continue
            seen_hrefs.add(normalized_href)
            candidates.append((self.clean_text(unescape(title)), normalized_href))
            if len(candidates) >= candidate_limit:
                break
        return candidates
