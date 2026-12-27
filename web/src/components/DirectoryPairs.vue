<template>
  <div class="paths">
    <div class="head"><h3>{{ plex ? 'Plex 目录' : '入库目录' }}</h3>
      <button v-if="!plex" @click="preset">填入 Link 目录</button>
    </div>
    <p>{{ plex ? '左边选字幕管理器目录，右边填 Plex 看到的目录。' : '左边填 NASTool 转移后的目录，右边选字幕管理器中对应的目录。' }} 两边相同可留空。</p>
    <div v-for="(pair,i) in rows" :key="i" class="pair">
      <label v-for="(name,j) in labels" :key="name">{{ name }}
        <input :list="j===local ? 'libraries' : undefined" :value="pair[j]" :placeholder="j===local ? '/movies' : plex ? '/media/movies' : '/downloads/Link/Movies'" @input="edit(i,j,$event.target.value)">
      </label>
      <button :aria-label="'删除第'+(i+1)+'组目录'" @click="remove(i)">删除</button>
    </div>
    <datalist id="libraries"><option v-for="(name,key) in dirs" :key="key" :value="form[key]">{{ name }}</option></datalist>
    <button @click="model = model ? model+'\n=' : '='">＋ 添加目录</button>
  </div>
</template>
<script setup>
import { computed } from 'vue'
const props=defineProps({plex:Boolean,form:Object,dirs:Object})
const model=defineModel()
const local=props.plex ? 0 : 1
const labels=props.plex ? ['字幕管理器','Plex'] : ['NASTool','字幕管理器']
const rows=computed(()=> (model.value || '').split('\n').filter(x=>x.trim()).map(line=>{
  const [from,...rest]=line.split('=')
  return [from,rest.join('=')]
}))
function write(list){ model.value=list.map(pair=>pair.join('=')).join('\n') }
function edit(i,j,value){
  const list=rows.value.map(pair=>pair.slice())
  list[i][j]=value
  write(list)
}
function remove(i){ write(rows.value.filter((_,index)=>index!==i)) }
function preset(){
  if(rows.value.length && !confirm('使用 Link 目录替换当前映射？保存前可以撤销。')) return
  const names={movieDir:'Movies',tvDir:'TVshows',animeDir:'Animas'}
  write(Object.keys(names).filter(key=>props.form[key]).map(key=>['/downloads/Link/'+names[key],props.form[key]]))
}
</script>
<style scoped>
.paths{border-top:1px solid var(--line);margin:18px 0;padding-top:12px}
.head,.pair{display:flex;align-items:center;justify-content:space-between;gap:10px}
.pair{align-items:end;margin-bottom:12px}
label{flex:1;min-width:0;font-size:13px}
input{display:block;box-sizing:border-box;width:100%;padding:9px;border:1px solid #cad4e2;border-radius:6px;margin-top:4px}
p{font-size:13px;color:#5c6b80;margin:6px 0 12px}
@media(max-width:600px){.pair{display:grid;grid-template-columns:1fr auto}.pair label:first-child{grid-column:1/-1}}
</style>
