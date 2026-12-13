<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRequest } from '@/composables/useRequest'
import RequestState from '@/components/RequestState.vue'
import { modules, request, states, kinds, follow, sources, time } from './admin'
import { duration } from '@/utils/courses'
const props = defineProps({ row: Object, area: String })
const emit = defineEmits(['close', 'saved'])
const row = props.row
const address =
  props.area === 'conversations'
    ? 'conversations/by-message/' + encodeURIComponent(row.conversationKey)
    : props.area + '/' + encodeURIComponent(row.id)
const page = ref(1)
const { data, loading, error, retry } = useRequest(page, (n) => {
  if (props.area === 'courses') return request(address)
  if (props.area === 'conversations') return request(address, { source: row.source, page: n })
  return row
})
const status = ref(row.status),
  remark = ref(row.remark || ''),
  busy = ref(false),
  failure = ref('')
async function save() {
  if (busy.value) return
  const payload = { status: status.value }
  if (props.area === 'leads' && remark.value !== (row.remark || '')) payload.remark = remark.value
  busy.value = true
  try {
    await request(address, payload, 'patch')
    ElMessage.success('变更已保存')
    emit('saved')
  } catch (e) {
    failure.value = e.message
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <el-drawer
    :model-value="true"
    class="admin-detail"
    size="min(94vw,580px)"
    :title="modules[area][0] + ' · 详情'"
    :close-on-click-modal="!busy"
    :close-on-press-escape="!busy"
    :show-close="!busy"
    @closed="emit('close')"
  >
    <div class="detail-body stack">
      <small class="muted">{{ row.id }}</small>
      <RequestState v-if="loading || error" :loading="loading" :error="error" @retry="retry" />
      <template v-else-if="area === 'courses'">
        <h2>{{ row.title }}</h2>
        <p>{{ data.description || '暂未提供介绍' }}</p>
        <h3>章节与课件 · 只读</h3>
        <p v-if="!data.chapters.length">暂未导入章节</p>
        <section v-for="(chapter, i) in data.chapters" :key="i" class="block">
          <h4>{{ chapter.title }}</h4>
          <pre v-if="chapter.content">{{ chapter.content }}</pre>
          <details v-for="lesson in chapter.lessons" :key="lesson.id">
            <summary>{{ lesson.title }} · {{ duration(lesson.seconds) || '时长未填' }}</summary>
            <small>{{ lesson.id }}</small>
            <p>{{ lesson.summary || '缺少考试摘要' }}</p>
            <pre>{{ lesson.content || '缺少练习课件' }}</pre>
          </details>
        </section>
      </template>
      <template v-else-if="area === 'questions'">
        <h3>{{ row.courseTitle || '未关联课程' }} · {{ kinds[row.type] }}</h3>
        <small>来源视频 {{ row.videoId || '未关联' }}</small>
        <p v-if="row.content.scenario">{{ row.content.scenario }}</p>
        <p>{{ row.content.stem }}</p>
        <pre v-if="row.content.code || row.content.codeSnippet">{{
          row.content.code || row.content.codeSnippet
        }}</pre>
        <div v-for="opt in row.content.options" :key="opt.label" class="block">
          {{ opt.label }} {{ opt.text || opt.content }}
        </div>
        <label
          >题目状态<select v-model="status" class="field">
            <option v-for="(label, key) in states" :key="key" :value="key">{{ label }}</option>
          </select></label
        >
        <p class="muted">下架仅更新题目状态，保留历史试卷和作答。</p>
      </template>
      <template v-else-if="area === 'leads'">
        <h2>{{ row.direction || '未填写方向' }}</h2>
        <div class="block">
          <p>手机　{{ row.phone || '未提供' }}</p>
          <p>微信　{{ row.wechat || '未提供' }}</p>
          <p>来源　{{ row.source }} · {{ row.vip ? '已报 VIP' : '未报 VIP' }}</p>
          <p>留资时间　{{ time(row.createdAt) }}</p>
        </div>
        <label
          >跟进状态<select v-model="status" class="field">
            <option v-for="(label, key) in follow" :key="key" :value="key">{{ label }}</option>
          </select></label
        >
        <label
          >备注<textarea
            v-model="remark"
            maxlength="1000"
            class="field"
            rows="5"
            placeholder="记录沟通结果与下一步安排"
          />
        </label>
      </template>
      <template v-else>
        <h3>{{ sources[row.source] }} · {{ row.userId || '访客' }}</h3>
        <section v-for="msg in data.items" :key="msg.id" class="block">
          <small>{{ msg.role === 'user' ? '用户' : '助手' }} · {{ time(msg.createdAt) }}</small>
          <p>{{ msg.text }}</p>
          <details v-if="msg.sources?.length">
            <summary>查看引用来源</summary>
            <pre>{{ JSON.stringify(msg.sources, null, 2) }}</pre>
          </details>
        </section>
        <div v-if="data.total > data.pageSize" class="line spread">
          <button class="text-link" :disabled="page === 1" @click="page--">更早的消息</button>
          <button class="text-link" :disabled="page * data.pageSize >= data.total" @click="page++">
            后续消息
          </button>
        </div>
      </template>
      <div v-if="failure" class="notice" role="alert">{{ failure }}</div>
      <button
        v-if="row.status"
        class="action"
        :disabled="busy || (status === row.status && remark === (row.remark || ''))"
        @click="save"
      >
        {{ busy ? '保存中…' : '保存变更' }}
      </button>
    </div>
  </el-drawer>
</template>
