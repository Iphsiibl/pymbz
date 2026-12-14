<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useRequest } from '@/composables/useRequest'
import { readRecordQuery } from '@/utils/recordQuery'
import RequestState from '@/components/RequestState.vue'
import Icon from '@/components/Icon.vue'
import Details from './Details.vue'
import { modules, request, profile, kinds, follow, states, sources, missed, time } from './admin'
const props = defineProps({ area: String })
const route = useRoute()
const router = useRouter()
const headings = {
  courses: ['课程名称', '方向 / 岗位', '目录课时', '展示状态'],
  questions: ['题目', '来源课程', '题型', '状态'],
  leads: ['联系方式', '意向方向', '更新时间', '跟进状态'],
  conversations: ['会话编号', '来源', '最近消息', '消息数'],
  unmatched: ['用户原话', '出现次数', '没接住的原因', '最近一次'],
}
const statusOptions = computed(() => (props.area === 'questions' ? states : follow))
// 只把已提交的筛选条件放进路由，翻页、前进后退和侧栏导航共享同一份状态。
const fields = {
  courses: { direction: true, subject: true },
  questions: { kind: kinds, status: states },
  leads: { source: true, status: follow, vip: { true: true, false: true } },
  conversations: { source: profile.value.role === 'admin' && sources, start: true, end: true },
  unmatched: {},
}[props.area]
const params = computed(() => readRecordQuery(fields, route.query))
const form = ref({})
const selected = ref(null)
watch(
  params,
  ({ page, ...filters }) => {
    form.value = filters
    selected.value = null
  },
  { immediate: true },
)
const { data, loading, error, retry } = useRequest(params, (query) => request(props.area, query))
function navigate(values, replace = false) {
  const { page, ...query } = readRecordQuery(fields, values)
  if (page > 1) query.page = String(page)
  return replace ? router.replace({ query }) : router.push({ query })
}
function filter() {
  navigate(form.value)
}
function reset() {
  form.value = {}
  navigate({})
}
function turn(step) {
  navigate({ ...params.value, page: params.value.page + step })
}
function saved() {
  selected.value = null
  retry()
}
// 仅在更新状态后当前页确实为空时回到最后一页，修改备注不应意外跳页。
watch(data, (result) => {
  if (!result || result.items.length || result.page === 1) return
  navigate({ ...params.value, page: Math.max(1, Math.ceil(result.total / result.pageSize)) }, true)
})
</script>
<template>
  <section class="stack">
    <div class="line spread">
      <h1>{{ modules[area][0] }}</h1>
      <button class="text-link" @click="retry">刷新列表</button>
    </div>
    <section class="panel records">
      <form class="filters" @submit.prevent="filter">
        <input
          type="search"
          class="field"
          :aria-label="modules[area][2]"
          :placeholder="modules[area][2]"
          v-model.trim="form.q"
          maxlength="120"
        />
        <template v-if="area === 'courses'">
          <input class="field" placeholder="方向" aria-label="方向" v-model.trim="form.direction" />
          <input
            class="field"
            placeholder="岗位 / 分类"
            aria-label="岗位或分类"
            v-model.trim="form.subject"
          />
        </template>
        <select v-if="area === 'questions'" class="field" aria-label="题型" v-model="form.kind">
          <option :value="undefined">全部题型</option>
          <option v-for="(label, key) in kinds" :key="key" :value="key">{{ label }}</option>
        </select>
        <template v-if="area === 'leads'">
          <input
            class="field"
            aria-label="线索来源"
            placeholder="来源标识"
            v-model.trim="form.source"
          />
          <select class="field" aria-label="是否已报 VIP" v-model="form.vip">
            <option :value="undefined">全部 VIP 状态</option>
            <option value="true">已报 VIP</option>
            <option value="false">未报 VIP</option>
          </select>
        </template>
        <select
          v-if="['questions', 'leads'].includes(area)"
          class="field"
          aria-label="状态"
          v-model="form.status"
        >
          <option :value="undefined">全部状态</option>
          <option v-for="(label, key) in statusOptions" :key="key" :value="key">{{ label }}</option>
        </select>
        <template v-if="area === 'conversations'">
          <select
            v-if="profile.role === 'admin'"
            class="field"
            aria-label="会话来源"
            v-model="form.source"
          >
            <option :value="undefined">全部来源</option>
            <option v-for="(label, key) in sources" :key="key" :value="key">{{ label }}</option>
          </select>
          <input
            type="date"
            class="field"
            aria-label="开始日期"
            v-model="form.start"
            :max="form.end"
          />
          <input
            type="date"
            class="field"
            aria-label="结束日期"
            v-model="form.end"
            :min="form.start"
          />
        </template>
        <button class="action"><Icon name="search" :size="16" />查询</button>
        <button type="button" class="text-link" @click="reset">重置</button>
      </form>
      <template v-if="data?.items.length">
        <div class="scroll">
          <table>
            <thead>
              <tr>
                <th v-for="label in headings[area]" :key="label">{{ label }}</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in data.items"
                :key="row.conversationKey || row.id"
                @click="area !== 'unmatched' && (selected = row)"
              >
                <template v-if="area === 'courses'">
                  <td>{{ row.title }}</td>
                  <td>{{ [row.direction, row.subject].filter(Boolean).join(' / ') || '—' }}</td>
                  <td>{{ row.lessonNum ?? '—' }}</td>
                  <td>
                    <span class="tag" :class="{ off: !row.listed }">{{
                      row.listed ? '展示中' : '未展示'
                    }}</span>
                  </td>
                </template>
                <template v-if="area === 'questions'">
                  <td>{{ row.content.stem || row.content.scenario || row.id }}</td>
                  <td>{{ row.courseTitle || '—' }}</td>
                  <td>{{ kinds[row.type] }}</td>
                  <td>
                    <span class="tag" :class="{ off: row.status !== 'active' }">{{
                      states[row.status]
                    }}</span>
                  </td>
                </template>
                <template v-if="area === 'leads'">
                  <td>{{ row.phone || row.wechat || '—' }}</td>
                  <td>{{ row.direction || '未填写' }}</td>
                  <td>{{ time(row.updatedAt) }}</td>
                  <td>
                    <span class="tag" :class="row.status">{{ follow[row.status] }}</span>
                  </td>
                </template>
                <template v-if="area === 'conversations'">
                  <td>{{ row.id }}</td>
                  <td>{{ sources[row.source] }}</td>
                  <td>{{ time(row.updatedAt) }}</td>
                  <td>{{ row.count }} 条</td>
                </template>
                <template v-if="area === 'unmatched'">
                  <td>{{ row.query }}</td>
                  <td>{{ row.count }} 次</td>
                  <td>
                    <span class="tag">{{ missed[row.action] || row.action }}</span>
                  </td>
                  <td>{{ time(row.lastAt) }}</td>
                </template>
                <td>
                  <button
                    v-if="area !== 'unmatched'"
                    class="text-link accent"
                    @click.stop="selected = row"
                  >
                    {{ area === 'leads' ? '跟进' : '查看' }}<Icon name="next" :size="14" />
                  </button>
                  <span v-else class="muted">{{ row.level1 || '方向未识别' }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="pages line spread">
          <span>共 {{ data.total }} 条</span>
          <div class="line">
            <button class="text-link" :disabled="data.page <= 1" @click="turn(-1)">上一页</button>
            {{ data.page }} / {{ Math.ceil(data.total / data.pageSize) }}
            <button
              class="text-link"
              :disabled="data.page * data.pageSize >= data.total"
              @click="turn(1)"
            >
              下一页
            </button>
          </div>
        </div>
      </template>
      <RequestState
        v-else
        :loading="loading"
        :error="error"
        empty="暂无符合条件的记录"
        @retry="retry"
      >
        <button class="text-link accent" @click="reset">查看全部</button>
      </RequestState>
    </section>
    <Details v-if="selected" :area="area" :row="selected" @close="selected = null" @saved="saved" />
  </section>
</template>
