import { createApp } from 'vue'
import { createPinia } from 'pinia'
import 'element-plus/theme-chalk/base.css'
import 'element-plus/theme-chalk/el-message.css'
import './styles/theme.css'
import './styles/tools.css'
import App from './App.vue'
import router from './router'

const app = createApp(App)
app.use(createPinia()).use(router).mount('#app')

// 另一标签页切换账号时，重新鉴权，避免沿用上一位学员的页面和笔记。
window.addEventListener('storage', (event) => {
  if (event.key === 'mbz_token' || event.key === null) window.location.reload()
})
