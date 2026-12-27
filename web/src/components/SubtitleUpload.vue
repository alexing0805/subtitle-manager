<template>
  <label>上传本地字幕
    <input type="file" accept=".srt,.ass,.ssa,.vtt,.smi" :disabled="busy" @change="upload">
  </label>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../utils/api'

const props = defineProps({ mediaType: String, mediaId: [String, Number] })
const emit = defineEmits(['saved'])
const busy = ref(false)

async function upload(event) {
  const file = event.target.files[0]
  event.target.value = ''
  if (!file) return
  const id = props.mediaId
  busy.value = true
  try {
    await ElMessageBox.confirm('将字幕保存到当前视频目录，已有同名字幕可能被替换。', '上传字幕',
      { confirmButtonText: '保存', cancelButtonText: '取消' })
    const form = new FormData()
    form.append('mediaType', props.mediaType)
    form.append('episodeId', id)
    form.append('file', file)
    await api.post('/upload-subtitle', form)
    ElMessage.success('字幕已保存')
    emit('saved', id)
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(error.response?.data?.detail || '上传失败')
  } finally {
    busy.value = false
  }
}
</script>
