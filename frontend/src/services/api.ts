import axios from 'axios'

const API_BASE_URL = import.meta.env.VITE_API_URL || '/api'

export interface NewsArticle {
  name: string
  time: string
  content: string
  is_exported?: boolean  // 是否已导出过PDF
}

export interface ParseWebsiteResponse {
  articles: NewsArticle[]
  source: string
  count: number
}

// 解析网站新闻列表
export async function parseWebsite(
  url: string,
  numArticles: number = 5
): Promise<ParseWebsiteResponse> {
  const response = await axios.post(`${API_BASE_URL}/parse/websites`, {
    url,
    num_articles: numArticles,
  })
  return response.data
}

// 解析单篇文章
export async function parseArticle(url: string): Promise<NewsArticle> {
  const response = await axios.post(`${API_BASE_URL}/parse/article`, {
    url,
  })
  return response.data
}

// 导出为集成 PDF（所有文章在一个PDF中）
export async function exportPDF(
  articles: NewsArticle[],
  filename?: string,
  documentTitle?: string
): Promise<Blob> {
  const response = await axios.post(
    `${API_BASE_URL}/export/pdf`,
    {
      articles,
      filename,
      document_title: documentTitle,
    },
    {
      responseType: 'blob',
    }
  )
  return response.data
}

// 分别导出为 PDF（返回 ZIP 压缩包）
export async function exportPDFSeparate(
  articles: NewsArticle[]
): Promise<Blob> {
  const response = await axios.post(
    `${API_BASE_URL}/export/pdf-separate`,
    {
      articles,
    },
    {
      responseType: 'blob',
    }
  )
  return response.data
}

// 健康检查
export async function healthCheck(): Promise<boolean> {
  try {
    const response = await axios.get(`${API_BASE_URL}/health`)
    return response.data.status === 'healthy'
  } catch {
    return false
  }
}
