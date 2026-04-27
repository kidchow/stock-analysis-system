import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'Dashboard',
    component: () => import('../views/Dashboard.vue'),
    meta: { title: '实时行情', icon: '📊' }
  },
  {
    path: '/analysis',
    name: 'Analysis',
    component: () => import('../views/DropAnalysis.vue'),
    meta: { title: '回落分析', icon: '📉' }
  },
  {
    path: '/stock/:tsCode',
    name: 'StockDetail',
    component: () => import('../views/StockDetail.vue'),
    meta: { title: '股票详情', icon: '📈' }
  },
  {
    path: '/settings',
    name: 'Settings',
    component: () => import('../views/Settings.vue'),
    meta: { title: '设置', icon: '⚙️' }
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router
