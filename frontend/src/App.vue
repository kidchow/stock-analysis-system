<template>
  <div class="app-container">
    <router-view />
    <nav class="bottom-nav">
      <router-link
        v-for="item in navItems"
        :key="item.path"
        :to="item.path"
        class="nav-item"
        :class="{ active: $route.path === item.path || (item.path === '/' && $route.path.startsWith('/stock')) }"
      >
        <span class="nav-icon">{{ item.icon }}</span>
        <span>{{ item.label }}</span>
      </router-link>
    </nav>
  </div>
</template>

<script setup>
import { useRoute } from 'vue-router'

const route = useRoute()

const navItems = [
  { path: '/', icon: '📊', label: '行情' },
  { path: '/analysis', icon: '📉', label: '分析' },
  { path: '/settings', icon: '⚙️', label: '设置' },
]
</script>

<style scoped>
.app-container {
  max-width: 768px;
  margin: 0 auto;
}
</style>
