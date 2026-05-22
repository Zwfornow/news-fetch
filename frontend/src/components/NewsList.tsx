import { useState } from 'react'
import { NewsArticle } from '../services/api'
import './NewsList.css'

interface NewsListProps {
  articles: NewsArticle[]
  selectedArticles: Set<number>
  onSelectionChange: (selectedIndices: Set<number>) => void
  source: string
}

export default function NewsList({
  articles,
  selectedArticles,
  onSelectionChange,
  source,
}: NewsListProps) {
  const [expandedIndex, setExpandedIndex] = useState<number | null>(null)
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null)

  const handleCheckboxChange = (index: number) => {
    const newSelected = new Set(selectedArticles)
    if (newSelected.has(index)) {
      newSelected.delete(index)
    } else {
      newSelected.add(index)
    }
    onSelectionChange(newSelected)
  }

  const handleSelectAll = () => {
    if (selectedArticles.size === articles.length) {
      onSelectionChange(new Set())
    } else {
      const all = new Set(Array.from({ length: articles.length }, (_, i) => i))
      onSelectionChange(all)
    }
  }

  const handleCopyContent = (article: NewsArticle, index: number) => {
    const textToCopy = `${article.name}\n${article.time}\n\n${article.content}`
    navigator.clipboard.writeText(textToCopy).then(() => {
      setCopiedIndex(index)
      setTimeout(() => setCopiedIndex(null), 2000)
    })
  }

  return (
    <div className="news-list-container">
      <div className="list-header">
        <h2 className="list-title">
          {source} - 共 {articles.length} 篇新闻
        </h2>
        <button className="select-all-btn" onClick={handleSelectAll}>
          {selectedArticles.size === articles.length ? '取消全选' : '全选'}
        </button>
      </div>

      <div className="news-list">
        {articles.map((article, index) => (
          <div
            key={index}
            className={`news-item ${selectedArticles.has(index) ? 'selected' : ''}`}
          >
            <div className="news-item-header">
              <input
                type="checkbox"
                checked={selectedArticles.has(index)}
                onChange={() => handleCheckboxChange(index)}
                className="news-checkbox"
              />
              <div className="news-info">
                <div className="news-title-row">
                  <h3 className="news-title">{article.name}</h3>
                  {article.is_exported && (
                    <span className="exported-badge">已下载</span>
                  )}
                </div>
                <div className="news-meta">
                  <span className="news-time">📅 {article.time}</span>
                </div>
              </div>
              <button
                className="expand-btn"
                onClick={() =>
                  setExpandedIndex(expandedIndex === index ? null : index)
                }
              >
                {expandedIndex === index ? '收起' : '展开'}
              </button>
            </div>

            {expandedIndex === index && (
              <div className="news-content">
                <button
                  className={`copy-btn floating ${copiedIndex === index ? 'copied' : ''}`}
                  onClick={() => handleCopyContent(article, index)}
                  title={copiedIndex === index ? '已复制' : '复制文章内容'}
                  aria-label={copiedIndex === index ? '已复制' : '复制文章内容'}
                >
                  {copiedIndex === index ? '✓' : '📋'}
                </button>
                <div className="news-content-body">
                  <p className="content-title">{article.name}</p>
                  <div className="content-time">{article.time}</div>
                  <p className="content-text">{article.content}</p>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      {articles.length === 0 && (
        <div className="empty-state">
          <p>📭 暂无新闻，请先解析新闻源</p>
        </div>
      )}
    </div>
  )
}
