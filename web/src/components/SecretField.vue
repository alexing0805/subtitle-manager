<template>
  <div class="secret">
    <label>{{ label }}
      <input type="password" autocomplete="new-password" :value="value ?? ''"
        :placeholder="value === '' && configured ? '保存后清除' : configured ? '已配置，输入新值可替换' : '未配置'"
        @input="value = $event.target.value.trim() || null">
    </label>
    <button v-if="configured" type="button" @click="value = value === '' ? null : ''">
      {{ value === '' ? '撤销清除' : '清除' }}
    </button>
    <slot />
  </div>
</template>
<script setup>
defineProps({ label: String, configured: Boolean })
const value = defineModel()
</script>
<style scoped>
.secret{display:flex;align-items:end;gap:10px;margin:14px 0}
label{flex:1;min-width:0}
input{box-sizing:border-box;display:block;width:100%;margin-top:6px;border:1px solid #cad4e2;border-radius:6px;padding:9px 11px;font:inherit}
</style>
