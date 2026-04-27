<template>
  <div class="page-container">
    <!-- 顶部 -->
    <div class="page-header">
      <h1>A股实时行情</h1>
      <div class="fetch-control">
        <span class="status-dot" :class="fetchRunning ? 'running' : 'stopped'"></span>
        <span class="status-text">{{ fetchRunning ? '实时' : '暂停' }}</span>
        <el-switch
          v-model="fetchRunning"
          size="small"
          @change="onToggleFetch"
          active-color="#409eff"
        />
      </div>
    </div>

    <!-- 搜索框 -->
    <div class="search-bar">
      <el-input
        v-model="searchKeyword"
        placeholder="搜索股票代码或名称"
        size="large"
        clearable
        @input="onSearchInput"
        :prefix-icon="SearchIcon"
      />
    </div>

    <!-- 搜索结果 -->
    <div v-if="searchKeyword && searchResults.length > 0" class="card">
      <div class="list-header">
        <span>搜索结果</span>
        <span class="result-count">{{ searchResults.length }} 只</span>
      </div>
      <div
        v-for="stock in searchResults"
        :key="stock.ts_code"
        class="stock-item"
        @click="$router.push(`/stock/${stock.ts_code}`)"
      >
        <div class="name-col">
          <div class="name">{{ stock.name }}</div>
          <div class="code">{{ stock.ts_code }}</div>
          <div v-if="stock.industry" class="industry">{{ stock.industry }}</div>
        </div>
        <div class="arrow">›</div>
      </div>
    </div>

    <!-- 行情列表（非搜索时显示） -->
    <div v-if="!searchKeyword" class="card">
      <div class="list-header">
        <span>股票</span>
        <div class="sort-controls">
          <span
            :class="{ active: sortBy === 'change_pct' }"
            @click="changeSort('change_pct')"
          >涨跌幅</span>
        </div>
      </div>

      <div v-if="loading" class="loading-container">
        <el-icon class="is-loading" :size="24"><Loading /></el-icon>
      </div>

      <div v-else-if="stocks.length === 0" class="empty-state">
        <div class="icon">📭</div>
        <p>暂无行情数据</p>
        <p style="font-size:12px;margin-top:8px;">请先在设置页更新实时数据</p>
        <el-button type="primary" size="small" @click="$router.push('/settings')" style="margin-top:12px;">
          前往设置
        </el-button>
      </div>

      <div v-else>
        <div
          v-for="stock in stocks"
          :key="stock.ts_code"
          class="stock-item"
          @click="$router.push(`/stock/${stock.ts_code}`)"
        >
          <div class="name-col">
            <div class="name">{{ stock.name }}</div>
            <div class="code">{{ stock.ts_code }}</div>
            <div v-if="stock.industry" class="industry">{{ stock.industry }}</div>
          </div>
          <div class="price-col">
            <div class="price" :class="priceClass(stock.change_pct)">
              {{ formatPrice(stock.price) }}
            </div>
            <div class="change" :class="priceClass(stock.change_pct)">
              {{ formatChange(stock.change_pct) }}
            </div>
          </div>
        </div>
      </div>

      <!-- 分页 -->
      <div v-if="total > pageSize" class="pagination">
        <el-button size="small" :disabled="page <= 1" @click="page--">上一页</el-button>
        <span class="page-info">{{ page }}/{{ totalPages }}</span>
        <el-button size="small" :disabled="page >= totalPages" @click="page++">下一页</el-button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { Loading, Search as SearchIcon } from '@element-plus/icons-vue'
import { getRealtimeQuotes, getFetchStatus, toggleFetch, searchStock } from '../api'

const stocks = ref([])
const loading = ref(false)
const page = ref(1)
const pageSize = ref(50)
const total = ref(0)
const sortBy = ref('change_pct')
const fetchRunning = ref(false)

// 搜索相关
const searchKeyword = ref('')
const searchResults = ref([])
let searchTimer = null

const totalPages = computed(() => Math.ceil(total.value / pageSize.value))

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

const onSearchInput = () => {
  clearTimeout(searchTimer)
  if (!searchKeyword.value.trim()) {
    searchResults.value = []
    return
  }
  searchTimer = setTimeout(async () => {
    try {
      const { data } = await searchStock(searchKeyword.value.trim())
      searchResults.value = data.items || []
    } catch (e) {
      console.error('搜索失败:', e)
    }
  }, 300)
}

const loadData = async () => {
  if (searchKeyword.value) return // 搜索模式不加载行情
  loading.value = true
  try {
    const { data } = await getRealtimeQuotes(page.value, pageSize.value, sortBy.value, 'desc')
    stocks.value = data.items || []
    total.value = data.total || 0
  } catch (e) {
    console.error('加载行情失败:', e)
  } finally {
    loading.value = false
  }
}

const loadFetchStatus = async () => {
  try {
    const { data } = await getFetchStatus()
    fetchRunning.value = data.is_running
  } catch (e) {
    console.error('获取抓取状态失败:', e)
  }
}

const onToggleFetch = async (val) => {
  try {
    await toggleFetch(val)
    fetchRunning.value = val
  } catch (e) {
    fetchRunning.value = !val
  }
}

const changeSort = (field) => {
  sortBy.value = field
  page.value = 1
  loadData()
}

watch(page, loadData)

onMounted(() => {
  loadData()
  loadFetchStatus()
})
</script>

<style scoped>
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.page-header h1 {
  font-size: 20px;
  font-weight: 700;
}

.fetch-control {
  display: flex;
  align-items: center;
  gap: 6px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.status-dot.running {
  background: #67c23a;
  animation: pulse 1.5s infinite;
}

.status-dot.stopped {
  background: #909399;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

.status-text {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.search-bar {
  margin-bottom: 12px;
}

.result-count {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.arrow {
  font-size: 20px;
  color: var(--color-text-secondary);
  margin-left: 8px;
}

.list-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--color-border);
  font-size: 12px;
  color: var(--color-text-secondary);
}

.sort-controls span {
  cursor: pointer;
  padding: 2px 8px;
  border-radius: 4px;
}

.sort-controls span.active {
  color: var(--color-primary);
  font-weight: 600;
}

.pagination {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 12px;
  padding-top: 12px;
}

.page-info {
  font-size: 13px;
  color: var(--color-text-secondary);
}
</style>
