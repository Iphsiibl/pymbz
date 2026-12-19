<script setup>
import { computed } from 'vue'
import { modules, profile, request } from './admin'
import Icon from '@/components/Icon.vue'
import { useRequest } from '@/composables/useRequest'
import RequestState from '@/components/RequestState.vue'
const { data, loading, error, retry } = useRequest(
  () => null,
  () => request('summary'),
)
const cards = computed(() => {
  const { courses, leads, questions, conversations } = data.value || {}
  return {
    courses: courses && ['已展示 ' + courses.listed + ' 门', courses.listed],
    questions: questions && ['已上架 ' + questions.active + ' 道', questions.active],
    leads: leads && ['待跟进 ' + leads.pending + ' 条', leads.pending],
    conversations: conversations && [
      '售前咨询 ' + conversations.sales + ' 组',
      conversations.sales,
    ],
  }
})
// unmatched 没有概览汇总，只出现在菜单里，避免按 modules 渲染时取到空数据。
const panels = computed(() => profile.modules.filter((name) => data.value?.[name] && cards.value[name]))
</script>
<template>
  <section class="stack">
    <div class="line spread">
      <h1>运营概览</h1>
      <button class="text-link" :disabled="loading" @click="retry">刷新数据</button>
    </div>
    <template v-if="data">
      <div class="metrics">
        <RouterLink
          v-for="name in panels"
          :key="name"
          class="panel metric"
          :to="'/admin/' + name"
        >
          <div class="line spread">
            <span>{{ modules[name][0] }}</span
            ><Icon :name="modules[name][1]" />
          </div>
          <strong>{{ data[name].total }}</strong>
          <small>{{ cards[name][0] }}</small>
          <progress
            :value="cards[name][1]"
            :max="data[name].total || 1"
            :aria-label="cards[name][0]"
          />
        </RouterLink>
      </div>
      <section class="panel tasks">
        <h2>工作入口</h2>
        <RouterLink v-if="data.leads" to="/admin/leads?status=new"
          ><Icon name="user" />
          <div>
            <b>跟进新线索</b>
            <p>{{ data.leads.pending }} 条待跟进，{{ data.leads.following }} 条跟进中</p>
          </div>
          <Icon name="next"
        /></RouterLink>
        <RouterLink v-if="data.courses" to="/admin/courses"
          ><Icon name="book" />
          <div>
            <b>核对教学资料</b>
            <p>查看课程目录和 {{ data.courses.lessons }} 节有正文的课件</p>
          </div>
          <Icon name="next"
        /></RouterLink>
        <RouterLink v-if="data.questions" to="/admin/questions?status=active"
          ><Icon name="note" />
          <div>
            <b>检查已上架题目</b>
            <p>按来源和题型核对题干，调整题目状态</p>
          </div>
          <Icon name="next"
        /></RouterLink>
        <RouterLink v-if="data.conversations" to="/admin/conversations"
          ><Icon name="chat" />
          <div>
            <b>抽检对话质量</b>
            <p>回看问题、回复与可用的来源信息</p>
          </div>
          <Icon name="next"
        /></RouterLink>
      </section>
    </template>
    <RequestState v-else :loading="loading" :error="error" @retry="retry" />
  </section>
</template>
