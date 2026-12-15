<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { fetchVip } from '@/api/vip'
import { notifyAccessChanged, useEntitlementExpiry } from '@/composables/useEntitlementExpiry'
import { fetchPurchaseStatus, purchaseCourse, cancelPurchase } from '@/api/me'
import { courseActionState, isActivePurchase } from '@/utils/courses'
import { useRequest } from '@/composables/useRequest'
import Icon from './Icon.vue'

const props = defineProps({ course: Object, hasLessons: Boolean })
const auth = useAuthStore()
const route = useRoute(),
  router = useRouter()
const id = props.course.courseId
const show = ref(false),
  submitting = ref(false)
const { data, loading, error, retry } = useRequest(
  () => auth.token,
  async (token) => {
    if (!token) return null
    const result = await fetchPurchaseStatus(id)
    if (
      result?.courseId !== id ||
      typeof result.purchased !== 'boolean' ||
      result.purchased !== isActivePurchase(result, id)
    )
      throw new Error('购课状态异常')
    return result
  },
)
const owned = computed(() => isActivePurchase(data.value, id))
const { data: vip, loading: vipLoading, error: vipError, retry: refreshVip } = useRequest(
  () => auth.token,
  token => token ? fetchVip() : null,
)
const state = computed(() => courseActionState({
  owned: owned.value,
  loading: loading.value,
  error: error.value,
  vipLoading: vipLoading.value,
  vipError: vipError.value,
  vipActive: vip.value?.current?.active === true,
}))
function refreshAccess() {
  // 另一标签页改变权益时，原确认框不能从购买变成退课，或反过来。
  show.value = false
  refreshVip()
  retry()
}
useEntitlementExpiry(() => vip.value?.current && {
  active: true,
  expiresAt: vip.value.current.periodEnd,
  serverTime: vip.value.serverTime,
}, refreshAccess)
function confirm() {
  if (!auth.isLoggedIn) return router.push({ path: '/login', query: { redirect: route.fullPath } })
  show.value = true
}
async function submit() {
  if (!show.value || submitting.value || state.value === 'loading' || state.value === 'error') return
  submitting.value = true
  const cancelling = owned.value
  try {
    const result = await (cancelling ? cancelPurchase(id) : purchaseCourse(id))
    const valid = cancelling
      ? result?.courseId === id && result.purchased === false && result.status === 'cancelled'
      : isActivePurchase(result, id)
    if (valid) {
      data.value = result
      notifyAccessChanged()
      refreshVip()
      ElMessage.success(cancelling ? '已退课，原学习记录保留' : '已加入我的课程')
    } else {
      ElMessage.warning('正在重新确认购课状态')
      retry()
    }
  } catch {
    // 超时也可能已经写入，重新查询后再允许操作。
    retry()
  } finally {
    show.value = false
    submitting.value = false
  }
}
</script>
<template>
  <div class="line">
    <span v-if="state === 'loading'" class="muted">正在查询学习权限…</span>
    <button v-else-if="state === 'error'" class="action secondary" @click="refreshAccess">重新查询学习权限</button>
    <template v-else-if="state === 'learn'">
      <RouterLink class="action" :to="{ name: 'learn', params: { courseId: id } }"
        >进入学习<Icon name="arrow"
      /></RouterLink>
      <RouterLink class="action secondary" to="/my-courses">我的课程</RouterLink>
      <button v-if="owned" class="text-link" @click="confirm">退课</button>
      <template v-else>
        <RouterLink class="text-link" to="/vip">VIP 畅学中</RouterLink>
        <button class="text-link" @click="confirm">单独购买</button>
      </template>
    </template>
    <template v-else>
      <button class="action" data-testid="purchase-button" @click="confirm">
        {{ auth.isLoggedIn ? '购买本课程' : '登录后购买' }}<Icon name="arrow" />
      </button>
      <span class="muted">单课购买 · 演示环境不扣费</span>
      <RouterLink class="text-link" to="/vip">开通 VIP，畅学全站 →</RouterLink>
    </template>
  </div>
  <el-dialog
    v-model="show"
    :title="owned ? '确认退课' : '确认购买单门课程'"
    width="min(440px,92vw)"
    align-center
    :close-on-click-modal="false"
    :show-close="!submitting"
    :close-on-press-escape="!submitting"
  >
    <h3>{{ course.title }}</h3>
    <p v-if="owned">退课后将移除单课权益，学习进度与练习记录会保留。有效期内仍可通过 VIP 学习。</p>
    <template v-else>
      <p>确认后，系统将为当前账号记录本课程的购买信息，并开通学习权限。</p>
      <p>
        {{
          hasLessons
            ? '当前可阅读课时摘要、记录笔记，暂不提供视频。'
            : '当前仅提供课程概览和学习笔记，章节内容与视频暂未上线。'
        }}
      </p>
    </template>
    <div class="notice">
      当前为演示环境，未接入订单和支付服务。此操作不会生成订单，也不涉及扣款或退款。
    </div>
    <template #footer
      ><div class="line">
        <button class="action secondary" :disabled="submitting" @click="show = false">取消</button>
        <button class="action" :disabled="submitting" @click="submit">
          {{ submitting ? '处理中…' : owned ? '确认退课' : '确认开通课程' }}
        </button>
      </div></template
    >
  </el-dialog>
</template>
<style scoped>
.muted {
  font-size: 13px;
}
.el-dialog p {
  margin: 14px 0;
  line-height: 1.8;
}
</style>
