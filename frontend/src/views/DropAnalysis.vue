<template>
  <div class="page-container">
    <h1 class="page-title">📉 高点回落分析</h1>

    <!-- 参数设置 -->
    <div class="card params-card">
      <div class="param-row">
        <span class="param-label">日期区间</span>
        <div class="param-inputs">
          <input type="date" v-model="dateStart" class="date-input" />
          <span class="date-sep">~</span>
          <input type="date" v-model="dateEnd" class="date-input" />
        </div>
      </div>
      <div class="param-row">
        <span class="param-label">跌幅区间</span>
        <div class="param-inputs">
          <input type="number" v-model.number="dropMin" class="num-input" placeholder="最小" />
          <span class="date-sep">~</span>
          <input type="number" v-model.number="dropMax" class="num-input" placeholder="最大" />
          <span class="unit">%</span>
        </div>
      </div>
      <div class="param-row">
        <span class="param-label">最小市值</span>
        <div class="param-inputs">
          <input type="number" v-model.number="minMarketCap" class="num-input" placeholder="0=不限" />
          <span class="unit">亿</span>
        </div>
      </div>
      <el-button
        type="primary"
        :disabled="analyzing"
        @click="runAnalysis"
        style="width:100%;margin-top:12px;"
        size="large"
      >
        {{ analyzing ? '分析中...' : '开始分析' }}
      </el-button>
    </div>

    <!-- 进度条 -->
    <div v-if="analyzing" class="card progress-card">
      <div class="progress-header">
        <span class="progress-label">{{ progressMessage }}</span>
        <span class="progress-pct">{{ progressPct }}%</span>
      </div>
      <el-progress
        :percentage="progressPct"
        :stroke-width="10"
        :format="() => ''"
        status="success"
      />
    </div>

    <!-- 分析完成提示（0结果） -->
    <div v-if="analysisDone && result && result.items.length === 0" class="card tip-card">
      <div class="tip-icon">🎯</div>
      <div class="tip-text">
        <p>该区间内没有满足跌幅 {{ dropRangeText }} 的股票</p>
        <p style="font-size:12px;margin-top:4px;color:var(--color-text-secondary);">
          试试调整跌幅区间或日期范围
        </p>
      </div>
    </div>

    <!-- 未分析提示 -->
    <div v-if="!analyzing && !result" class="card tip-card">
      <div class="tip-icon">💡</div>
      <div class="tip-text">
        <p>设置参数后点击"开始分析"</p>
        <p style="font-size:12px;margin-top:4px;color:var(--color-text-secondary);">
          需要先在「设置」页更新实时数据
        </p>
      </div>
    </div>

    <!-- 分析结果 -->
    <div v-if="result && result.items.length > 0">
      <div class="result-summary">
        找到 <strong>{{ result.total }}</strong> 只股票从高点回落 {{ dropRangeText }}
      </div>

      <div
        v-for="item in result.items"
        :key="item.ts_code"
        class="analysis-card"
        @click="showDetail(item)"
      >
        <div class="header">
          <div>
            <span class="name">{{ item.name }}</span>
            <span class="code">{{ item.ts_code }}</span>
          </div>
          <span class="drop-badge" :class="dropBadgeClass(item.drop_pct)">
            {{ item.drop_pct.toFixed(1) }}%
          </span>
        </div>
        <div v-if="item.industry || item.sector" class="tag-row">
          <span v-if="item.sector" class="tag">{{ item.sector }}</span>
          <span v-if="item.industry" class="tag industry">{{ item.industry }}</span>
        </div>
        <div class="info-row">
          <span><span class="label">最高</span> {{ item.high_price.toFixed(2) }}元 ({{ item.high_date }})</span>
        </div>
        <div class="info-row">
          <span><span class="label">当前</span> {{ item.current_price.toFixed(2) }}元</span>
          <span v-if="item.total_mv"><span class="label">市值</span>{{ formatMV(item.total_mv) }}</span>
        </div>
        <div v-if="item.all_high_points && item.all_high_points.length > 1" class="high-points">
          <span class="label">高点：</span>
          <span v-for="(hp, idx) in item.all_high_points.slice(0, 3)" :key="idx" class="hp-tag">
            {{ hp.date.slice(5) }} {{ hp.price.toFixed(2) }}
          </span>
        </div>
      </div>
    </div>

    <!-- K线图弹窗 -->
    <el-dialog
      v-model="showKline"
      :title="selectedStock?.name + ' K线图'"
      width="95%"
      :fullscreen="isMobile"
      destroy-on-close
    >
      <div v-if="klineLoading" class="loading-container">
        <el-icon class="is-loading" :size="24"><Loading /></el-icon>
        <span style="margin-left:8px;">加载K线数据中...</span>
      </div>
      <div v-else-if="klineData && klineData.klines && klineData.klines.length > 0" ref="klineRef" style="width:100%;height:400px;"></div>
      <div v-else class="empty-state" style="padding:40px;">
        <div class="icon">📉</div>
        <p>暂无K线数据</p>
        <p style="font-size:12px;margin-top:4px;">请先在设置页获取K线数据</p>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, computed } from 'vue'

// 跌幅区间文字描述
const dropRangeText = computed(() => {
  const min = result.value?.drop_min || dropMin.value
  const max = result.value?.drop_max || dropMax.value
  if (max > 0) return `${min}%~${max}%`
  return `≥${min}%`
})
import { Loading } from '@element-plus/icons-vue'
import { runDropAnalysis, getAnalysisResult, getStockKline, getTaskProgress } from '../api'
import * as echarts from 'echarts'

const dateStart = ref('')
const dateEnd = ref('')
const dropMin = ref(28)
const dropMax = ref(38)  // 默认38%，0表示不限
const minMarketCap = ref(0)
const analyzing = ref(false)
const analysisDone = ref(false)
const result = ref(null)
const showKline = ref(false)
const selectedStock = ref(null)
const klineRef = ref(null)
const klineData = ref(null)
const klineLoading = ref(false)
const isMobile = ref(window.innerWidth < 768)

// 进度追踪
const progressPct = ref(0)
const progressMessage = ref('')
let progressTimer = null

// 默认半年
const setDefaultDates = () => {
  const end = new Date()
  const start = new Date()
  start.setMonth(start.getMonth() - 6)
  dateEnd.value = end.toISOString().slice(0, 10)
  dateStart.value = start.toISOString().slice(0, 10)
}

const pollProgress = () => {
  if (progressTimer) clearInterval(progressTimer)
  
  progressTimer = setInterval(async () => {
    try {
      const { data } = await getTaskProgress()
      if (data.status === 'running') {
        analyzing.value = true
        progressMessage.value = data.message || '分析中...'
        if (data.total > 0) {
          progressPct.value = Math.round((data.current / data.total) * 100)
        }
      } else if (data.status === 'completed') {
        analyzing.value = false
        analysisDone.value = true
        progressPct.value = 100
        progressMessage.value = data.message || '完成'
        clearInterval(progressTimer)
        progressTimer = null
        // 加载结果
        loadLastResult()
      } else if (data.status === 'error') {
        analyzing.value = false
        analysisDone.value = true
        progressMessage.value = data.message || '失败'
        clearInterval(progressTimer)
        progressTimer = null
      }
    } catch (e) {
      // ignore
    }
  }, 2000)
}

const runAnalysis = async () => {
  analyzing.value = true
  analysisDone.value = false
  result.value = null
  progressPct.value = 0
  progressMessage.value = '正在启动分析...'
  
  try {
    const resp = await runDropAnalysis({
      date_start: dateStart.value,
      date_end: dateEnd.value,
      drop_min: dropMin.value,
      drop_max: dropMax.value,
      min_market_cap: minMarketCap.value,
    })
    // 启动进度轮询
    pollProgress()
  } catch (e) {
    console.error('启动分析失败:', e)
    analyzing.value = false
  }
}

const loadLastResult = async () => {
  try {
    const { data } = await getAnalysisResult()
    // 无论 total 是否为 0，都设置结果（前端根据 items.length 显示不同提示）
    if (data) {
      result.value = data
    }
  } catch (e) {
    console.error('加载分析结果失败:', e)
  }
}

const dropBadgeClass = (pct) => {
  const abs = Math.abs(pct)
  if (abs >= 50) return 'drop-extreme'
  if (abs >= 40) return 'drop-severe'
  if (abs >= 30) return 'drop-medium'
  return 'drop-mild'
}

const formatMV = (mv) => {
  if (!mv) return ''
  if (mv >= 10000) return (mv / 10000).toFixed(1) + '万亿'
  return mv.toFixed(0) + '亿'
}

const showDetail = async (item) => {
  selectedStock.value = item
  showKline.value = true
  klineLoading.value = true
  klineData.value = null

  // 等弹窗渲染后画图
  setTimeout(async () => {
    try {
      const { data } = await getStockKline(item.ts_code, dateStart.value, dateEnd.value)
      klineData.value = data
      klineLoading.value = false
      
      if (data && data.klines && data.klines.length > 0) {
        setTimeout(() => renderKline(data), 100)
      }
    } catch (e) {
      console.error('获取K线失败:', e)
      klineLoading.value = false
    }
  }, 300)
}

const renderKline = (data) => {
  if (!klineRef.value) return
  const chart = echarts.init(klineRef.value)

  const klines = data.klines || []
  const highPoints = data.high_points || []

  const dates = klines.map(k => k.date)
  const ohlc = klines.map(k => [k.open, k.close, k.low, k.high])
  const volumes = klines.map(k => k.volume)

  // 高点标记
  const markPoints = highPoints.map(hp => ({
    name: `${hp.date} ${hp.price.toFixed(2)}`,
    coord: [hp.date, hp.price],
    symbol: 'pin',
    symbolSize: 30,
    itemStyle: { color: '#f56c6c' },
    label: { show: false },
  }))

  chart.setOption({
    animation: false,
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross' },
    },
    grid: [
      { left: '10%', right: '5%', top: '5%', height: '60%' },
      { left: '10%', right: '5%', top: '72%', height: '18%' },
    ],
    xAxis: [
      { type: 'category', data: dates, gridIndex: 0, axisLabel: { fontSize: 10 } },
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
          color: '#f56c6c',        // 涨 - 红色
          color0: '#67c23a',       // 跌 - 绿色
          borderColor: '#f56c6c',
          borderColor0: '#67c23a',
        },
        markPoint: {
          data: markPoints,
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
      { type: 'inside', xAxisIndex: [0, 1], start: 50 },
    ],
  })

  // 响应式
  window.addEventListener('resize', () => chart.resize())
}

onMounted(() => {
  setDefaultDates()
  // 检查是否有正在运行的任务
  getTaskProgress().then(({ data }) => {
    if (data.status === 'running') {
      analyzing.value = true
      pollProgress()
    } else {
      // 加载上次结果
      loadLastResult()
    }
  }).catch(() => {
    // 忽略
  })
})

onUnmounted(() => {
  if (progressTimer) {
    clearInterval(progressTimer)
  }
})
</script>

<style scoped>
.page-title {
  font-size: 20px;
  font-weight: 700;
  margin-bottom: 12px;
}

.params-card {
  margin-bottom: 16px;
}

.param-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6px 0;
}

.param-label {
  font-size: 14px;
  color: var(--color-text);
  white-space: nowrap;
  min-width: 70px;
}

.param-inputs {
  display: flex;
  align-items: center;
  gap: 4px;
}

.date-input {
  padding: 6px 8px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  font-size: 13px;
  width: 120px;
}

.num-input {
  padding: 6px 8px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  font-size: 14px;
  width: 70px;
  text-align: center;
}

.unit {
  font-size: 13px;
  color: var(--color-text-secondary);
}

.progress-card {
  margin-bottom: 16px;
}

.progress-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.progress-label {
  font-size: 13px;
  color: var(--color-text);
}

.progress-pct {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-primary);
}

.tip-card {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}

.tip-icon {
  font-size: 32px;
}

.tip-text p {
  margin: 0;
  font-size: 14px;
}

.result-summary {
  font-size: 14px;
  color: var(--color-text-secondary);
  margin-bottom: 12px;
  padding: 0 4px;
}

.result-summary strong {
  color: var(--color-primary);
  font-size: 18px;
}

.tag-row {
  display: flex;
  gap: 4px;
  margin-top: 4px;
  flex-wrap: wrap;
}

.tag {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 4px;
  background: #ecf5ff;
  color: #409eff;
}

.tag.industry {
  background: #f0f9eb;
  color: #67c23a;
}

.high-points {
  margin-top: 6px;
  font-size: 11px;
  color: var(--color-text-secondary);
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  align-items: center;
}

.hp-tag {
  background: #fef0f0;
  color: #f56c6c;
  padding: 1px 5px;
  border-radius: 3px;
  font-size: 10px;
}
</style>
