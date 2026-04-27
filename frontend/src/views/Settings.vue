<template>
  <div class="page-container">
    <h1 class="page-title">⚙️ 设置</h1>

    <!-- 数据统计 -->
    <div class="card">
      <div class="section-title">数据概览</div>
      <div class="stats-grid">
        <div class="stat-item">
          <div class="stat-value">{{ stats.total_stocks }}</div>
          <div class="stat-label">股票总数</div>
        </div>
        <div class="stat-item">
          <div class="stat-value">{{ stats.total_realtime }}</div>
          <div class="stat-label">实时行情</div>
        </div>
        <div class="stat-item">
          <div class="stat-value">{{ stats.total_kline_stocks }}</div>
          <div class="stat-label">K线数据</div>
        </div>
        <div class="stat-item">
          <div class="stat-value">{{ formatNumber(stats.total_kline_records) }}</div>
          <div class="stat-label">K线记录</div>
        </div>
      </div>
    </div>

    <!-- 任务进度 -->
    <div v-if="progress.status === 'running'" class="card progress-card">
      <div class="section-title">{{ progress.task }}</div>
      <div class="progress-phase" v-if="progress.phase">
        <span class="phase-badge">{{ progress.phase }}</span>
      </div>
      <div class="progress-header">
        <span class="progress-label">{{ progress.message }}</span>
        <span class="progress-pct">{{ progressPct }}%</span>
      </div>
      <el-progress
        :percentage="progressPct"
        :stroke-width="10"
        :format="() => ''"
        status="success"
      />
      <div class="progress-detail">
        {{ progress.current }} / {{ progress.total }}
      </div>
    </div>

    <!-- 数据管理 -->
    <div class="card">
      <div class="section-title">数据管理</div>

      <div class="setting-item main-action">
        <div>
          <div class="setting-name">🔄 更新全部数据</div>
          <div class="setting-desc">一键获取：全市场实时行情 + 250天K线 + 行业市值</div>
        </div>
        <el-button type="primary" :loading="updatingAll" @click="doUpdateAll" :disabled="progress.status === 'running'" size="large">
          {{ updatingAll ? '更新中...' : '更新' }}
        </el-button>
      </div>

      <div class="divider"></div>

      <div class="setting-item">
        <div>
          <div class="setting-name">仅更新实时行情</div>
          <div class="setting-desc">快速刷新股票列表和当前价格</div>
        </div>
        <el-button size="small" :loading="updatingRealtime" @click="doUpdateRealtime" :disabled="progress.status === 'running'">
          {{ updatingRealtime ? '更新中...' : '更新' }}
        </el-button>
      </div>

      <div class="setting-item">
        <div>
          <div class="setting-name">仅获取K线数据</div>
          <div class="setting-desc">补充抓取250天日K线历史数据</div>
        </div>
        <el-button size="small" :loading="fetchingKline" @click="doFetchKline" :disabled="progress.status === 'running'">
          {{ fetchingKline ? '获取中...' : '获取' }}
        </el-button>
      </div>

      <div class="setting-item">
        <div>
          <div class="setting-name">更新行业/板块信息</div>
          <div class="setting-desc">补充股票的行业和板块分类</div>
        </div>
        <el-button size="small" :loading="updatingInfo" @click="doUpdateInfo" :disabled="progress.status === 'running'">
          {{ updatingInfo ? '更新中...' : '更新' }}
        </el-button>
      </div>
    </div>

    <!-- 实时抓取控制 -->
    <div class="card">
      <div class="section-title">实时行情</div>
      <div class="setting-item">
        <div>
          <div class="setting-name">实时行情抓取</div>
          <div class="setting-desc">
            {{ fetchRunning ? '正在运行中' : '已暂停' }}
            <span v-if="fetchStatus.last_fetch_time" style="display:block;font-size:11px;">
              最后抓取: {{ formatTime(fetchStatus.last_fetch_time) }}
            </span>
            <span v-if="fetchStatus.fetch_count" style="display:block;font-size:11px;">
              累计抓取: {{ fetchStatus.fetch_count }} 次
            </span>
          </div>
        </div>
        <el-switch
          v-model="fetchRunning"
          @change="onToggleFetch"
          active-color="#409eff"
        />
      </div>
    </div>

    <!-- 关于 -->
    <div class="card">
      <div class="section-title">关于</div>
      <div class="about-info">
        <p>A股股票数据分析系统 v2.1</p>
        <p style="margin-top:4px;">数据来源：同花顺问财</p>
        <p style="margin-top:4px;">技术栈：FastAPI + Vue3 + SQLite</p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import {
  updateAllData, updateRealtimeData, fetchKlineData, updateStockInfo,
  getFetchStatus, toggleFetch, getTaskProgress, getStockStats
} from '../api'

const updatingAll = ref(false)
const updatingRealtime = ref(false)
const fetchingKline = ref(false)
const updatingInfo = ref(false)
const fetchRunning = ref(false)
const fetchStatus = ref({})
const stats = ref({
  total_stocks: 0,
  total_realtime: 0,
  total_kline_stocks: 0,
  total_kline_records: 0,
})

// 进度追踪
const progress = ref({ status: 'idle', task: '', total: 0, current: 0, message: '', phase: '' })
let progressTimer = null

const progressPct = computed(() => {
  if (progress.value.total <= 0) return 0
  return Math.round((progress.value.current / progress.value.total) * 100)
})

const pollProgress = () => {
  if (progressTimer) return
  progressTimer = setInterval(async () => {
    try {
      const { data } = await getTaskProgress()
      progress.value = data
      if (data.status !== 'running') {
        clearInterval(progressTimer)
        progressTimer = null
        updatingAll.value = false
        updatingRealtime.value = false
        fetchingKline.value = false
        // 刷新统计
        loadStats()
        if (data.status === 'completed') {
          ElMessage.success(data.message || '任务完成')
        } else if (data.status === 'error') {
          ElMessage.error(data.message || '任务失败')
        }
      }
    } catch (e) {
      // ignore
    }
  }, 2000)
}

const doUpdateAll = async () => {
  updatingAll.value = true
  try {
    await updateAllData()
    ElMessage.info('全量数据更新已启动（实时+K线+行业），请耐心等待...')
    pollProgress()
  } catch (e) {
    ElMessage.error('启动失败：' + (e.message || '未知错误'))
    updatingAll.value = false
  }
}

const doUpdateRealtime = async () => {
  updatingRealtime.value = true
  try {
    await updateRealtimeData()
    ElMessage.info('实时数据更新任务已启动，请等待...')
    pollProgress()
  } catch (e) {
    ElMessage.error('启动失败：' + (e.message || '未知错误'))
    updatingRealtime.value = false
  }
}

const doFetchKline = async () => {
  fetchingKline.value = true
  try {
    await fetchKlineData()
    ElMessage.info('K线数据获取任务已启动，请等待...')
    pollProgress()
  } catch (e) {
    ElMessage.error('启动失败')
    fetchingKline.value = false
  }
}

const doUpdateInfo = async () => {
  updatingInfo.value = true
  try {
    await updateStockInfo()
    ElMessage.success('行业信息更新完成')
  } catch (e) {
    ElMessage.error('更新失败')
  } finally {
    updatingInfo.value = false
  }
}

const loadFetchStatus = async () => {
  try {
    const { data } = await getFetchStatus()
    fetchStatus.value = data
    fetchRunning.value = data.is_running
  } catch (e) {
    // ignore
  }
}

const loadStats = async () => {
  try {
    const { data } = await getStockStats()
    stats.value = data
  } catch (e) {
    // ignore
  }
}

const onToggleFetch = async (val) => {
  try {
    await toggleFetch(val)
    fetchRunning.value = val
    ElMessage.success(val ? '实时抓取已开启' : '实时抓取已暂停')
    loadFetchStatus()
  } catch (e) {
    fetchRunning.value = !val
  }
}

const formatTime = (t) => {
  if (!t) return '--'
  return new Date(t).toLocaleString('zh-CN')
}

const formatNumber = (n) => {
  if (!n) return '0'
  if (n >= 10000) return (n / 10000).toFixed(1) + '万'
  return n.toLocaleString()
}

onMounted(() => {
  loadFetchStatus()
  loadStats()
  // 检查是否有运行中的任务
  getTaskProgress().then(({ data }) => {
    if (data.status === 'running') {
      progress.value = data
      pollProgress()
    }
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

.section-title {
  font-size: 14px;
  font-weight: 600;
  margin-bottom: 12px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--color-border);
}

.stats-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.stat-item {
  text-align: center;
  padding: 8px;
  background: #f5f7fa;
  border-radius: 8px;
}

.stat-value {
  font-size: 22px;
  font-weight: 700;
  color: var(--color-primary);
}

.stat-label {
  font-size: 11px;
  color: var(--color-text-secondary);
  margin-top: 2px;
}

.progress-card {
  margin-bottom: 12px;
}

.progress-phase {
  margin-bottom: 8px;
}

.phase-badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 4px;
  background: #ecf5ff;
  color: #409eff;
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
  flex: 1;
  margin-right: 8px;
}

.progress-pct {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-primary);
  white-space: nowrap;
}

.progress-detail {
  text-align: center;
  font-size: 12px;
  color: var(--color-text-secondary);
  margin-top: 4px;
}

.setting-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 0;
  border-bottom: 1px solid #f5f5f5;
}

.setting-item:last-child {
  border-bottom: none;
}

.setting-item.main-action {
  padding: 14px 0;
}

.setting-name {
  font-size: 14px;
  font-weight: 500;
}

.setting-desc {
  font-size: 12px;
  color: var(--color-text-secondary);
  margin-top: 2px;
}

.divider {
  height: 1px;
  background: #e4e7ed;
  margin: 4px 0;
}

.about-info {
  font-size: 13px;
  color: var(--color-text-secondary);
  line-height: 1.6;
}
</style>
