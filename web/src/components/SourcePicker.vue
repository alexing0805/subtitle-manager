<template>
  <label>字幕源
    <select v-model="source" :disabled="disabled">
      <option value="">全部已启用的源</option>
      <option v-for="name in names" :key="name" :value="name">{{ labels[name] || name }}</option>
    </select>
  </label>
  <p v-if="source === 'subhd'">部分字幕需要在 SubHD 原站完成微信验证。</p>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../utils/api'

defineProps({ disabled: Boolean })
const source = defineModel({ type: String, default: '' })
const names = ref([])
const labels = { opensubtitles: 'OpenSubtitles', shooter: '射手网', subhd: 'SubHD', assrt: 'Assrt' }
onMounted(async () => {
  try {
    names.value = (await api.get('/subtitle-sources')).data
    if (!names.value.includes(source.value)) source.value = ''
  } catch {
    source.value = ''
    ElMessage.warning('无法读取字幕源列表，将搜索所有已启用的源')
  }
})
</script>
