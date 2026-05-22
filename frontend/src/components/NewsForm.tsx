import { useState } from 'react'
import './NewsForm.css'

const WEBSITE_OPTIONS = [
  { label: '请选择已支持的网站', value: '' },
  { label: 'Yahoo! Japan News', value: 'https://news.yahoo.co.jp/' },
  { label: '读卖新闻', value: 'https://www.yomiuri.co.jp/' },
  { label: '日本经济新闻 (Nikkei)', value: 'https://www.nikkei.com/' },
  { label: '朝日新闻', value: 'https://www.asahi.com/' },
  { label: '每日新闻', value: 'https://mainichi.jp/' },
  { label: '产经新闻', value: 'https://www.sankei.com/' },
  { label: '时事通信社', value: 'https://www.jiji.com/' },
  { label: '日视 NEWS NNN', value: 'https://news.ntv.co.jp/' },
  { label: 'TBS NEWS DIG', value: 'https://newsdig.tbs.co.jp/' },
  { label: 'FNN Prime Online', value: 'https://www.fnn.jp/' },
  { label: 'テレ朝news', value: 'https://news.tv-asahi.co.jp/' },
  { label: 'NHK News Web', value: 'https://news.web.nhk/newsweb' },
  { label: '日经中文网', value: 'https://cn.nikkei.com/' },
  { label: '共同网', value: 'https://china.kyodonews.net/' },
  { label: 'NHK World 中文网', value: 'https://www3.nhk.or.jp/nhkworld/zh/news/' },
  
]

interface NewsFormProps {
  onSubmit: (url: string, mode: 'website' | 'article', numArticles: number) => Promise<void>
  loading: boolean
}

export default function NewsForm({ onSubmit, loading }: NewsFormProps) {
  const [mode, setMode] = useState<'website' | 'article'>('website')
  const [url, setUrl] = useState('')
  const [selectedWebsite, setSelectedWebsite] = useState('')
  const [numArticles, setNumArticles] = useState(5)
  const [error, setError] = useState('')

  const handleModeChange = (nextMode: 'website' | 'article') => {
    setMode(nextMode)
    setError('')
    if (nextMode === 'article') {
      setSelectedWebsite('')
    }
  }

  const handleWebsiteSelect = (value: string) => {
    setSelectedWebsite(value)
    setUrl(value)
    setError('')
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')

    if (!url.trim()) {
      setError('请输入 URL')
      return
    }

    try {
      await onSubmit(url, mode, numArticles)
    } catch (err) {
      if (err instanceof Error) {
        setError(err.message)
      }
    }
  }

  return (
    <form onSubmit={handleSubmit} className="news-form">
      <div className="form-group">
        <label className="form-label">选择模式</label>
        <div className="mode-selector">
          <button
            type="button"
            className={`mode-btn ${mode === 'website' ? 'active' : ''}`}
            onClick={() => handleModeChange('website')}
          >
            网站聚合
          </button>
          <button
            type="button"
            className={`mode-btn ${mode === 'article' ? 'active' : ''}`}
            onClick={() => handleModeChange('article')}
          >
            单篇文章
          </button>
        </div>
      </div>

      {mode === 'website' && (
        <div className="form-group">
          <label className="form-label" htmlFor="website-select">
            已支持网站
          </label>
          <select
            id="website-select"
            value={selectedWebsite}
            onChange={(e) => handleWebsiteSelect(e.target.value)}
            className="form-select"
            disabled={loading}
          >
            {WEBSITE_OPTIONS.map((option) => (
              <option key={option.label} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          {/* <div className="form-hint">可先从下拉列表选择，也可以继续手动修改下方 URL。</div> */}
        </div>
      )}

      <div className="form-group">
        <label className="form-label" htmlFor="url">
          {mode === 'website' ? '网站' : '文章'} URL
        </label>
        <input
          id="url"
          type="text"
          placeholder={
            mode === 'website'
              ? '例如: https://news.yahoo.co.jp'
              : '例如: https://news.yahoo.co.jp/articles/...'
          }
          value={url}
          onChange={(e) => {
            setUrl(e.target.value)
            if (mode === 'website' && e.target.value !== selectedWebsite) {
              setSelectedWebsite('')
            }
          }}
          className="form-input"
          disabled={loading}
        />
      </div>

      {mode === 'website' && (
        <div className="form-group">
          <label className="form-label" htmlFor="articles-count">
            新闻篇数: {numArticles}
          </label>
          <input
            id="articles-count"
            type="range"
            min="1"
            max="10"
            value={numArticles}
            onChange={(e) => setNumArticles(parseInt(e.target.value))}
            className="form-range"
            disabled={loading}
          />
          <div className="range-labels">
            <span>1</span>
            <span>10</span>
          </div>
        </div>
      )}

      {error && <div className="form-error">{error}</div>}

      <button type="submit" className="form-submit" disabled={loading}>
        {loading ? '解析中...' : '开始解析'}
      </button>
    </form>
  )
}
