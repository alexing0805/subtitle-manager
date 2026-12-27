import { ref, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useSubtitleStore } from '../stores/subtitle'

export function useScan(refresh) {
  const store = useSubtitleStore()
  const scanVisualizationVisible = ref(false)
  const pending = ref(false)
  let timer
  let disposed = false
  onBeforeUnmount(() => {
    disposed = true
    clearTimeout(timer)
  })

  async function poll() {
    try {
      const status = await store.fetchScanStatus()
      if (disposed) return
      if (status.isScanning || status.phase === 'idle') {
        timer = setTimeout(poll, 2000)
        return
      }
      pending.value = false
      if (status.phase === 'failed') throw new Error(status.message)
      await refresh()
      ElMessage.success('扫描完成，列表已更新')
    } catch (error) {
      pending.value = false
      ElMessage.error(error.response?.data?.detail || error.message || '读取扫描状态失败')
    }
  }

  async function handleScan() {
    if (pending.value) {
      scanVisualizationVisible.value = true
      return
    }
    try {
      await ElMessageBox.confirm('扫描所有媒体目录？开启自动下载时会尝试补齐缺失字幕。', '扫描媒体库', {
        confirmButtonText: '开始扫描', cancelButtonText: '取消'
      })
      pending.value = true
      const result = await store.scanLibrary()
      if (!result.success) throw new Error(result.message)
      if (disposed) return
      scanVisualizationVisible.value = true
      timer = setTimeout(poll, 500)
    } catch (error) {
      pending.value = false
      if (error !== 'cancel' && error !== 'close') ElMessage.error(error.message || '启动扫描失败')
    }
  }

  return { scanVisualizationVisible, handleScan }
}
