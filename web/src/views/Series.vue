<template>
  <div
    class="page-shell"
  >

    <!-- 页面标题 -->
    <header class="page-header">
      <h1 class="page-title">{{ library }}</h1>
    </header>

    <!-- 工具栏 -->
    <div class="toolbar">
      <div class="search-box">
        <el-input
          v-model="searchQuery"
          :placeholder="`搜索${library}...`"
          :prefix-icon="Search"
          clearable
        />
      </div>
      <div class="filter-group">
        <el-select v-model="filterStatus" placeholder="筛选状态" clearable class="infuse-select">
          <el-option label="全部" value="" />
          <el-option label="有字幕" value="with" />
          <el-option label="无字幕" value="without" />
        </el-select>
        <el-button type="primary" @click="handleBatchUpload">
          <el-icon><Upload /></el-icon>
          批量上传字幕
        </el-button>
        <el-button class="infuse-btn-default scan-btn" @click="handleScan">
          <el-icon><Refresh /></el-icon>
          扫描
        </el-button>
      </div>
    </div>

    <!-- 剧集列表 -->
    <div class="shows-grid">
      <div
        v-for="show in filteredShows"
        :key="show.id"
        class="show-card"
        @click="handleShowClick(show)"
      >
        <div class="media-controls">
          <div>
            <div class="show-actions">
              <button
                v-if="show.subtitleStats.missing > 0"
                class="action-btn primary"
                @click.stop="handleShowClick(show)"
              >
                <el-icon><Search /></el-icon>
                搜索字幕
              </button>
              <button
                v-else
                class="action-btn secondary"
                @click.stop="handleShowClick(show)"
              >
                <el-icon><Check /></el-icon>
                管理字幕
              </button>
            </div>
          </div>
          <div class="subtitle-badge" :class="{ has: show.subtitleStats.missing === 0 }">
            {{ show.subtitleStats.missing === 0 ? '字幕齐全' : '缺 ' + show.subtitleStats.missing + ' 集' }}
          </div>
        </div>
        <div class="show-info">
          <h3 class="show-title">{{ show.name }}</h3>
          <div class="show-meta">
            <span v-if="show.year" class="meta-item">{{ show.year }}</span>
            <span class="meta-item">{{ show.seasonCount }} 季</span>
            <span class="meta-item">{{ show.episodeCount }} 集</span>
          </div>
          <div class="show-stats-bar">
            <span class="stats-text">{{ show.subtitleStats.has }}/{{ show.episodeCount }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 剧集详情对话框 -->
    <el-dialog
      v-model="showDetailVisible"
      :title="currentShow?.name"
      width="900px"
      destroy-on-close
    >
      <div v-if="currentShow" class="show-detail">
        <div class="detail-header">
          <div class="detail-info">
            <h2>{{ currentShow.name }}</h2>
            <div class="detail-meta">
              <span v-if="currentShow.year">{{ currentShow.year }}</span>
              <span>{{ currentShow.seasonCount }} 季</span>
              <span>{{ currentShow.episodeCount }} 集</span>
            </div>
            <div class="detail-stats">
              <button
                type="button"
                class="stat-box all"
                :class="{ active: !filterStatus }"
                @click="filterStatus = ''"
              >
                <span class="stat-number">{{ currentShow.episodeCount }}</span>
                <span class="stat-label">全部</span>
              </button>
              <button
                type="button"
                class="stat-box has"
                :class="{ active: filterStatus === 'with' }"
                @click="filterStatus = 'with'"
              >
                <span class="stat-number">{{ currentShow.subtitleStats.has }}</span>
                <span class="stat-label">有字幕</span>
              </button>
              <button
                type="button"
                class="stat-box missing"
                :class="{ active: filterStatus === 'without' }"
                @click="filterStatus = 'without'"
              >
                <span class="stat-number">{{ currentShow.subtitleStats.missing }}</span>
                <span class="stat-label">无字幕</span>
              </button>
            </div>
          </div>
        </div>

        <!-- 季标签和缩略图 -->
        <div class="seasons-section">
          <div class="seasons-tabs">
            <div
              v-for="season in currentShow.seasons"
              :key="season.number"
              class="season-tab"
              :class="{ active: activeSeasonTab === season.number }"
              @click="activeSeasonTab = season.number"
            >
              第 {{ season.number }} 季
              <span class="episode-count">({{ season.episodes.length }} 集)</span>
            </div>
          </div>

          <!-- 当前季缩略图 -->
        </div>

        <!-- 剧集列表 -->
        <div class="episodes-list">
          <div
            v-for="episode in currentSeasonEpisodes"
            :key="episode.id"
            class="episode-item"
          >
            <div class="episode-number">E{{ String(episode.episodeNumber).padStart(2, '0') }}</div>
            <div class="episode-info">
              <div class="episode-title">{{ episode.name || `第 ${episode.episodeNumber} 集` }}</div>
              <div class="episode-filename">{{ episode.filename }}</div>
            </div>
            <div class="episode-status">
              <el-tag
                :type="episode.hasSubtitle ? 'success' : 'warning'"
                size="small"
                effect="dark"
              >
                {{ episode.hasSubtitle ? '有字幕' : '无字幕' }}
              </el-tag>
            </div>
            <div class="episode-actions">
              <el-button
                v-if="!episode.hasSubtitle"
                type="primary"
                size="small"

                @click="handleSearchEpisode(episode)"
              >
                <el-icon><Search /></el-icon>
                搜索
              </el-button>
              <el-button
                v-else
                size="small"

                @click="handleManageEpisode(episode)"
              >
                <el-icon><Setting /></el-icon>
                管理
              </el-button>
            </div>
          </div>
        </div>
      </div>
    </el-dialog>

    <!-- 字幕管理对话框 -->
    <el-dialog
      v-model="manageDialogVisible"
      title="管理字幕"
      width="700px"
      destroy-on-close
    >
      <div v-if="currentEpisode" class="manage-dialog-content">
        <div class="episode-info-header">
          <div class="episode-details">
            <h3>{{ currentShow?.name }}</h3>
            <p class="episode-code">S{{ String(activeSeasonTab || 1).padStart(2, '0') }}E{{ String(currentEpisode.episodeNumber).padStart(2, '0') }}</p>
            <p class="episode-file">{{ currentEpisode.filename }}</p>
          </div>
        </div>

        <div class="subtitles-section">
          <div class="section-header">
            <h4>已下载字幕</h4>
            <span class="subtitle-count">{{ episodeSubtitles.length }} 个字幕</span>
          </div>

          <div v-if="loadingSubtitles" class="loading-subtitles">
            <el-icon class="is-loading"><Refresh /></el-icon>
            加载中...
          </div>

          <div v-else-if="episodeSubtitles.length === 0" class="empty-subtitles">
            <el-icon><Document /></el-icon>
            <p>暂无字幕文件</p>
            <el-button type="primary" @click="switchToSearch">
              搜索字幕
            </el-button>
          </div>

          <div v-else class="subtitles-list">
            <div
              v-for="subtitle in episodeSubtitles"
              :key="subtitle.id"
              class="subtitle-file-item"
            >
              <div class="file-icon">
                <el-icon><Document /></el-icon>
              </div>
              <div class="file-info">
                <div class="file-name">{{ subtitle.filename }}</div>
                <div class="file-meta">
                  <span class="lang-tag">{{ subtitle.language }}</span>
                  <span class="format-tag">{{ subtitle.format }}</span>
                  <span class="size-tag">{{ subtitle.sizeFormatted }}</span>
                </div>
              </div>
              <button
                class="action-btn danger" aria-label="删除字幕"
                @click="handleDeleteSubtitle(subtitle)"
                :disabled="deletingSubtitle === subtitle.path"
              >
                <el-icon v-if="deletingSubtitle !== subtitle.path"><Delete /></el-icon>
                <span v-else >处理中</span>
                {{ deletingSubtitle === subtitle.path ? '删除中...' : '删除' }}
              </button>
            </div>
          </div>
        </div>
      </div>

      <template #footer>
        <el-button @click="manageDialogVisible = false">关闭</el-button>
        <el-button type="primary" @click="switchToSearch">
          搜索新字幕
        </el-button>
      </template>
    </el-dialog>

    <!-- 字幕搜索对话框 -->
    <el-dialog
      v-model="searchDialogVisible"
      title="搜索字幕"
      width="820px"
      destroy-on-close
    >
      <div v-if="currentEpisode" class="search-dialog-content">
        <div class="episode-info-header">
          <div class="episode-details">
            <h3>{{ currentShow?.name }}</h3>
            <p class="episode-code">S{{ String(activeSeasonTab || 1).padStart(2, '0') }}E{{ String(currentEpisode.episodeNumber).padStart(2, '0') }}</p>
            <p class="episode-file">{{ currentEpisode.filename }}</p>
          </div>
        </div>

        <div class="search-options">
          <SubtitleUpload :media-type="anime ? 'anime' : 'tv'" :media-id="currentEpisode.id"
            @saved="id => { markEpisodeHasSubtitle(id, true); searchDialogVisible = false }" />
          <SourcePicker v-model="selectedSource" :disabled="searching" @update:model-value="searchResults = []; hasSearched = false" />
          <small v-if="searchResults.length">{{ searchResults.length }} 条结果</small>
        </div>
        <div class="search-results" v-loading="searching">
          <div v-if="!hasSearched && searchResults.length === 0 && !searching" class="empty-results">
            <el-icon class="empty-icon"><InfoFilled /></el-icon>
            <p>点击搜索按钮开始查找字幕</p>
          </div>
          <div v-if="hasSearched && searchResults.length === 0 && !searching" class="empty-results">
            <el-icon class="empty-icon"><InfoFilled /></el-icon>
            <p>未找到匹配的字幕</p>
          </div>

          <SubtitleResultRow v-for="result in searchResults" :key="`${result.source}:${result.id}`"
            :result="result" :busy="downloading !== null" :active="downloading === result"
            @download="handleDownload" />
        </div>
      </div>

      <template #footer>
        <el-button @click="searchDialogVisible = false">关闭</el-button>
        <el-button type="primary" @click="handleDoSearch" :loading="searching">
          搜索
        </el-button>
      </template>
    </el-dialog>

    <WechatGate ref="wechatGate" />
    <ScanVisualization
      v-model:visible="scanVisualizationVisible"
      title="媒体库扫描进度"
      :status="store.scanStatus"
    />
  </div>
</template>

<script setup>
import WechatGate from '../components/WechatGate.vue'
import SubtitleUpload from '../components/SubtitleUpload.vue'
import SourcePicker from '../components/SourcePicker.vue'
import { ElButton, ElDialog, ElIcon, ElInput, ElOption, ElSelect, ElTag, ElLoadingDirective as vLoading } from 'element-plus'
import 'element-plus/es/components/button/style/css'
import 'element-plus/es/components/dialog/style/css'
import 'element-plus/es/components/icon/style/css'
import 'element-plus/es/components/input/style/css'
import 'element-plus/es/components/loading/style/css'
import 'element-plus/es/components/select/style/css'
import 'element-plus/es/components/tag/style/css'

import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useSubtitleStore } from '../stores/subtitle'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search, Refresh, Upload, Monitor, Check, Setting, InfoFilled, Document, Delete } from '@element-plus/icons-vue'
import api from '../utils/api'
import { useScan } from '../composables/useScan'
import ScanVisualization from '../components/ScanVisualization.vue'
import SubtitleResultRow from '../components/SubtitleResultRow.vue'

const { anime } = defineProps({ anime: Boolean })
const library = anime ? '动漫' : '电视剧'
const endpoint = anime ? 'anime' : 'episodes'
const router = useRouter()
const store = useSubtitleStore()
const searchQuery = ref('')
const filterStatus = ref('')
const shows = ref([])

// 详情对话框
const showDetailVisible = ref(false)
const currentShow = ref(null)
const activeSeasonTab = ref(1)

// 字幕搜索相关
const searchDialogVisible = ref(false)
const manageDialogVisible = ref(false)
const currentEpisode = ref(null)
const selectedSource = ref('')
const searchResults = ref([])
const episodeSubtitles = ref([])
const searching = ref(false)
const wechatGate = ref(null)
const downloading = ref(null)
const loadingSubtitles = ref(false)
const deletingSubtitle = ref(null)
const hasSearched = ref(false)  // 记录是否已经搜索过
const { scanVisualizationVisible, handleScan } = useScan(refreshShows)

const filteredShows = computed(() => {
  let result = shows.value

  if (searchQuery.value) {
    const query = searchQuery.value.toLowerCase()
    result = result.filter(s => s.name.toLowerCase().includes(query))
  }

  if (filterStatus.value === 'with') {
    result = result.filter(s => (s.subtitleStats?.has ?? 0) > 0)
  } else if (filterStatus.value === 'without') {
    result = result.filter(s => (s.subtitleStats?.missing ?? 0) > 0)
  }

  return result
})

const currentSeasonEpisodes = computed(() => {
  if (!currentShow.value) return []
  const season = currentShow.value.seasons.find(s => s.number === activeSeasonTab.value)
  if (!season) return []

  let episodes = season.episodes
  if (filterStatus.value === 'with') {
    episodes = episodes.filter(episode => episode.hasSubtitle)
  } else if (filterStatus.value === 'without') {
    episodes = episodes.filter(episode => !episode.hasSubtitle)
  }

  return episodes
})

async function refreshShows() {
  if (anime) await store.fetchAnime()
  else await store.fetchTVShows()
  shows.value = anime ? store.anime : store.tvShows
}

onMounted(async () => {
  try {
    await refreshShows()
  } catch (error) {
    ElMessage.error(`获取${library}列表失败`)
  }
})

function handleShowClick(show) {
  currentShow.value = show
  activeSeasonTab.value = show.seasons[0]?.number || 1
  showDetailVisible.value = true
}

function handleSearchEpisode(episode) {
  currentEpisode.value = episode
  searchDialogVisible.value = true
  searchResults.value = []
  hasSearched.value = false  // 重置搜索状态
}

async function handleManageEpisode(episode) {
  currentEpisode.value = episode
  manageDialogVisible.value = true
  await loadEpisodeSubtitles()
}

async function loadEpisodeSubtitles() {
  if (!currentEpisode.value) return
  loadingSubtitles.value = true
  try {
    const response = await api.get(`/episodes/${currentEpisode.value.id}/subtitles`)
    episodeSubtitles.value = response.data.subtitles || []
  } catch (error) {
    ElMessage.error('加载字幕列表失败')
    episodeSubtitles.value = []
  } finally {
    loadingSubtitles.value = false
  }
}

async function handleDeleteSubtitle(subtitle) {
  try {
    deletingSubtitle.value = subtitle.path
    await api.post('/subtitles/delete', { subtitlePath: subtitle.path })
    ElMessage.success('字幕已删除')
    await loadEpisodeSubtitles()
    await refreshShows()
    if (currentEpisode.value) currentEpisode.value = { ...currentEpisode.value, hasSubtitle: episodeSubtitles.value.length > 0 }
  } catch (error) {
    ElMessage.error('删除字幕失败')
  } finally {
    deletingSubtitle.value = null
  }
}

function switchToSearch() {
  manageDialogVisible.value = false
  searchDialogVisible.value = true
  searchResults.value = []
  hasSearched.value = false
}

function handleBatchUpload() {
  router.push('/batch-upload')
}

async function handleDoSearch() {
  if (!currentEpisode.value) {
    ElMessage.warning('请先选择一个剧集')
    return
  }

  searching.value = true
  hasSearched.value = true  // 标记已经搜索过
  searchResults.value = [] // 清空之前的结果

  try {
    const url = `/${endpoint}/${currentEpisode.value.id}/search-subtitles`
    const response = await api.post(url, null, { params: { source: selectedSource.value || undefined } })

    if (Array.isArray(response.data)) {
      // 按匹配度降序排序
      searchResults.value = response.data

      if (searchResults.value.length === 0) {
        ElMessage.info('未找到匹配的字幕')
      } else {
        ElMessage.success(`找到 ${searchResults.value.length} 个字幕`)
      }
    } else {
      ElMessage.error('返回数据格式错误')
    }
  } catch (error) {
    ElMessage.error(error.response?.data?.detail || '搜索失败')
  } finally {
    searching.value = false
  }
}

async function handleDownload(result) {
  const targetId = currentEpisode.value.id
  downloading.value = result
  try {
    const requestData = {
      subtitle_id: result.id,
      source_name: result.source,
      subtitle_result: result
    }
    if (!await wechatGate.value.download(`/${endpoint}/${targetId}/download-subtitle`, requestData)) return
    ElMessage.success('字幕下载成功')
    searchDialogVisible.value = false
    markEpisodeHasSubtitle(targetId, true)
  } catch (error) {
    ElMessage.error(error.response?.data?.detail || error.message || '下载失败')
  } finally {
    downloading.value = null
  }
}

function markEpisodeHasSubtitle(episodeId, hasSubtitle = true) {
  for (const show of shows.value) {
    let updated = false
    let totalEpisodes = 0
    let episodesWithSubtitle = 0

    for (const season of show.seasons || []) {
      for (const episode of season.episodes || []) {
        if (episode.id === episodeId) {
          episode.hasSubtitle = hasSubtitle
          updated = true
        }
        totalEpisodes += 1
        if (episode.hasSubtitle) {
          episodesWithSubtitle += 1
        }
      }
    }

    if (updated) {
      show.subtitleStats = {
        ...show.subtitleStats,
        has: episodesWithSubtitle,
        missing: totalEpisodes - episodesWithSubtitle
      }
      if (currentShow.value?.id === show.id) {
        currentShow.value = { ...show }
      }
      if (currentEpisode.value?.id === episodeId) {
        currentEpisode.value = { ...currentEpisode.value, hasSubtitle }
      }
      return
    }
  }
}
</script>
