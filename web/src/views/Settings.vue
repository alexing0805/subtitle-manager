<template>
  <div class="preferences">
    <div class="bar">
      <h1>设置</h1>
      <span v-if="dirty">有未保存的更改</span>
      <button :disabled="!dirty || saving" @click="reset">撤销更改</button>
      <button class="primary" :disabled="!dirty || saving" @click="save">{{ saving ? '保存中…' : '保存设置' }}</button>
    </div>
    <div v-if="!form">{{ loading ? '正在读取配置…' : '读取失败' }} <button v-if="!loading" @click="load">重试</button></div>
    <div v-else class="layout">
      <aside>
        <button v-for="(item,i) in tabs" :key="item" :aria-pressed="tab===i" @click="tab=i">{{ item }}</button>
      </aside>
      <fieldset :disabled="saving">
        <h2>{{ tabs[tab] }}</h2>
        <template v-if="tab===0">
          <label class="switch"><input type="checkbox" v-model="form.autoDownload">自动下载中文字幕</label>
          <p>扫描或收到入库通知后，为缺少中文字幕的视频搜索字幕。</p>
          <div class="line"><b>NASTool 入库通知</b><button @click="tab=1">{{ form.nastoolEnabled ? '已开启 · 管理' : '去配置' }} →</button></div>
          <label class="switch"><input type="checkbox" v-model="form.watchNewMedia">定时检查新增视频</label>
          <p>补充遗漏的通知，也可独立使用。首次启用、重启或更换目录时只记录现有文件。</p>
          <label v-if="form.watchNewMedia">巡检间隔（分钟）<input type="number" min="1" v-model.number="form.scanInterval"></label>
          <p class="warn" v-if="!form.autoDownload">自动下载已关闭，通知和巡检均不会触发下载。</p>
          <details ref="advanced"><summary>高级设置 · 请求间隔与日志</summary>
          <div class="pair">
            <label>最短等待（秒）<input type="number" min="0" v-model.number="form.autoDownloadDelayMinSeconds"></label>
            <label>最长等待（秒）<input type="number" min="0" v-model.number="form.autoDownloadDelayMaxSeconds"></label>
          </div>
          <p>自动请求之间随机等待，降低字幕源限流风险。</p>
          <label>日志级别<select v-model="form.logLevel"><option v-for="level in ['DEBUG','INFO','WARNING','ERROR','CRITICAL']" :key="level">{{ level }}</option></select></label>
          </details>
        </template>
        <template v-else-if="tab===1">
          <label class="switch"><input type="checkbox" v-model="form.nastoolEnabled">接收 NASTool 通知</label>
          <div class="line warn" v-if="!form.autoDownload">自动下载未开启<button @click="form.autoDownload=true">开启自动下载</button></div>
          <p>在发送端配置 JSON POST，建议在转移完成后发送入库文件的完整路径。</p>
          <div class="line"><code>{{ endpoint }}</code><button @click="copy">复制地址</button></div>
          <SecretField v-model="form.nastoolWebhookToken" label="安全令牌（建议设置）" :configured="form.configuredSecrets?.includes('nastoolWebhookToken')" />
          <p>复制的地址不含令牌。请用 X-Webhook-Token 请求头传递，或在地址后附加 ?token=编码后的令牌。</p>
          <details><summary>查看请求示例</summary><pre>{{ example }}</pre>目录通知仅处理该层视频，整季建议逐集发送。</details>
          <h3>路径映射</h3>
          <label>NASTool 路径 = 本容器路径（每行一条，路径一致可留空）
            <textarea v-model="form.nastoolPathMappings" placeholder="/media/movies=/movies&#10;/media/tv=/tvshows"></textarea>
          </label>
          <div class="line"><h3>运行状态</h3><button @click="check('')">刷新</button></div>
          <p>使用已保存的配置，只检查本机路径，不下载字幕。</p>
          <div class="line"><input aria-label="待检查的入库路径" v-model.trim="path" placeholder="/media/movies/示例/示例.mkv"><button :disabled="!path || dirty" @click="check(path)">检查路径</button></div>
          <div v-if="status" class="notice" :class="{warn:status.status!=='ok'}">
            {{ status.message }} · 待处理 {{ status.pending }} 个
            <div v-if="status.mapped">{{ status.mapped }}</div>
            <div>{{ status.last || '本次启动后暂无处理记录' }}</div>
          </div>
        </template>
        <template v-else-if="tab===2">
          <label class="switch"><input type="checkbox" v-model="form.backupExisting">替换字幕前备份原文件</label>
          <p>填写字幕管理器容器内可读写的绝对路径。</p>
          <label v-for="(name,key) in dirs" :key="key">{{ name }}<input v-model.trim="form[key]"></label>
          <div class="pair">
            <label>最小视频大小（MB）<input type="number" min="0" v-model.number="form.minFileSize"></label>
            <label>扫描并发数<input type="number" min="1" max="10" v-model.number="form.maxConcurrent"></label>
          </div>
        </template>
        <template v-else-if="tab===3">
          <div class="pair">
            <label class="switch" v-for="name in sources" :key="name"><input type="checkbox" v-model="form.subtitleSources" :value="name.toLowerCase()">{{ name }}</label>
          </div>
          <template v-if="form.subtitleSources.includes('opensubtitles')">
          <SecretField v-model="form.openSubtitlesApiKey" label="OpenSubtitles API Key" :configured="form.configuredSecrets?.includes('openSubtitlesApiKey')" />
          <p class="warn" v-if="!has('openSubtitlesApiKey')">未填写 API Key，搜索时会跳过 OpenSubtitles。</p>
          </template>
          <details><summary>SubHD 微信验证</summary><button @click="clearWechat">清除此浏览器的验证</button></details>

          <SecretField v-model="form.tmdbApiKey" label="TMDB API Key" :configured="form.configuredSecrets?.includes('tmdbApiKey')"><button :disabled="!has('tmdbApiKey')" @click="testTMDB">测试连接</button></SecretField>
        </template>
        <template v-else-if="tab===4">
          <label class="switch"><input type="checkbox" v-model="form.plexNamingFormat">使用 Plex 字幕命名</label>
          <label>服务器地址<input v-model.trim="form.plexServerUrl" placeholder="http://plex:32400"></label>
          <SecretField v-model="form.plexToken" label="Plex 访问令牌" :configured="form.configuredSecrets?.includes('plexToken')" />
          <label class="switch"><input type="checkbox" v-model="form.plexRefreshAfterDownload">下载后刷新 Plex</label>
          <p class="warn" v-if="form.plexRefreshAfterDownload && (!form.plexServerUrl || !has('plexToken'))">配置服务器地址和令牌后才能刷新，字幕命名可独立使用。</p>
          <label>本容器路径 = Plex 路径（每行一条）<textarea v-model="form.plexPathMappings" placeholder="/movies=/media/movies"></textarea></label>
        </template>
      </fieldset>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import SecretField from '../components/SecretField.vue'
import api from '../utils/api'

const tabs = ['自动下载','NASTool 联动','媒体库','字幕源','Plex']
const sources = ['Shooter','ASSRT','OpenSubtitles','SubHD']
const dirs = {movieDir:'电影',tvDir:'电视剧',animeDir:'动漫'}
const tab = ref(0), form = ref(null), saved = ref(''), loading = ref(true), saving = ref(false)
const advanced = ref(null)
const has = key => form.value[key] == null ? form.value.configuredSecrets?.includes(key) : !!form.value[key]
const status = ref(null), path = ref('')
const dirty = computed(() => !!form.value && JSON.stringify(form.value) !== saved.value)
const endpoint = new URL((api.defaults?.baseURL || '/api').replace(/\/$/,'') + '/webhook/nastool', location.href).href
const example = JSON.stringify({event:'transfer.completed',target_path:'/media/movies/示例/示例.mkv'},null,2)
function reset(){ form.value = JSON.parse(saved.value) }
async function load(){
  loading.value = true
  try {
    const {data} = await api.get('/settings')
    saved.value = JSON.stringify(data)
    reset()
    check('')
  } catch { ElMessage.error('无法读取设置') }
  finally { loading.value = false }
}
onMounted(load)
async function save(){
  const f = form.value
  const invalid = (key,min) => !Number.isInteger(f[key]) || f[key]<min
  if (invalid('minFileSize',0) || invalid('maxConcurrent',1) || f.maxConcurrent>10) {
    tab.value=2
    return ElMessage.warning('请检查文件大小与扫描并发数（1–10）')
  }
  if (invalid('autoDownloadDelayMinSeconds',0) || invalid('autoDownloadDelayMaxSeconds',f.autoDownloadDelayMinSeconds) ||
      (f.watchNewMedia && invalid('scanInterval',1))) {
    tab.value=0
    await nextTick()
    advanced.value.open=true
    return ElMessage.warning('请检查等待范围和巡检间隔')
  }
  if (f.autoDownload && !f.subtitleSources.length) {
    tab.value=3
    return ElMessage.warning('请选择至少一个字幕源')
  }
  if (f.autoDownload && f.subtitleSources.join() === 'opensubtitles' && !has('openSubtitlesApiKey')) {
    tab.value=3
    return ElMessage.warning('请填写 OpenSubtitles API Key 或启用其他字幕源')
  }
  if (f.plexServerUrl && !/^https?:\/\/[^/\s]+/i.test(f.plexServerUrl)) {
    tab.value=4
    return ElMessage.warning('Plex 地址请以 http:// 或 https:// 开头')
  }
  if ((f.nastoolPathMappings || '').split('\n').some(x=>x.trim() && !/^\s*\/[^=]+\s*=\s*\/\S.*$/.test(x))) {
    tab.value=1
    return ElMessage.warning('路径映射应为 /来源目录=/目标目录')
  }
  saving.value=true
  try {
    const payload={...f}
    delete payload.configuredSecrets
    const {data}=await api.post('/settings',payload)
    if (!data.success) throw Error(data.message)
    form.value = data.data?.settings || (await api.get('/settings')).data
    saved.value=JSON.stringify(form.value)
    ElMessage.success('设置已保存')
    check('')
  } catch(e){ const msg=e.response?.data?.detail; ElMessage.error(typeof msg==='string' ? msg : '保存失败，请检查配置') }
  finally { saving.value=false }
}
async function check(value){
  try { status.value=(await api.get('/webhook/nastool/test',{params:{path:value}})).data }
  catch { status.value=null; ElMessage.error('无法读取联动状态') }
}
async function copy(){
  try { await navigator.clipboard.writeText(endpoint); ElMessage.success('地址已复制') }
  catch { ElMessage.warning('请手动复制上方地址') }
}
async function testTMDB(){
  try {
    if (!(await api.post('/test-tmdb',{api_key:form.value.tmdbApiKey})).data.success) throw Error()
    ElMessage.success('连接成功')
  } catch { ElMessage.error('TMDB 连接失败') }
}
async function clearWechat(){
  if (!window.confirm('清除后需要重新验证，确定继续？')) return
  try { await api.delete('/subhd/wechat/session'); ElMessage.success('已清除微信验证') }
  catch { ElMessage.error('清除失败') }
}
</script>

<style scoped>
.preferences{max-width:960px;margin:auto}
.bar,.line,.switch{display:flex;align-items:center;gap:12px}
.bar{position:sticky;top:0;z-index:1;background:#f5f7fa;flex-wrap:wrap;padding:12px 0}
.bar h1{margin:0 auto 0 0}
.bar span,.warn{color:#995709}
.layout{display:grid;grid-template-columns:176px minmax(0,1fr);gap:20px}
aside{display:flex;flex-direction:column;gap:4px}
aside button{white-space:nowrap;text-align:left;padding:11px 14px;border:0;background:transparent;border-radius:7px}
aside button:hover,aside button[aria-pressed=true]{color:var(--accent);background:#e3edfc;font-weight:600}
fieldset{min-width:0;margin:0;background:white;border:1px solid var(--line);border-radius:12px;padding:24px}
h2{margin:0 0 20px}
h3{font-size:15px;margin:22px 0 12px}
p,details{color:#5c6b80;font-size:13px}
summary{cursor:pointer;color:var(--accent);margin-top:10px}
pre{white-space:pre-wrap}
label{display:block;margin:15px 0 6px}
input:not([type=checkbox]),textarea,select{box-sizing:border-box;margin-top:6px;width:100%;min-width:0;border:1px solid #cad4e2;border-radius:6px;color:inherit;padding:9px 11px;font:inherit;background:white}
textarea{resize:vertical;min-height:78px}
input[type=checkbox]{width:17px;height:17px;accent-color:var(--accent);margin:0}
.switch{display:flex;font-weight:500}
.line{justify-content:space-between;margin:14px 0;min-width:0}
.line button{flex:none}
.line h3,.line input{margin:0}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.notice,code{padding:12px;background:#f2f6fb;border-radius:6px;line-height:1.8}
code{flex:1;min-width:0;user-select:all}
@media(max-width:680px){
.layout{display:block}aside{flex-direction:row;overflow:auto;margin-bottom:12px}
fieldset{padding:16px}.bar span{display:none}.pair{gap:8px}.line{gap:6px}
}
</style>
