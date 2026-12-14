<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import Icon from '@/components/Icon.vue'
import { useAuthStore } from '@/stores/auth'
import { useAvatarStore } from '@/stores/avatar'
import { useRequest } from '@/composables/useRequest'
import { notifyAccessChanged, useEntitlementExpiry } from '@/composables/useEntitlementExpiry'
import { fetchPlans, fetchVip, subscribe, stopRenewal, cancelTestMembership } from '@/api/vip'
import VipPass from './VipPass.vue'
import PlanCard from './PlanCard.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const avatar = useAvatarStore()
const pending = ref('')
const confirmCancel = ref(false)
const { data, loading, error, retry } = useRequest(
  () => auth.token,
  async (token) => {
    const [catalog, membership] = await Promise.all([fetchPlans(), token ? fetchVip() : null])
    if (catalog.mode !== 'test') throw new Error('订阅模式不可用')
    return { plans: catalog.plans, membership }
  },
)
const current = computed(() => data.value?.membership?.current)
const lastPlan = computed(() => data.value?.membership?.history[0])
useEntitlementExpiry(() => current.value && {
  active: true,
  expiresAt: current.value.periodEnd,
  serverTime: data.value.membership.serverTime,
}, () => {
  confirmCancel.value = false
  retry()
})
const monthly = computed(() => data.value?.plans.find((p) => p.code === 'month')?.priceFen)
const when = (value) => value?.slice(0, 16).replace('T', ' ')
watch(
  () => auth.token,
  () => {
    confirmCancel.value = false
  },
)
async function change(plan, endNow = false) {
  if (pending.value) return
  if (!auth.isLoggedIn) {
    return router.push({ path: '/login', query: { redirect: '/vip?plan=' + plan.code } })
  }
  const snapshot = data.value
  pending.value = plan?.code || (endNow ? 'end' : 'cancel')
  try {
    const result = plan ? await subscribe(plan.code) : endNow
      ? await cancelTestMembership(current.value.id) : await stopRenewal(current.value.id)
    if (snapshot !== data.value) return
    snapshot.membership = result
    avatar.syncMembership(result)
    notifyAccessChanged()
    ElMessage.success(plan ? '测试 VIP 已开通，未扣款' : endNow ? '已取消测试会员，可重新开通' : '已取消连续订阅，当期权益保留至到期')
  } catch {
    retry()
  } finally {
    pending.value = ''
    confirmCancel.value = false
  }
}
</script>

<template>
  <div class="vip">
    <div class="shell">
      <section class="intro">
        <div>
          <div class="eyebrow"><span></span> 码帮智 VIP <i>/</i> MEMBERSHIP</div>
          <h1>一张会员卡，<em>畅学全站</em></h1>
          <p>自由切换技术方向，按自己的节奏学习每一门课。</p>
          <div class="features">
            <span><Icon name="book" />全站课程</span>
            <span><Icon name="lesson" />不限次观看</span>
            <span><Icon name="sparkle" />新课同步享</span>
          </div>
        </div>
        <VipPass class="art" />
      </section>
      <section v-if="current" class="membership line spread" aria-live="polite">
        <div>
          <strong>{{ current.planName }} · 生效中</strong>
          <p>
            {{
              current.autoRenew
                ? '下次模拟续订'
                : current.cancelledAt
                  ? '已取消续订，权益截至'
                  : '权益截至'
            }}
            {{ when(current.periodEnd) }}（北京时间）
          </p>
        </div>
        <div class="line">
          <button v-if="current.autoRenew" :disabled="!!pending" class="link" @click="confirmCancel = true">
            取消续订
          </button>
          <button class="end-test" :disabled="!!pending" @click="change(null, true)">
            {{ pending === 'end' ? '正在取消…' : '立即取消会员（测试）' }}
          </button>
          <RouterLink class="gold" to="/courses">去选课 <Icon name="arrow" /></RouterLink>
        </div>
        <small class="test-note">立即取消会结束当前 VIP 权益，单独购买的课程和学习记录将保留。</small>
      </section>
      <div v-if="!current && lastPlan && lastPlan.cancelledAt === lastPlan.periodEnd" class="footnote" role="status">
        测试会员已取消，可重新选择任一方案开通。
      </div>
      <div class="heading line spread">
        <h2>选择会员方案</h2>
        <span class="trial">测试订阅 · 开通不扣款</span>
      </div>
      <div v-if="loading" class="state" role="status">正在加载会员方案…</div>
      <div v-else-if="error || !data?.plans.length" class="state">
        {{ error ? '暂时无法获取会员方案' : '暂无可订购的方案' }}
        <button class="link" @click="retry">重新加载</button>
      </div>
      <div v-else class="plans">
        <PlanCard
          v-for="plan in data.plans"
          :key="plan.code"
          :plan="plan"
          :monthly="monthly"
          :active="current?.planCode"
          :busy="pending"
          :selected="route.query.plan === plan.code"
          :logged-in="auth.isLoggedIn"
          @choose="change(plan)"
        />
      </div>
      <div class="footnote">
        所有方案均可学习站内已发布课程。连续包月按自然月模拟续订，可随时取消。
      </div>
      <details v-if="data?.membership?.history.length" class="history">
        <summary>我的订阅记录</summary>
        <div v-for="item in data.membership.history" :key="item.id" class="line spread record">
          <span>{{ item.planName }} · 测试开通</span>
          <span>{{ when(item.startedAt) }} 至 {{ when(item.periodEnd) }}</span>
          <span>{{ item.active ? (item.autoRenew ? '连续订阅中' : '生效中') : item.cancelledAt === item.periodEnd ? '已取消' : '已到期' }}</span>
        </div>
      </details>
      <section class="faq">
        <h2>常见问题</h2>
        <details>
          <summary>VIP 能观看哪些内容？</summary>
          <p>
            有效期内可学习所有已发布课程，并使用有出题资料的课程进行练习和考试。每日次数限制不变。会员到期后，已购课程、学习进度与历史作答仍会保留。演示播放器不含正式视频。
          </p>
        </details>
        <details>
          <summary>会员到期后，买过的课程还能学吗？</summary>
          <p>单独购买的课程仍可继续学习。VIP 到期不会清除学习记录，也不会自动购买单课。</p>
        </details>
        <details>
          <summary>连续包月怎样续订和取消？</summary>
          <p>
            每月按开通日延续，遇到短月则取当月最后一天。在本页点击「取消续订」后，当前周期仍可使用。测试阶段不绑定支付方式，不实际扣款。
          </p>
        </details>
      </section>
    </div>
  </div>
  <el-dialog v-model="confirmCancel" title="取消连续订阅？" width="min(420px,92vw)" align-center>
    取消后仍可学习至 {{ when(current?.periodEnd) }}，之后不再自动延续。
    <template #footer>
      <button class="text-link" @click="confirmCancel = false">保留订阅</button>
      <button class="action" style="margin-left: 18px" :disabled="!!pending" @click="change(null)">
        确认取消
      </button>
    </template>
  </el-dialog>
</template>
<style scoped src="./vip.css"></style>
