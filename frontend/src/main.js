import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import './styles/theme.css'

import App from './App.vue'
import router from './router'

// 前端骨架由组长维护（决策 P-02）。
createApp(App).use(createPinia()).use(router).use(ElementPlus).mount('#app')
