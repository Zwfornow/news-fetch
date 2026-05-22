"""数据库初始化和管理"""
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Optional
import hashlib
import json

# 数据库文件路径
DB_PATH = Path(os.getenv("NEWS_DB_PATH", Path(__file__).parent.parent / "news_tracker.db"))


class NewsDatabase:
    """新闻数据库管理"""
    
    def __init__(self, db_path: str = str(DB_PATH)):
        self.db_path = db_path
        self.init_db()
    
    def init_db(self):
        """初始化数据库表"""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # 创建已导出PDF的文章表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS exported_articles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    article_hash TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    time TEXT,
                    url TEXT,
                    content_preview TEXT,
                    exported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    pdf_filename TEXT,
                    source TEXT
                )
            ''')
            
            # 创建解析历史表（可选，用于统计）
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS parse_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    website_url TEXT NOT NULL,
                    parser_type TEXT,
                    num_articles INTEGER,
                    success BOOLEAN,
                    parsed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    error_message TEXT
                )
            ''')
            
            conn.commit()
    
    def _get_article_hash(self, title: str, time: str = "") -> str:
        """生成文章的唯一哈希值"""
        content = f"{title}_{time}".encode('utf-8')
        return hashlib.md5(content).hexdigest()
    
    def is_article_exported(self, title: str, time: str = "") -> bool:
        """检查文章是否已导出过PDF"""
        article_hash = self._get_article_hash(title, time)
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                'SELECT id FROM exported_articles WHERE article_hash = ?',
                (article_hash,)
            )
            return cursor.fetchone() is not None
    
    def mark_article_exported(
        self,
        title: str,
        time: str = "",
        url: str = "",
        content_preview: str = "",
        pdf_filename: str = "",
        source: str = ""
    ) -> bool:
        """标记文章为已导出"""
        article_hash = self._get_article_hash(title, time)
        
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO exported_articles 
                    (article_hash, title, time, url, content_preview, pdf_filename, source)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (article_hash, title, time, url, content_preview, pdf_filename, source))
                conn.commit()
                return True
        except sqlite3.IntegrityError:
            # 文章已存在
            return False
        except Exception as e:
            print(f"标记文章导出失败: {e}")
            return False
    
    def get_exported_articles(self, limit: int = 100) -> List[dict]:
        """获取已导出的文章列表"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM exported_articles
                ORDER BY exported_at DESC
                LIMIT ?
            ''', (limit,))
            
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
    
    def get_article_export_count(self) -> int:
        """获取已导出文章的总数"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT COUNT(*) FROM exported_articles')
            return cursor.fetchone()[0]
    
    def log_parse_history(
        self,
        website_url: str,
        parser_type: str,
        num_articles: int,
        success: bool,
        error_message: str = ""
    ):
        """记录解析历史"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO parse_history 
                    (website_url, parser_type, num_articles, success, error_message)
                    VALUES (?, ?, ?, ?, ?)
                ''', (website_url, parser_type, num_articles, success, error_message))
                conn.commit()
        except Exception as e:
            print(f"记录解析历史失败: {e}")
    
    def delete_article_export(self, article_hash: str) -> bool:
        """删除已导出文章记录"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    'DELETE FROM exported_articles WHERE article_hash = ?',
                    (article_hash,)
                )
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            print(f"删除文章导出记录失败: {e}")
            return False


# 全局数据库实例
db = NewsDatabase()
