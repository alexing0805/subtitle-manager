<template>
  <nav aria-label="主导航">
    <strong class="brand">字幕管理器</strong>
    <router-link v-for="item in pages" :key="item.path" :to="item.path">
      {{ item.label }}
    </router-link>
  </nav>
  <main><router-view :key="$route.path" /></main>
</template>

<script setup>
import { useRouter } from 'vue-router'
const pages = useRouter().options.routes
</script>
