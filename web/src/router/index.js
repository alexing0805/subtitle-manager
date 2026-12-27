import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'Dashboard',
    label: '概览',
    component: () => import('../views/Dashboard.vue')
  },
  {
    path: '/movies',
    name: 'Movies',
    label: '电影',
    component: () => import('../views/Movies.vue')
  },
  {
    path: '/tvshows',
    name: 'TVShows',
    label: '电视剧',
    props: { anime: false },
    component: () => import('../views/Series.vue')
  },
  {
    path: '/anime',
    name: 'Anime',
    label: '动漫',
    props: { anime: true },
    component: () => import('../views/Series.vue')
  },
  {
    path: '/batch-upload',
    name: 'BatchUpload',
    label: '批量上传',
    component: () => import('../views/BatchUpload.vue')
  },
  {
    path: '/settings',
    name: 'Settings',
    label: '设置',
    component: () => import('../views/Settings.vue')
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router
