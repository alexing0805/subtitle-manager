<template>
  <el-dialog :model-value="!!ticket" title="SubHD 微信验证" width="420px"
    append-to-body :close-on-click-modal="false" @close="cancel">
    <p>在微信中搜索并关注公众号「火星研究社」，向它发送下方数字。</p>
    <p v-if="code" class="code">{{ code }}</p>
    <p v-else>正在获取验证数字…</p>
    <p role="status">{{ message }}</p>
    <p>验证通过后将重试当前字幕。此浏览器最多保留 30 天，服务重启后需重新验证。</p>
    <p>如还需人机验证，请在 <a :href="url" target="_blank" rel="noopener noreferrer">SubHD 原站</a> 下载，再返回上传字幕。</p>
    <template #footer>
      <el-button @click="cancel">取消</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, onBeforeUnmount } from 'vue'
import { ElDialog, ElButton } from 'element-plus'
import 'element-plus/es/components/dialog/style/css'
import 'element-plus/es/components/button/style/css'
import api from '../utils/api'

const ticket = ref('')
const code = ref('')
const url = ref('')
const message = ref('')
let timer, expiry, resolveGate, rejectGate
let disposed = false

function finish(ok, error) {
  if (!ticket.value) return
  const id = ticket.value
  ticket.value = code.value = message.value = ''
  clearTimeout(timer)
  clearTimeout(expiry)
  if (!ok) api.post('/subhd/wechat/cancel', { ticket: id }).catch(() => {})
  if (error) rejectGate(error)
  else resolveGate(ok)
}

function cancel() { finish(false) }
onBeforeUnmount(() => { disposed = true; cancel() })

async function poll(id) {
  try {
    const { data } = await api.post('/subhd/wechat/status', { ticket: id })
    if (ticket.value !== id) return
    if (data.verified) return finish(true)
    message.value = '等待微信确认…'
  } catch (error) {
    if (ticket.value !== id) return
    if (error.response?.status !== 502) return finish(false, error)
    message.value = '暂时无法查询验证状态，正在重试…'
  }
  timer = setTimeout(() => poll(id), 3000)
}

async function begin(id) {
  try {
    const { data } = await api.post('/subhd/wechat/start', { ticket: id })
    if (ticket.value !== id) return
    code.value = data.code
    message.value = '请在 5 分钟内发送，应用会自动检查验证结果。'
    expiry = setTimeout(() => finish(false, new Error('微信验证已过期，请重新下载')), data.expiresIn * 1000)
    timer = setTimeout(() => poll(id), 3000)
  } catch (error) {
    if (ticket.value === id) finish(false, error)
  }
}

async function download(endpoint, payload) {
  const { data } = await api.post(endpoint, payload)
  if (!data.wechatRequired) return data.success
  if (disposed) return false
  url.value = payload.subtitle_result.downloadUrl
  ticket.value = data.ticket
  const confirmed = await new Promise((resolve, reject) => {
    resolveGate = resolve
    rejectGate = reject
    begin(data.ticket)
  })
  if (!confirmed || disposed) return false
  const retry = await api.post(endpoint, payload)
  if (retry.data.wechatRequired) {
    api.post('/subhd/wechat/cancel', { ticket: retry.data.ticket }).catch(() => {})
    throw new Error('SubHD 仍要求验证，请在原站下载后上传字幕')
  }
  return retry.data.success
}

defineExpose({ download })
</script>

<style scoped>
.code { font: bold 28px monospace; letter-spacing: 4px; user-select: all; }
</style>
