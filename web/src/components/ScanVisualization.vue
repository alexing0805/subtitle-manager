<template>
  <el-dialog :model-value="visible" :title="title" width="480px"
    :close-on-click-modal="false" @update:model-value="$emit('update:visible', $event)">
    <el-progress :percentage="Math.max(0, Math.min(100, Math.round(status.progress || 0)))" />
    <p>{{ status.message }}</p>
    <p>{{ status.currentPath }}</p>
    <p>已扫描 {{ status.scannedDirectories || 0 }} 个目录，发现 {{ status.totalDiscoveredMedia || 0 }} 个媒体，已处理 {{ status.processedFiles || 0 }} 个文件。</p>
  </el-dialog>
</template>

<script setup>
import { ElDialog, ElProgress } from 'element-plus'
import 'element-plus/es/components/dialog/style/css'
import 'element-plus/es/components/progress/style/css'

defineProps({ visible: Boolean, title: String, status: { type: Object, required: true } })
defineEmits(['update:visible'])
</script>
