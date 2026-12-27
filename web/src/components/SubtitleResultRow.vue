<template>
  <article class="result-row">
    <div class="match" :class="{ strong: percent >= 85 }" :title="evidence">
      <strong>{{ percent }}%</strong>
      <span>匹配度</span>
    </div>
    <div class="details">
      <div class="heading">
        <strong>{{ result.title }}</strong>
        <span v-if="result.releaseType" class="release">{{ result.releaseType }}</span>
      </div>
      <div v-if="version" class="version">{{ version }}</div>
      <div class="tags">
        <a v-if="result.source === 'SubHD' && result.downloadUrl" :href="result.downloadUrl"
           target="_blank" rel="noopener noreferrer" title="在 SubHD 打开该版本">SubHD ↗</a>
        <b v-else>{{ result.source }}</b>
        <span v-for="tag in tags" :key="tag">{{ tag }}</span>
        <small v-if="result.fileSize">{{ result.fileSize }}</small>
        <small v-if="result.uploader">发布者 {{ result.uploader }}</small>
        <small v-if="result.downloadCount != null">下载 {{ result.downloadCount.toLocaleString('zh-CN') }} 次</small>
        <small v-if="result.votes != null">{{ result.votes }} 票</small>
        <small v-if="result.rating != null">评分 {{ result.rating }}</small>
      </div>
      <div v-if="evidence" class="evidence">{{ evidence }}</div>
    </div>
    <button class="primary" :disabled="busy" @click="$emit('download', result)">
      <el-icon v-if="!active"><Download /></el-icon>{{ active ? '下载中…' : '下载' }}
    </button>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import { ElIcon } from 'element-plus'
import { Download } from '@element-plus/icons-vue'

const props = defineProps({ result: { type: Object, required: true }, busy: Boolean, active: Boolean })
defineEmits(['download'])
const percent = computed(() => Math.round((props.result.score || 0) * 100))
const evidence = computed(() => props.result.matchReasons?.length
  ? '匹配项 · ' + props.result.matchReasons.join(' / ') : '')
const version = computed(() => {
  const { title, filename } = props.result
  const key = text => text?.toLowerCase().replace(/[.\s_-]+/g, '')
  return key(filename) !== key(title) ? filename : ''
})
const tags = computed(() => {
  const { metaTags, language, subtitleFormat } = props.result
  const labels = new Set(metaTags || [])
  if (![...labels].some(text => /简体|繁体|中文/.test(text))) {
    const lang = language?.toLowerCase()
    labels.add(({ 'zh-cn': '简体', 'zh-tw': '繁体', 'zh-hk': '繁体', zh: '中文', chs: '简体', cht: '繁体' })[lang] || language)
  }
  if (subtitleFormat) labels.add(subtitleFormat.toUpperCase())
  return [...labels].filter(Boolean)
})
</script>

<style scoped>
.result-row { display: grid; grid-template-columns: 62px minmax(0,1fr) auto; align-items: center; gap: 16px; padding: 16px 4px; border-bottom: 1px solid var(--line); }
.result-row:last-child { border-bottom: 0; }
.match { display: grid; text-align: center; color: #58677a; font-size: 12px; border-radius: 8px; background: #f1f4f8; padding: 7px 0; }
.match.strong { color: #086b55; background: #e7f6ef; }
.match strong { font-size: 18px; font-variant-numeric: tabular-nums; }
.heading, .tags, button { display: flex; align-items: center; gap: 6px; }
.heading, .tags { flex-wrap: wrap; }
.heading strong { color: #172942; font-size: 15px; }
.release, .tags span { padding: 1px 6px; border-radius: 4px; font-size: 12px; }
.release { color: #1c55a5; background: #edf4ff; }
.version { margin-top: 3px; font: 13px/1.55 ui-monospace, monospace; color: #45576c; overflow-wrap: anywhere; }
.tags { margin-top: 7px; font-size: 12px; }
.tags a, .tags b { color: var(--accent); text-decoration: none; font-weight: 600; }
.tags a:hover { text-decoration: underline; }
.tags span { background: #f0f3f7; color: #40536a; }
.tags small { color: #627389; font-size: 12px; }
.evidence { margin-top: 5px; color: #386556; font-size: 12px; }
@media (max-width: 600px) {
  .result-row { grid-template-columns: 1fr auto; gap: 10px; }
  .details { grid-area: 1 / 1 / 2 / 3; }
  .match { display: flex; align-items: center; gap: 6px; justify-self: start; padding: 3px 8px; }
  .match strong { font-size: 15px; }
}
</style>
