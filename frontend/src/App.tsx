import { useState } from 'react'
import NewsForm from './components/NewsForm'
import NewsList from './components/NewsList'
import PDFExport from './components/PDFExport'
import { NewsArticle, parseWebsite, parseArticle, exportPDF, exportPDFSeparate } from './services/api'
import './App.css'

function App() {
  const [articles, setArticles] = useState<NewsArticle[]>([])
  const [selectedArticles, setSelectedArticles] = useState<Set<number>>(new Set())
  const [source, setSource] = useState('')
  const [loading, setLoading] = useState(false)
  const [mode, setMode] = useState<'website' | 'article'>('website')
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null)

  const handleFormSubmit = async (
    url: string,
    formMode: 'website' | 'article',
    numArticles: number
  ) => {
    setLoading(true)
    setMessage(null)
    setMode(formMode)

    try {
      if (formMode === 'website') {
        const response = await parseWebsite(url, numArticles)
        setArticles(response.articles)
        setSource(response.source)
        setSelectedArticles(new Set())
        setMessage({ type: 'success', text: `成功获取 ${response.count} 篇新闻` })
      } else {
        const article = await parseArticle(url)
        setArticles([article])
        setSource('单篇文章')
        setSelectedArticles(new Set([0]))
        setMessage({
          type: 'success',
          text: article.is_exported ? '成功解析文章，该文章已下载过 PDF' : '成功解析文章',
        })
      }
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : '解析失败'
      setMessage({ type: 'error', text: errorMessage })
      setArticles([])
      setSelectedArticles(new Set())
    } finally {
      setLoading(false)
    }
  }

  const handlePDFDownload = async (
    selectedArticleList: NewsArticle[],
    type: 'combined' | 'separate'
  ) => {
    setLoading(true)

    try {
      let blob: Blob
      let filename: string

      if (type === 'separate') {
        // 分别导出，返回 ZIP 文件
        blob = await exportPDFSeparate(selectedArticleList)
        filename = 'news_separate.zip'
      } else {
        // 集成导出，返回单个 PDF 文件
        const baseFilename = mode === 'website' ? source || 'news' : selectedArticleList[0].name
        const documentTitle = mode === 'website' ? source : undefined
        blob = await exportPDF(selectedArticleList, baseFilename, documentTitle)
        filename = baseFilename + '.pdf'
      }

      // 创建下载链接
      const url = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      window.URL.revokeObjectURL(url)

      setMessage({ type: 'success', text: 'PDF 下载成功！' })
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : 'PDF 下载失败'
      setMessage({ type: 'error', text: errorMessage })
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="app">
      <header className="app-header">
        <div className="header-content">
          <h1 className="app-title">📰 新闻提取器 (News Extractor-Jp)</h1>
          <p className="app-subtitle">轻松聚合和下载日文新闻内容</p>
        </div>
      </header>

      <main className="app-main">
        {message && (
          <div className={`message message-${message.type}`}>
            <span>{message.text}</span>
            <button
              className="message-close"
              onClick={() => setMessage(null)}
            >
              ✕
            </button>
          </div>
        )}

        <NewsForm onSubmit={handleFormSubmit} loading={loading} />

        {articles.length > 0 && (
          <>
            <NewsList
              articles={articles}
              selectedArticles={selectedArticles}
              onSelectionChange={setSelectedArticles}
              source={source}
            />

            <PDFExport
              articles={articles}
              selectedArticles={selectedArticles}
              onDownload={handlePDFDownload}
              loading={loading}
              mode={mode}
            />
          </>
        )}
      </main>

    </div>
  )
}

export default App
