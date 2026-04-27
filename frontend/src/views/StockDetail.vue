<template>
  <div class="page-container">
    <div class="back-btn" @click="$router.back()">‹ 返回</div>

    <div v-if="loading" class="loading-container">
      <el-icon class="is-loading" :size="24"><Loading /></el-icon>
    </div>

    <div v-else-if="detail">
      <!-- 头部信息 -->
      <div class="card stock-header">
        <div class="stock-name">{{ detail.name }}</div>
        <div class="stock-code">{{ detail.ts_code }}</div>
        <div v-if="detail.realtime" class="price-section">
          <span class="current-price" :class="priceClass(detail.realtime.change_pct)">
            {{ formatPrice(detail.realtime.price) }}
          </span>
          <span class="change-text" :class="priceClass(detail.realtime.change_pct)">
            {{ formatChange(detail.realtime.change_pct) }}
          </span>
        </div>
      </div>

      <!-- K线图 -->
      <div class="card">
        <div class="section-title">📈 K线图</div>
        <div v-if="detail.klines && detail.klines.length > 0" ref="klineRef" style="width:100%;height:300px;"></div>
        <div v-else class="no-kline">
          <span>暂无K线数据</span>
        </div>
      </div>

      <!-- 行情详情 -->
      <div v-if="detail.realtime" class="card detail-card">
        <div class="section-title">行情详情</div>
        <div class="detail-grid">
          <div class="detail-item">
            <span class="label">开盘</span>
            <span class="value">{{ formatPrice(detail.realtime.open) }}</span>
          </div>
          <div class="detail-item">
            <span class="label">最高</span>
            <span class="value price-up">{{ formatPrice(detail.realtime.high) }}</span>
          </div>
          <div class="detail-item">
            <span class="label">最低</span>
            <span class="value price-down">{{ formatPrice(detail.realtime.low) }}</span>
          </div>
          <div class="detail-item">
            <span class="label">昨收</span>
            <span class="value">{{ formatPrice(detail.realtime.pre_close) }}</span>
          </div>
          <div class="detail-item">
            <span class="label">成交量</span>
            <span class="value">{{ formatVolume(detail.realtime.volume) }}</span>
          </div>
          <div class="detail-item">
            <span class="label">成交额</span>
            <span class="value">{{ formatAmount(detail.realtime.amount) }}</span>
          </div>
          <div class="detail-item">
            <span class="label">换手率</span>
            <span class="value">{{ detail.realtime.turnover?.toFixed(2) || '--' }}%</span>
          </div>
        </div>
      </div>

      <!-- 基本信息 -->
      <div class="card info-card">
        <div class="section-title">公司信息</div>
        <div class="info-row" v-if="detail.industry">
          <span class="label">行业</span>
          <span class="value">{{ detail.industry }}</span>
        </div>
        <div class="info-row" v-if="detail.eastmoney_industry">
          <span class="label">东财行业</span>
          <span class="value">{{ detail.eastmoney_industry }}</span>
        </div>
        <div class="info-row" v-if="detail.sector">
          <span class="label">板块</span>
          <span class="value">{{ detail.sector }}</span>
        </div>
        <div class="info-row" v-if="detail.total_mv">
          <span class="label">总市值</span>
          <span class="value">{{ formatMV(detail.total_mv) }}</span>
        </div>
        <div class="info-row" v-if="detail.circ_mv">
          <span class="label">流通市值</span>
          <span class="value">{{ formatMV(detail.circ_mv) }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { Loading } from '@element-plus/icons-vue'
import { getStockDetail } from '../api'
import * as echarts from 'echarts'

const route = useRoute()
const detail = ref(null)
const loading = ref(true)
const klineRef = ref(null)

const priceClass = (pct) => {
  if (!pct || pct === 0) return 'price-flat'
  return pct > 0 ? 'price-up' : 'price-down'
}

const formatPrice = (p) => {
  if (!p) return '--'
  return p.toFixed(2)
}

const formatChange = (pct) => {
  if (!pct && pct !== 0) return '--'
  const sign = pct > 0 ? '+' : ''
  return `${sign}${pct.toFixed(2)}%`
}

const formatVolume = (v) => {
  if (!v) return '--'
  if (v >= 10000) return (v / 10000).toFixed(1) + '万手'
  return v.toFixed(0) + '手'
}

const formatAmount = (a) => {
  if (!a) return '--'
  if (a >= 1e8) return (a / 1e8).toFixed(2) + '亿'
  if (a >= 1e4) return (a / 1e4).toFixed(0) + '万'
  return a.toFixed(0)
}

const formatMV = (mv) => {
  if (!mv) return '--'
  if (mv >= 10000) return (mv / 10000).toFixed(2) + '万亿'
  return mv.toFixed(1) + '亿'
}

const renderKline = (klines) => {
  if (!klineRef.value || !klines || klines.length === 0) return

  const chart = echarts.init(klineRef.value)
  const dates = klines.map(k => k.date)
  const ohlc = klines.map(k => [k.open, k.close, k.low, k.high])
  const volumes = klines.map(k => k.volume)

  chart.setOption({
    animation: false,
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross' },
    },
    grid: [
      { left: '12%', right: '5%', top: '5%', height: '55%' },
      { left: '12%', right: '5%', top: '70%', height: '20%' },
    ],
    xAxis: [
      { type: 'category', data: dates, gridIndex: 0, axisLabel: { fontSize: 9, rotate: 30 } },
      { type: 'category', data: dates, gridIndex: 1, axisLabel: { show: false } },
    ],
    yAxis: [
      { scale: true, gridIndex: 0, splitLine: { lineStyle: { type: 'dashed' } } },
      { scale: true, gridIndex: 1, splitNumber: 2 },
    ],
    series: [
      {
        name: 'K线',
        type: 'candlestick',
        data: ohlc,
        xAxisIndex: 0,
        yAxisIndex: 0,
        itemStyle: {
          color: '#f56c6c',
          color0: '#67c23a',
          borderColor: '#f56c6c',
          borderColor0: '#67c23a',
        },
      },
      {
        name: '成交量',
        type: 'bar',
        data: volumes,
        xAxisIndex: 1,
        yAxisIndex: 1,
        itemStyle: {
          color: function(params) {
            const idx = params.dataIndex
            if (idx === 0) return '#909399'
            return klines[idx].close >= klines[idx].open ? '#f56c6c' : '#67c23a'
          }
        },
      },
    ],
    dataZoom: [
      { type: 'inside', xAxisIndex: [0, 1] },
    ],
  })

  window.addEventListener('resize', () => chart.resize())
}

onMounted(async () => {
  const tsCode = route.params.tsCode
  try {
    const { data } = await getStockDetail(tsCode)
    detail.value = data
    
    // 渲染K线图
    if (data.klines && data.klines.length > 0) {
      await nextTick()
      setTimeout(() => renderKline(data.klines), 200)
    }
  } catch (e) {
    console.error('获取详情失败:', e)
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.back-btn {
  font-size: 16px;
  color: var(--color-primary);
  padding: 4px 0 12px;
  cursor: pointer;
}

.stock-header {
  text-align: center;
  padding: 20px 16px;
}

.stock-name {
  font-size: 20px;
  font-weight: 700;
}

.stock-code {
  font-size: 13px;
  color: var(--color-text-secondary);
  margin-top: 2px;
}

.price-section {
  margin-top: 12px;
}

.current-price {
  font-size: 32px;
  font-weight: 700;
}

.change-text {
  font-size: 16px;
  margin-left: 8px;
}

.no-kline {
  text-align: center;
  padding: 30px;
  color: var(--color-text-secondary);
  font-size: 13px;
}

.section-title {
  font-size: 14px;
  font-weight: 600;
  margin-bottom: 8px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--color-border);
}

.detail-grid {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 12px;
}

.detail-item {
  text-align: center;
}

.detail-item .label {
  display: block;
  font-size: 11px;
  color: var(--color-text-secondary);
  margin-bottom: 4px;
}

.detail-item .value {
  font-size: 14px;
  font-weight: 500;
}

.info-row {
  display: flex;
  justify-content: space-between;
  padding: 6px 0;
  font-size: 13px;
}

.info-row .label {
  color: var(--color-text-secondary);
}

.info-row .value {
  color: var(--color-text);
  font-weight: 500;
  text-align: right;
}
</style>
