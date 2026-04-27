import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 60000,
})

// ===== 行情 =====
export const getRealtimeQuotes = (page = 1, pageSize = 50, sortBy = 'change_pct', sortOrder = 'desc') =>
  api.get('/market/realtime', { params: { page, page_size: pageSize, sort_by: sortBy, sort_order: sortOrder } })

export const getRealtimeQuote = (tsCode) =>
  api.get(`/market/realtime/${tsCode}`)

export const getFetchStatus = () =>
  api.get('/market/fetch/status')

export const toggleFetch = (enable) =>
  api.post('/market/fetch/toggle', { enable })

// ===== 分析 =====
export const runDropAnalysis = (params) =>
  api.post('/analysis/drop', params)

export const getAnalysisResult = () =>
  api.get('/analysis/drop/result')

export const getStockKline = (tsCode, dateStart, dateEnd) =>
  api.get(`/analysis/stock/${tsCode}/kline`, { params: { date_start: dateStart, date_end: dateEnd } })

// ===== 股票 =====
export const searchStock = (q) =>
  api.get('/stock/search', { params: { q } })

export const getStockDetail = (tsCode) =>
  api.get(`/stock/${tsCode}/info`)

export const updateAllData = () =>
  api.post('/stock/update-all')

export const updateRealtimeData = () =>
  api.post('/stock/update-realtime')

export const fetchKlineData = () =>
  api.post('/stock/fetch-kline')

export const getTaskProgress = () =>
  api.get('/stock/progress')

export const initStocks = () =>
  api.post('/stock/init')

export const updateStockInfo = () =>
  api.post('/stock/update-info')

export const updateMarketCap = () =>
  api.post('/stock/update-cap')

export const fetchDailyData = (tsCodes, days = 250) =>
  api.post('/stock/fetch-daily', { ts_codes: tsCodes, days })

export const getStockStats = () =>
  api.get('/stock/stats')

export default api
