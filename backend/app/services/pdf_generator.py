"""PDF 生成服务"""
from typing import List
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from io import BytesIO
from app.services.parsers.base import NewsArticle
import os


class PDFGenerator:
    """PDF 生成器"""
    
    def __init__(self):
        """初始化 PDF 生成器，注册中文字体"""
        self.font_name = "Helvetica"  # 默认值
        
        # 字体搜索路径列表 - macOS 中文字体优先
        font_paths = [
            "/System/Library/Fonts/Hiragino Sans GB.ttc",  # macOS 内置中文字体（GB简体）
            "/System/Library/Fonts/STHeiti Medium.ttc",     # 华文黑体
            "/Library/Fonts/PingFang.ttc",                  # 苹方字体（用户级）
            "/Library/Fonts/SimHei.ttf",                    # 微软雅黑（可能从Windows迁移）
            "/usr/local/share/fonts/NotoSansCJK-Regular.ttc",  # Noto Sans CJK
            "/opt/homebrew/share/fonts/NotoSansCJK-Regular.ttc",  # Homebrew 字体
        ]
        
        font_loaded = False
        for font_path in font_paths:
            if os.path.exists(font_path):
                try:
                    pdfmetrics.registerFont(
                        TTFont("CustomFont", font_path)
                    )
                    self.font_name = "CustomFont"
                    print(f"✓ 中文字体加载成功: {font_path}")
                    font_loaded = True
                    break
                except Exception as e:
                    print(f"✗ 字体加载失败 {font_path}: {e}")
        
        if not font_loaded:
            print("⚠ 警告：未找到适合的中文字体，使用默认字体（可能显示乱码）")
    
    def generate_pdf(
        self,
        articles: List[NewsArticle],
        filename: str = "news.pdf",
        document_title: str = "",
    ) -> bytes:
        """
        生成 PDF 文件
        
        Args:
            articles: 新闻列表
            filename: PDF 文件名
            
        Returns:
            PDF 二进制内容
        """
        # 创建内存中的 PDF
        pdf_buffer = BytesIO()
        doc = SimpleDocTemplate(pdf_buffer, pagesize=A4)
        
        # 创建样式
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "CustomTitle",
            parent=styles["Heading1"],
            fontName=self.font_name,  # 使用已加载的字体
            fontSize=14,
            textColor="black",
            spaceAfter=6,
            alignment=0,  # 左对齐
        )
        
        content_style = ParagraphStyle(
            "CustomContent",
            parent=styles["Normal"],
            fontName=self.font_name,  # 使用已加载的字体
            fontSize=10,
            textColor="gray",
            spaceAfter=12,
            alignment=0,
        )
        
        body = []
        
        # 仅在需要时显示文档顶部标题（用于集成 PDF）
        if document_title:
            title = Paragraph(self._escape_text(document_title), title_style)
            body.append(title)
            body.append(Spacer(1, 0.3 * inch))
        
        # 添加新闻内容
        for idx, article in enumerate(articles, 1):
            # 新闻标题
            news_title = Paragraph(f"<b>{idx}. {self._escape_text(article.name)}</b>", title_style)
            body.append(news_title)
            
            # 发布时间
            time_text = Paragraph(
                f"<font size=9>发布时间: {self._escape_text(article.time)}</font>",
                content_style,
            )
            body.append(time_text)
            
            # 新闻内容
            content_text = Paragraph(self._escape_text(article.content), content_style)
            body.append(content_text)
            
            # 分隔符
            body.append(Spacer(1, 0.2 * inch))
            
            # 分页（除了最后一篇）
            if idx < len(articles):
                body.append(PageBreak())
        
        # 生成 PDF
        doc.build(body)
        pdf_buffer.seek(0)
        return pdf_buffer.read()

    def _escape_text(self, text: str) -> str:
        if not text:
            return ""
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br/>")
        )


# 全局实例
pdf_generator = PDFGenerator()
