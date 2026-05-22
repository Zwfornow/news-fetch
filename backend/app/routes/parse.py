"""解析 API 路由"""
import random
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from app.services.scraper import scraper
from app.services.pdf_generator import pdf_generator
from app.services.parsers.base import NewsArticle
from app.services.parsers.implementations import (
    YahooNewsParser, NHKNewsParser, GenericNewsParser, YomiuriNewsParser,
    NikkeiNewsParser, AsahiNewsParser, MainichiNewsParser, SankeiNewsParser,
    JijiNewsParser, NTVNewsParser, TBSNewsDigParser, FNNPrimeNewsParser,
    TVAsahiNewsParser, NikkeiCNNewsParser, KyodoCNNewsParser,
    NHKWorldZHParser,
)
from app.database import db


router = APIRouter(prefix="/api", tags=["parse"])


# 请求/响应模型
class ParseWebsiteRequest(BaseModel):
    """网站聚合解析请求"""
    url: str
    num_articles: int = 5  # 默认5篇，最多10篇
    
    class Config:
        json_schema_extra = {
            "example": {
                "url": "https://news.yahoo.co.jp",
                "num_articles": 5
            }
        }


class ParseArticleRequest(BaseModel):
    """单篇文章解析请求"""
    url: str


class NewsArticleResponse(BaseModel):
    """新闻文章响应"""
    name: str
    time: str
    content: str
    is_exported: bool = False  # 是否已导出过PDF


class ParseWebsiteResponse(BaseModel):
    """网站解析响应"""
    articles: List[NewsArticleResponse]
    source: str
    count: int


class PDFExportRequest(BaseModel):
    """PDF 导出请求"""
    articles: List[NewsArticleResponse]
    filename: Optional[str] = None
    document_title: Optional[str] = None


def get_parser_for_url(url: str):
    """根据 URL 选择合适的解析器"""
    url_lower = url.lower()
    
    if "nhkworld" in url_lower:
        return NHKWorldZHParser()
    elif "cn.nikkei.com" in url_lower:
        return NikkeiCNNewsParser()
    elif "kyodonews.net" in url_lower:
        return KyodoCNNewsParser()
    elif "newsdig.tbs.co.jp" in url_lower:
        return TBSNewsDigParser()
    elif "news.ntv.co.jp" in url_lower:
        return NTVNewsParser()
    elif "news.tv-asahi.co.jp" in url_lower:
        return TVAsahiNewsParser()
    elif "fnn.jp" in url_lower:
        return FNNPrimeNewsParser()
    elif "nikkei.com" in url_lower:
        return NikkeiNewsParser()
    elif "asahi.com" in url_lower:
        return AsahiNewsParser()
    elif "mainichi.jp" in url_lower:
        return MainichiNewsParser()
    elif "sankei.com" in url_lower:
        return SankeiNewsParser()
    elif "jiji.com" in url_lower:
        return JijiNewsParser()
    elif "yahoo" in url_lower:
        return YahooNewsParser()
    elif "nhk" in url_lower:
        return NHKNewsParser()
    elif "yomiuri" in url_lower:
        return YomiuriNewsParser()
    else:
        return GenericNewsParser()


def _pick_articles(
    articles: List[NewsArticle],
    requested_count: int,
) -> List[NewsArticle]:
    """随机返回指定数量文章，不按已下载状态过滤。"""
    shuffled_articles = articles[:]
    random.shuffle(shuffled_articles)
    return shuffled_articles[:requested_count]


@router.post("/parse/websites", response_model=ParseWebsiteResponse)
async def parse_websites(request: ParseWebsiteRequest):
    """
    解析网站首页获取多篇新闻
    
    - **url**: 网站地址（如 news.yahoo.co.jp）
    - **num_articles**: 期望获取的新闻数量（1-10，默认5）
    """
    # 验证输入
    if not request.url:
        raise HTTPException(status_code=400, detail="URL 不能为空")
    if not (1 <= request.num_articles <= 10):
        raise HTTPException(status_code=400, detail="新闻数量必须在 1-10 之间")
    
    # 获取 HTML
    # 注意：部分解析器（如 NHK）会忽略此 html 并自行抓取 RSS/Sitemap，
    # 因此首页抓取失败时不立即报错，而是传入空字符串让解析器自主处理。
    success, html = scraper.fetch_and_validate(request.url)
    if not success or not html:
        html = ""
    
    # 选择解析器
    parser = get_parser_for_url(request.url)
    
    # 解析新闻
    try:
        candidate_count = max(request.num_articles * 4, 30)
        parsed_articles = parser.parse_websites(html, candidate_count)
        articles = _pick_articles(parsed_articles, request.num_articles)
        if not articles:
            raise HTTPException(status_code=400, detail="当前未能获取到可用新闻，请稍后再试或更换新闻源")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"解析失败: {str(e)}")
    
    # 转换为响应格式，检查每篇文章是否已导出
    articles_response = [
        NewsArticleResponse(
            name=a.name,
            time=a.time,
            content=a.content,
            is_exported=db.is_article_exported(a.name, a.time)
        )
        for a in articles
    ]
    
    return ParseWebsiteResponse(
        articles=articles_response,
        source=parser.get_source_name(),
        count=len(articles_response),
    )


@router.post("/parse/article", response_model=NewsArticleResponse)
async def parse_article(request: ParseArticleRequest):
    """
    解析单篇新闻文章
    
    - **url**: 文章链接地址
    """
    if not request.url:
        raise HTTPException(status_code=400, detail="URL 不能为空")
    
    # 获取 HTML
    success, html = scraper.fetch_and_validate(request.url)
    if not success or not html:
        raise HTTPException(status_code=400, detail="无法获取文章内容，请检查 URL 是否正确")
    
    # 选择解析器
    parser = get_parser_for_url(request.url)
    
    # 解析文章
    try:
        article = parser.parse_article(html)
        if not article:
            raise HTTPException(status_code=400, detail="无法解析文章内容")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"解析失败: {str(e)}")
    
    return NewsArticleResponse(
        name=article.name,
        time=article.time,
        content=article.content,
        is_exported=db.is_article_exported(article.name, article.time)
    )


@router.post("/export/pdf")
async def export_pdf(request: PDFExportRequest):
    """
    导出新闻为集成 PDF 文件（所有文章在一个PDF中，每个之间有空行）
    
    - **articles**: 新闻列表
    - **filename**: PDF 文件名（可选，默认为第一篇新闻标题）
    """
    if not request.articles:
        raise HTTPException(status_code=400, detail="文章列表不能为空")
    
    # 确定文件名
    if request.filename:
        filename = request.filename
    else:
        # 使用第一篇新闻标题作为文件名，但移除中文字符
        first_title = request.articles[0].name
        # 只保留英文字母、数字和标点符号
        filename = "".join(c if ord(c) < 128 else "" for c in first_title).strip()
        if not filename:
            filename = "news"
        filename = filename[:50] + ".pdf" if len(filename) > 50 else filename + ".pdf"
    
    # 转换为 NewsArticle 对象
    articles = [
        NewsArticle(name=a.name, time=a.time, content=a.content)
        for a in request.articles
    ]
    
    # 生成 PDF
    try:
        pdf_bytes = pdf_generator.generate_pdf(
            articles,
            filename,
            request.document_title or "",
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"PDF 生成失败: {str(e)}")
    
    # 记录已导出的文章
    for article in request.articles:
        try:
            db.mark_article_exported(
                title=article.name,
                time=article.time,
                content_preview=article.content[:200] if article.content else "",
                pdf_filename=filename,
                source="Unknown"
            )
        except Exception as e:
            print(f"记录文章导出失败: {e}")
    
    # 返回 PDF 文件（使用 StreamingResponse 并正确编码文件名）
    from fastapi.responses import StreamingResponse
    from urllib.parse import quote
    
    # RFC 5987 编码文件名
    safe_filename = quote(filename.encode('utf-8'), safe='')
    
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename*=UTF-8\'\'{safe_filename}'
        }
    )


@router.post("/export/pdf-separate")
async def export_pdf_separate(request: PDFExportRequest):
    """
    分别导出每篇新闻为 PDF 文件，返回 ZIP 压缩包
    
    - **articles**: 新闻列表
    """
    if not request.articles:
        raise HTTPException(status_code=400, detail="文章列表不能为空")
    
    from fastapi.responses import StreamingResponse
    import zipfile
    from io import BytesIO
    from urllib.parse import quote
    
    try:
        # 创建内存中的 ZIP 文件
        zip_buffer = BytesIO()
        
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for idx, article_data in enumerate(request.articles, 1):
                # 创建单个 PDF
                article = NewsArticle(
                    name=article_data.name,
                    time=article_data.time,
                    content=article_data.content
                )
                
                # 生成文件名（只使用英文字符）
                pdf_filename_base = "".join(c if ord(c) < 128 else "" for c in article.name).strip()
                if not pdf_filename_base:
                    pdf_filename_base = f"article_{idx}"
                pdf_filename = f"{idx:02d}_{pdf_filename_base[:40]}.pdf"
                
                try:
                    pdf_bytes = pdf_generator.generate_pdf([article], pdf_filename)
                    # 添加到 ZIP
                    zipf.writestr(pdf_filename, pdf_bytes)
                    
                    # 记录导出
                    db.mark_article_exported(
                        title=article.name,
                        time=article.time,
                        content_preview=article.content[:200] if article.content else "",
                        pdf_filename=pdf_filename,
                        source="Unknown"
                    )
                except Exception as e:
                    print(f"生成 {pdf_filename} 失败: {e}")
        
        zip_buffer.seek(0)
        zip_bytes = zip_buffer.getvalue()
        
        # 返回 ZIP 文件
        return StreamingResponse(
            iter([zip_bytes]),
            media_type="application/zip",
            headers={
                "Content-Disposition": 'attachment; filename="news_separate.zip"'
            }
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"PDF 生成失败: {str(e)}")


class CheckExportRequest(BaseModel):
    """检查文章是否已导出"""
    title: str
    time: Optional[str] = ""


@router.post("/check/exported")
async def check_article_exported(request: CheckExportRequest):
    """
    检查文章是否已导出过PDF
    
    - **title**: 文章标题
    - **time**: 发布时间（可选）
    """
    is_exported = db.is_article_exported(title=request.title, time=request.time or "")
    return {
        "title": request.title,
        "time": request.time,
        "is_exported": is_exported
    }


@router.get("/exported-stats")
async def get_exported_stats():
    """获取已导出文章的统计信息"""
    count = db.get_article_export_count()
    recent = db.get_exported_articles(limit=10)
    
    return {
        "total_exported": count,
        "recent_exports": [
            {
                "title": article["title"],
                "time": article["time"],
                "exported_at": article["exported_at"],
                "pdf_filename": article["pdf_filename"]
            }
            for article in recent
        ]
    }


@router.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy"}
