import { NewsArticle, exportPDF, exportPDFSeparate } from '../services/api'
import './PDFExport.css'

interface PDFExportProps {
  articles: NewsArticle[]
  selectedArticles: Set<number>
  onDownload: (selectedArticles: NewsArticle[], type: 'combined' | 'separate') => Promise<void>
  loading: boolean
  mode: 'website' | 'article'
}

export default function PDFExport({
  articles,
  selectedArticles,
  onDownload,
  loading,
  mode,
}: PDFExportProps) {
  const selectedList = Array.from(selectedArticles)
    .map((index) => articles[index])
    .filter(Boolean)

  const handleDownloadCombined = async () => {
    if (selectedList.length === 0) {
      alert('请先选择至少一篇新闻')
      return
    }
    await onDownload(selectedList, 'combined')
  }

  const handleDownloadSeparate = async () => {
    if (selectedList.length === 0) {
      alert('请先选择至少一篇新闻')
      return
    }
    await onDownload(selectedList, 'separate')
  }

  return (
    <div className="pdf-export">
      <div className="export-info">
        <span className="info-text">
          已选择 <strong>{selectedList.length}</strong> 篇新闻
        </span>
        {selectedList.length > 0 && (
          <span className="first-title">
            首篇: <em>{selectedList[0].name}</em>
          </span>
        )}
      </div>
      
      {mode === 'website' ? (
        // 网站聚合模式：两个按钮
        <div className="button-group">
          <button
            className="download-btn"
            onClick={handleDownloadSeparate}
            disabled={selectedList.length === 0 || loading}
            title="分别生成各个新闻的PDF文件，打包为ZIP下载"
          >
            {loading ? '生成中...' : '📦 分别 PDF'}
          </button>
          <button
            className="download-btn"
            onClick={handleDownloadCombined}
            disabled={selectedList.length === 0 || loading}
            title="将已选择的新闻集成为一个PDF文件，每个新闻之间有空行"
          >
            {loading ? '生成中...' : '📑 集成 PDF'}
          </button>

        </div>
      ) : (
        // 单篇文章模式：一个按钮
        <button
          className="download-btn"
          onClick={handleDownloadCombined}
          disabled={selectedList.length === 0 || loading}
        >
          {loading ? '生成中...' : '📥 下载 PDF'}
        </button>
      )}
    </div>
  )
}
