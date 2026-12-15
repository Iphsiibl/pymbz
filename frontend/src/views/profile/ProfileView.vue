<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { fetchMyProfile, fetchStudentAnalytics } from '@/api/me'
import { useRequest } from '@/composables/useRequest'
import { useAuthStore } from '@/stores/auth'
import { useAvatarStore } from '@/stores/avatar'
import AvatarPicker from './AvatarPicker.vue'
import MyNotes from './MyNotes.vue'
import StudyLinks from '@/components/StudyLinks.vue'
import RequestState from '@/components/RequestState.vue'
const router = useRouter(),
  auth = useAuthStore()
const badge = useAvatarStore()
const { data, loading, error, retry } = useRequest(
  () => auth.studentId,
  () => fetchMyProfile(),
)
const {
  data: analytics,
  error: statsError,
  retry: refreshStats,
} = useRequest(() => auth.studentId, fetchStudentAnalytics)
const periods = [
  ['day', '今日'],
  ['week', '本周'],
  ['month', '本月'],
  ['quarter', '本季度'],
]
const verifying = ref(false),
  message = ref('')
async function verify() {
  verifying.value = true
  try {
    const profile = await fetchMyProfile()
    data.value = profile
    badge.refresh()
    message.value = '登录状态正常'
    refreshStats()
  } catch {
    message.value = '暂时无法验证，请重试'
  } finally {
    verifying.value = false
  }
}
function logout() {
  auth.logout()
  router.replace('/login')
}
</script>
<template>
  <div class="page shell stack">
    <div class="line spread">
      <h1>个人中心</h1>
      <RouterLink class="action" to="/my-courses">我的课程</RouterLink>
    </div>
    <StudyLinks />
    <div v-if="data" class="profile">
      <section class="panel stack">
        <AvatarPicker :key="auth.studentId">
          <h2>{{ data.displayName || '码帮智学员' }}</h2>
          <RouterLink class="text-link" to="/vip">{{ badge.isVip ? 'VIP 会员 · 管理订阅' : '普通学员 · 开通 VIP' }} →</RouterLink>
        </AvatarPicker>
        <dl>
          <template
            v-for="[label, value] in [
              ['学员编号', data.accountId || data.studentId],
              ['手机号', data.mobile],
              ['班级', data.classId],
              ['学校', data.school],
              ['学号', data.sid],
              ['累计登录', data.loginTimes],
              ['上次登录', data.lastLoginAt?.slice(0, 10)],
              ['最近学习', data.learning?.lastActiveAt?.slice(0, 10)],
              ['资料更新', (badge.updatedAt || data.updatedAt)?.slice(0, 10)],
            ]"
            :key="label"
          >
            <dt>{{ label }}</dt>
            <dd>{{ value ?? '未填写' }}</dd>
          </template>
        </dl>
        <div class="line">
          <button class="action secondary" :disabled="verifying" @click="verify">
            验证登录状态
          </button>
          <button class="text-link" @click="logout">退出登录</button>
        </div>
        <small role="status">{{ message }}</small>
      </section>
      <div class="stack">
        <section class="panel stack">
          <h2>学习时长</h2>
          <div class="periods">
            <div v-for="[key, label] in periods" :key="key">
              {{ label }}<br /><b>{{
                Math.floor((data.learning?.[key + 'StudySeconds'] || 0) / 60)
              }}</b>
              分钟
            </div>
          </div>
        </section>
        <section class="panel stack">
          <div class="line spread">
            <h2>学情摘要</h2>
            <RouterLink to="/analytics" class="text-link accent">查看分析</RouterLink>
          </div>
          <dl v-if="analytics?.profile">
            <dt>已学课时</dt>
            <dd>
              {{ analytics.profile.completedVideoCount }} / {{ analytics.profile.totalVideoCount }}
            </dd>
            <dt>综合正确率</dt>
            <dd>
              {{
                analytics.profile.overallAccuracy == null
                  ? '暂无'
                  : Math.round(analytics.profile.overallAccuracy * 100) + '%'
              }}
            </dd>
            <dt>主观题均分</dt>
            <dd>{{ analytics.profile.subjectiveAvgScore ?? '暂无' }}</dd>
          </dl>
          <button class="text-link" v-else-if="statsError" @click="refreshStats">
            重新加载学情
          </button>
          <p class="notice" v-if="analytics?.weakPoints?.[0]?.advice">
            {{ analytics.weakPoints[0].advice }}
          </p>
        </section>
      </div>
    </div>
    <RequestState v-else :loading="loading" :error="error" @retry="retry" />
    <MyNotes v-if="data" />
  </div>
</template>
<style scoped>
.profile {
  display: grid;
  grid-template-columns: 2fr 3fr;
  gap: var(--gap);
  align-items: start;
}
dl {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 12px;
  margin: 0;
}
dt {
  color: var(--mbz-muted);
}
dd {
  text-align: right;
  margin: 0;
  overflow-wrap: anywhere;
}
.periods {
  display: grid;
  gap: 10px;
  grid-template-columns: repeat(4, 1fr);
}
.periods div {
  background: var(--mbz-brand-soft);
  border-radius: 12px;
  padding: 15px;
  font-size: 14px;
}
b {
  font-size: 23px;
  color: var(--mbz-brand-dark);
}
@media (max-width: 950px) {
  .profile {
    grid-template-columns: 100%;
  }
}
@media (max-width: 600px) {
  .periods {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
