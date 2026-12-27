<template>
  <section>
    <div class="row">
      <strong :class="{bad:problem}">{{ state }}</strong>
      <span v-if="status">{{ status.pending }} 个任务待处理</span>
      <button @click="refresh">刷新</button>
    </div>
    <p class="bad" v-if="status?.lastRejected">{{ status.lastRejected }} · 外部请求令牌不匹配，请核对发送端设置。</p>
    <p v-if="status?.lastPush">最近回调 {{ status.lastPush.time }} · {{ status.lastPush.message }}</p>
    <p v-else>收到外部入库通知后会在这里显示。模拟和巡检单独记录。</p>
    <p v-if="status?.lastPoll">上次巡检 {{ status.lastPoll }}</p>
    <p v-if="dirty" class="bad">运行状态基于已保存配置，保存后可测试。</p>
    <details>
      <summary>检查路径与模拟入库</summary>
      <p>选择字幕管理器里的视频，自动推算 NASTool 路径。也可以直接输入发送端路径。</p>
      <div class="row"><input v-model.trim="raw" aria-label="NASTool 视频路径" placeholder="/downloads/Link/Movies/电影.mkv" @input="selected=''; check=null">
        <button :disabled="dirty" @click="browse('')">选择视频</button>
      </div>
      <div v-if="listing" class="picker">
        <button @click="listing=null">关闭</button>
        <button v-if="listing.parent!==null" @click="browse(listing.parent)">上一级</button>
        <p v-if="!listing.entries.length">没有可选视频或子目录</p>
        <button class="entry" v-for="item in listing.entries" :key="item.path" @click="item.folder ? browse(item.path) : choose(item.path)">
          {{ item.folder ? '目录 › ' : '' }}{{ listing.parent===null ? item.path : item.path.split('/').pop() }}
        </button>
      </div>
      <div v-if="check" class="result" :class="{bad:check.status!=='ok'}">
        {{ check.mapped }} · {{ check.message }} {{ check.hasSubtitle ? ' · 已有中文字幕' : '' }}
      </div>
      <input v-if="tokenRequired" type="password" v-model="token" placeholder="模拟时输入已保存的安全令牌" autocomplete="off">
      <div class="row">
        <button :disabled="dirty || !raw || busy" @click="inspect">仅检查路径</button>
        <button class="primary" :disabled="dirty || !raw || busy || (tokenRequired && !token)" @click="simulate">模拟入库并下载</button>
      </div>
    </details>
    <details :open="!!status?.history?.length">
      <summary>最近通知与任务 · 本次启动最多 20 条</summary>
      <p v-if="!status?.history?.length">暂无记录</p>
      <article v-for="(r,i) in status?.history" :key="i">
        <b :class="{bad:r.status==='failed'}">{{ r.origin }} · {{ r.message }}</b>
        <p>{{ r.time }} · {{ r.event }}</p>
        <div v-if="r.raw">原始路径　{{ r.raw }}</div>
        <div v-if="r.mapped">本机路径　{{ r.mapped }}</div>
      </article>
    </details>
  </section>
</template>
<script setup>
import {ref, computed, onMounted, onUnmounted, watch} from 'vue'
import {ElMessage} from 'element-plus'
import api from '../utils/api'
const props=defineProps({form:Object,dirty:Boolean})
const status=ref(null), listing=ref(null), raw=ref(''), selected=ref(''), check=ref(null)
const token=ref(''), busy=ref(false), error=ref(false)
const tokenRequired=computed(()=>props.form.configuredSecrets?.includes('nastoolWebhookToken'))
const problem=computed(()=>error.value || status.value?.lastRejected || status.value?.lastPush?.status==='failed')
const state=computed(()=>{
  const s=status.value
  if(error.value) return '状态读取失败'
  if(!s) return '读取中…'
  if(s.status!=='ok') return s.message
  if(problem.value) return '最近回调处理异常'
  return s.lastPush ? '已收到外部通知' : '等待首次入库通知'
})
const url='/webhook/nastool'
let timer
async function refresh(){
  try { status.value=(await api.get(url+'/test')).data; error.value=false }
  catch { error.value=true }
}
onMounted(()=>{refresh();timer=setInterval(()=>{if(!document.hidden)refresh()},10000)})
onUnmounted(()=>clearInterval(timer))
watch(()=>props.dirty,dirty=>{check.value=null;listing.value=null;token.value='';if(!dirty)refresh()})
async function browse(directory){
  try { listing.value=(await api.get(url+'/videos',{params:{directory}})).data }
  catch { ElMessage.error('目录无法读取，请确认容器挂载') }
}
function choose(path){
  selected.value=path
  const pairs=(props.form.nastoolPathMappings||'').split('\n').filter(x=>x.includes('='))
    .map(x=>x.split('=').map(v=>v.trim().replace(/\/+$/,''))).sort((a,b)=>b[1].length-a[1].length)
  const pair=pairs.find(([,to])=>path.startsWith(to+'/'))
  raw.value=pair ? pair[0]+path.slice(pair[1].length) : path
  listing.value=null
  inspect()
}
async function inspect(){
  busy.value=true
  const path=raw.value
  try {
    const {data}=await api.get(url+'/test',{params:{path}})
    if(path!==raw.value || props.dirty)return
    if(selected.value && selected.value!==data.mapped && data.status==='ok'){
      data.status='warning';data.message='映射未指向所选视频，请检查目录'
    }
    check.value=data
    return data
  } catch { ElMessage.error('检查失败') }
  finally { busy.value=false }
}
async function simulate(){
  const result=await inspect()
  if(result?.status!=='ok')return
  if(result.hasSubtitle===undefined)return ElMessage.warning('请选择单个视频')
  if(!confirm('将对以下视频执行真实字幕搜索和下载，已有中文字幕会跳过。\n'+result.mapped))return
  busy.value=true
  try{
    const {data}=await api.post(url,{type:'transfer.finished',data:{target_path:raw.value}},
      {params:{simulate:true},headers:token.value ? {'X-Webhook-Token':token.value} : {}})
    ElMessage.info(data.message)
  }catch(e){ ElMessage.error(e.response?.data?.detail || '模拟请求失败') }
  finally {token.value='';busy.value=false;refresh()}
}
</script>
<style scoped>
section{background:#f4f8fc;padding:14px;border-radius:8px;margin:12px 0}
.row{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:8px 0}
strong{color:#176544;margin-right:auto}
.bad{color:#a33d15}
p,article,span{color:#53667c;font-size:13px}
summary{color:var(--accent);cursor:pointer;margin-top:12px}
article{padding:10px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
input{flex:1;min-width:0;box-sizing:border-box;width:100%;border:1px solid #cad4e2;border-radius:6px;padding:9px}
.picker{max-height:230px;overflow:auto;padding:8px;background:white}
button.entry{display:block;text-align:left;width:100%;border:0;overflow-wrap:anywhere}
.entry:hover{background:#e3edfc}
.result{margin:10px 0}
</style>
