<template>
  <div class="dashboard page-shell">

    <!-- 欢迎区域 -->
    <header class="welcome-section">
      <h1 class="welcome-title">仪表盘</h1>
    </header>

    <!-- 统计卡片 -->
    <div class="stats-grid">
      <!-- 电影卡片 -->
      <div
        class="stat-card"
        @click="$router.push('/movies')"
      >
        <div class="stat-content">
          <div class="stat-value">{{ stats.totalMovies }}</div>
          <div class="stat-label">电影</div>
          <div class="stat-sublabel">
            <span class="highlight-cyan">{{ stats.moviesWithSubtitle }}</span> 有字幕 /
            <span class="highlight-muted">{{ stats.moviesWithoutSubtitle }}</span> 缺字幕
          </div>
        </div>
      </div>

      <!-- 电视剧卡片 -->
      <div
        class="stat-card"
        @click="$router.push('/tvshows')"
      >
        <div class="stat-content">
          <div class="stat-value">{{ stats.totalTVShows }}</div>
          <div class="stat-label">电视剧</div>
          <div class="stat-sublabel">
            <span class="highlight-magenta">{{ stats.totalEpisodes }}</span> 集 /
            <span class="highlight-cyan">{{ stats.episodesWithSubtitle }}</span> 有字幕
          </div>
        </div>
      </div>

      <!-- 动漫卡片 -->
      <div
        class="stat-card"
        @click="$router.push('/anime')"
      >
        <div class="stat-content">
          <div class="stat-value">{{ stats.totalAnime }}</div>
          <div class="stat-label">动漫</div>
          <div class="stat-sublabel">
            <span class="highlight-cyan">{{ stats.animeWithSubtitle }}</span> 有字幕 /
            <span class="highlight-muted">{{ stats.animeWithoutSubtitle }}</span> 缺字幕
          </div>
        </div>
      </div>

      <!-- 总览卡片 -->
      <div
        class="stat-card total-card"
      >
        <div class="stat-content">
          <div class="stat-value-row">
            <div class="stat-mini">
              <span class="mini-value cyan">{{ stats.totalWithSubtitle }}</span>
              <span class="mini-label">已有字幕</span>
            </div>
            <div class="stat-divider"></div>
            <div class="stat-mini">
              <span class="mini-value magenta">{{ stats.totalWithoutSubtitle }}</span>
              <span class="mini-label">缺少字幕</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 快捷操作 -->
    <div class="quick-actions">
      <h2 class="section-title">快捷操作</h2>
      <div class="actions-grid">
        <button class="action-card" @click="handleScan()">
          <span class="action-text">扫描库</span>
        </button>

        <button class="action-card" @click="$router.push('/batch-upload')">
          <span class="action-text">批量上传</span>
        </button>

        <button class="action-card" @click="$router.push('/settings')">
          <span class="action-text">设置</span>
        </button>
      </div>
    </div>

    <!-- 最近活动 -->
    <div class="recent-activity">
      <h2 class="section-title">最近活动</h2>
      <div class="activity-list" v-loading="loadingActivities">
        <div v-if="!loadingActivities && activities.length === 0" class="empty-state">
          <div class="empty-illustration">
            <el-icon class="empty-icon"><Clock /></el-icon>
          </div>
          <p>暂无活动记录</p>
          <span class="empty-hint">开始扫描或下载字幕后,这里将显示活动日志</span>
        </div>
        <TransitionGroup name="activity" tag="div" class="activity-inner" v-else>
          <div
            v-for="(activity, index) in activities"
            :key="activity.id"
            class="activity-item"
          >
            <div class="activity-timeline">
              <div class="timeline-dot" :class="activity.type"></div>
              <div class="timeline-line" v-if="index < activities.length - 1"></div>
            </div>
            <div class="activity-icon" :class="activity.type">
              <el-icon>
                <component :is="getActivityIcon(activity.type)" />
              </el-icon>
            </div>
            <div class="activity-content">
              <div class="activity-title">{{ activity.title }}</div>
              <div class="activity-meta">
                <span class="activity-time">{{ formatTime(activity.time) }}</span>
                <span class="activity-time-absolute">{{ formatAbsoluteTime(activity.time) }}</span>
                <span class="activity-source" v-if="activity.source">{{ activity.source }}</span>
              </div>
            </div>
            <el-tag :type="getActivityTagType(activity.status)" size="small" effect="dark" class="activity-tag">
              {{ getStatusText(activity.status) }}
            </el-tag>
          </div>
        </TransitionGroup>
      </div>
    </div>

    <ScanVisualization
      v-model:visible="scanVisualizationVisible"
      title="媒体库扫描进度"
      :status="store.scanStatus"
    />
  </div>
</template>

<script setup>
import { ElIcon, ElTag, ElLoadingDirective as vLoading } from 'element-plus'
import 'element-plus/es/components/icon/style/css'
import 'element-plus/es/components/loading/style/css'
import 'element-plus/es/components/tag/style/css'

import { ref, onMounted, computed } from 'vue'
import { useSubtitleStore } from '../stores/subtitle'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Film, Check, Warning, Loading, Refresh, Upload, Download, Setting, InfoFilled,
  VideoCamera, ArrowRight, Grid, Clock
} from '@element-plus/icons-vue'
import dayjs from 'dayjs'
import relativeTime from 'dayjs/plugin/relativeTime'
import 'dayjs/locale/zh-cn'
import { useScan } from '../composables/useScan'
import api from '../utils/api'
import ScanVisualization from '../components/ScanVisualization.vue'

dayjs.extend(relativeTime)
dayjs.locale('zh-cn')

const store = useSubtitleStore()

// State
const rawStats = ref({
  totalMovies: 0,
  moviesWithSubtitle: 0,
  moviesWithoutSubtitle: 0,
  totalTVShows: 0,
  totalEpisodes: 0,
  episodesWithSubtitle: 0,
  episodesWithoutSubtitle: 0,
  totalAnime: 0,
  animeWithSubtitle: 0,
  animeWithoutSubtitle: 0,
  recentDownloads: 0,
  pendingTasks: 0
})

const activities = ref([])
const loadingActivities = ref(false)
// Computed
const stats = computed(() => {
  const totalWithSubtitle = rawStats.value.moviesWithSubtitle + rawStats.value.episodesWithSubtitle + rawStats.value.animeWithSubtitle
  const totalWithoutSubtitle = rawStats.value.moviesWithoutSubtitle + rawStats.value.episodesWithoutSubtitle + rawStats.value.animeWithoutSubtitle

  return {
    ...rawStats.value,
    totalWithSubtitle,
    totalWithoutSubtitle
  }
})

// Fetch data
onMounted(async () => {
  try {
    // Fetch stats
    const data = await store.fetchStats()
    rawStats.value = data

    // Fetch recent activities
    await fetchActivities()
  } catch (error) {
    ElMessage.error('获取统计信息失败')
  }
})

const { scanVisualizationVisible, handleScan } = useScan(async () => {
  const data = await store.fetchStats()
  rawStats.value = data
  await fetchActivities()
})

async function fetchActivities() {
  loadingActivities.value = true
  try {
    const response = await api.get('/recent-activity', {
      params: { limit: 10 }
    })
    const activityItems = Array.isArray(response.data)
      ? response.data
      : Array.isArray(response.data?.activities)
        ? response.data.activities
        : []

    activities.value = activityItems
      .filter(activity => activity && (activity.id || activity.title || activity.time))
      .map((activity, index) => ({
        id: activity.id || `activity-${index}-${activity.time || Date.now()}`,
        type: activity.type || 'process',
        title: activity.title || '未命名活动',
        status: activity.status || 'processing',
        time: activity.time || new Date().toISOString(),
        source: activity.source || ''
      }))
  } catch (error) {
    console.error('获取活动记录失败:', error)
    // 静默失败,使用空数组
    activities.value = []
  } finally {
    loadingActivities.value = false
  }
}

function formatTime(time) {
  return dayjs(time).fromNow()
}

function formatAbsoluteTime(time) {
  return dayjs(time).format('YYYY-MM-DD HH:mm:ss')
}

function getActivityIcon(type) {
  const icons = {
    scan: Refresh,
    download: Download,
    upload: Upload,
    process: Loading
  }
  return icons[type] || InfoFilled
}

function getActivityTagType(status) {
  const types = {
    success: 'success',
    failed: 'danger',
    processing: 'warning',
    completed: 'success'
  }
  return types[status] || 'info'
}

function getStatusText(status) {
  const texts = {
    success: '成功',
    failed: '失败',
    processing: '处理中',
    completed: '完成'
  }
  return texts[status] || status
}
</script>
