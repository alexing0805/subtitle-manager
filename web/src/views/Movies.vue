<template>
  <div
    class="movies page-shell"
  >

    <!-- 页面标题 -->
    <header class="page-header">
      <h1 class="page-title">电影</h1>
    </header>

    <!-- 工具栏 -->
    <div class="toolbar">
      <div class="search-box">
        <el-input
          v-model="searchQuery"
          placeholder="搜索电影..."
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
        <el-button class="infuse-btn-default scan-btn" @click="handleScan">
          <el-icon><Refresh /></el-icon>
          扫描
        </el-button>
      </div>
    </div>

    <!-- 电影列表 -->
    <div class="movies-grid">
      <div
        v-for="movie in filteredMovies"
        :key="movie.id"
        class="movie-card"
        @click="handleMovieClick(movie)"
      >
        <div class="media-controls">
          <div>
            <div class="movie-actions">
              <button
                v-if="!movie.hasSubtitle"
                class="action-btn primary"
                @click.stop="handleSearch(movie)"
              >
                <el-icon><Search /></el-icon>
                搜索字幕
              </button>
              <button
                v-else
                class="action-btn secondary"
                @click.stop="handleManage(movie)"
              >
                <el-icon><Check /></el-icon>
                管理字幕
              </button>
            </div>
          </div>
          <div class="subtitle-badge" :class="{ has: movie.hasSubtitle }">
            {{ movie.hasSubtitle ? '已有字幕' : '缺少字幕' }}
          </div>
        </div>
        <div class="movie-info">
          <h3 class="movie-title">{{ movie.name }}</h3>
          <div class="movie-meta">
            <span v-if="movie.year" class="meta-item">{{ movie.year }}</span>
            <span v-if="movie.resolution" class="meta-item">{{ movie.resolution }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 字幕搜索对话框 -->
    <el-dialog
      v-model="searchDialogVisible"
      title="搜索字幕"
      width="820px"
      destroy-on-close
    >
      <div v-if="currentMovie" class="search-dialog-content">
        <div class="movie-info-header">
          <div class="header-info">
            <h3>{{ currentMovie.name }}</h3>
            <p class="filename-text">{{ currentMovie.filename }}</p>
            <div class="header-meta">
              <span v-if="currentMovie.year" class="meta-pill">{{ currentMovie.year }}</span>
              <span v-if="currentMovie.resolution" class="meta-pill">{{ currentMovie.resolution }}</span>
            </div>
          </div>
        </div>

        <div class="search-options">
          <SubtitleUpload media-type="movie" :media-id="currentMovie.id"
            @saved="id => { markMovieHasSubtitle(id, true); searchDialogVisible = false }" />
          <SourcePicker v-model="selectedSource" :disabled="searching" @update:model-value="searchResults = []" />
          <small v-if="searchResults.length">{{ searchResults.length }} 条结果</small>
        </div>
        <div class="search-results" v-loading="searching">
          <div v-if="searchResults.length === 0 && !searching" class="empty-results">
            <el-icon class="empty-icon"><Search /></el-icon>
            <p>点击搜索按钮开始查找字幕</p>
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

    <!-- 字幕管理对话框 -->
    <el-dialog
      v-model="manageDialogVisible"
      title="管理字幕"
      width="700px"
      destroy-on-close
    >
      <div v-if="currentMovie" class="manage-dialog-content">
        <div class="movie-info-header">
          <div class="header-info">
            <h3>{{ currentMovie.name }}</h3>
            <p class="filename-text">{{ currentMovie.filename }}</p>
          </div>
        </div>

        <div class="subtitles-section">
          <div class="section-header">
            <h4>已下载字幕</h4>
            <span class="subtitle-count">{{ movieSubtitles.length }} 个字幕</span>
          </div>

          <div v-if="loadingSubtitles" class="loading-subtitles">
            <el-icon class="is-loading"><Refresh /></el-icon>
            加载中...
          </div>

          <div v-else-if="movieSubtitles.length === 0" class="empty-subtitles">
            <el-icon><Document /></el-icon>
            <p>暂无字幕文件</p>
            <el-button type="primary" @click="switchToSearch">
              搜索字幕
            </el-button>
          </div>

          <div v-else class="subtitles-list">
            <div
              v-for="subtitle in movieSubtitles"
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
import { ElButton, ElDialog, ElIcon, ElInput, ElOption, ElSelect, ElLoadingDirective as vLoading } from 'element-plus'
import 'element-plus/es/components/button/style/css'
import 'element-plus/es/components/dialog/style/css'
import 'element-plus/es/components/icon/style/css'
import 'element-plus/es/components/input/style/css'
import 'element-plus/es/components/loading/style/css'
import 'element-plus/es/components/select/style/css'

import { ref, computed, onMounted } from 'vue'
import { useSubtitleStore } from '../stores/subtitle'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search, Refresh, Film, Check, Document, Delete } from '@element-plus/icons-vue'
import api from '../utils/api'
import { useScan } from '../composables/useScan'
import ScanVisualization from '../components/ScanVisualization.vue'
import SubtitleResultRow from '../components/SubtitleResultRow.vue'

const store = useSubtitleStore()
const searchQuery = ref('')
const filterStatus = ref('')
const searchDialogVisible = ref(false)
const manageDialogVisible = ref(false)
const currentMovie = ref(null)
const selectedSource = ref('')
const searchResults = ref([])
const movieSubtitles = ref([])
const searching = ref(false)
const wechatGate = ref(null)
const downloading = ref(null)
const loadingSubtitles = ref(false)
const deletingSubtitle = ref(null)
const { scanVisualizationVisible, handleScan } = useScan(async () => {
  await store.fetchMovies()
  movies.value = store.movies
})

const movies = ref([])

const filteredMovies = computed(() => {
  let result = movies.value
  if (searchQuery.value) {
    const query = searchQuery.value.toLowerCase()
    result = result.filter(m => m.name.toLowerCase().includes(query))
  }
  if (filterStatus.value === 'with') {
    result = result.filter(m => m.hasSubtitle)
  } else if (filterStatus.value === 'without') {
    result = result.filter(m => !m.hasSubtitle)
  }
  return result
})

onMounted(async () => {
  try {
    await store.fetchMovies()
    movies.value = store.movies
  } catch (error) {
    ElMessage.error('获取电影列表失败')
  }
})

function handleMovieClick(movie) {
  return movie.hasSubtitle ? handleManage(movie) : handleSearch(movie)
}

function handleSearch(movie) {
  currentMovie.value = movie
  searchDialogVisible.value = true
  searchResults.value = []
}

async function handleManage(movie) {
  currentMovie.value = movie
  manageDialogVisible.value = true
  await loadMovieSubtitles()
}

async function loadMovieSubtitles() {
  if (!currentMovie.value) return
  loadingSubtitles.value = true
  try {
    const response = await api.get(`/movies/${currentMovie.value.id}/subtitles`)
    movieSubtitles.value = response.data.subtitles || []
  } catch (error) {
    ElMessage.error('加载字幕列表失败')
    movieSubtitles.value = []
  } finally {
    loadingSubtitles.value = false
  }
}

async function handleDeleteSubtitle(subtitle) {
  try {
    deletingSubtitle.value = subtitle.path
    await api.post('/subtitles/delete', { subtitlePath: subtitle.path })
    ElMessage.success('字幕已删除')
    await loadMovieSubtitles()
    await store.fetchMovies()
    movies.value = store.movies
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
}

function markMovieHasSubtitle(movieId, hasSubtitle = true) {
  const target = movies.value.find(movie => movie.id === movieId)
  if (target) target.hasSubtitle = hasSubtitle
  if (currentMovie.value?.id === movieId) {
    currentMovie.value = { ...currentMovie.value, hasSubtitle }
  }
}

async function handleDoSearch() {
  if (!currentMovie.value) return
  searching.value = true
  try {
    const response = await api.post(`/movies/${currentMovie.value.id}/search-subtitles`, null, { params: { source: selectedSource.value || undefined } })
    searchResults.value = response.data
    if (searchResults.value.length === 0) ElMessage.info('未找到匹配的字幕')
  } catch (error) {
    ElMessage.error(error.response?.data?.detail || '搜索失败')
  } finally {
    searching.value = false
  }
}

async function handleDownload(result) {
  const targetId = currentMovie.value.id
  downloading.value = result
  try {
    const requestData = {
      subtitle_id: result.id,
      source_name: result.source,
      subtitle_result: result
    }
    if (!await wechatGate.value.download(`/movies/${targetId}/download-subtitle`, requestData)) return
    ElMessage.success('字幕下载成功')
    searchDialogVisible.value = false
    markMovieHasSubtitle(targetId, true)
  } catch (error) {
    ElMessage.error(error.response?.data?.detail || error.message || '下载失败')
  } finally {
    downloading.value = null
  }
}

</script>
