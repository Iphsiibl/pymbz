<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { fetchConversations, fetchConversation, fetchLead, fetchLeads, updateLead } from '@/api/sales'

/**
 * 销售线索后台 —— 负责人：组员 2
 *
 * 入口：/chat?admin=1（v1.0 无鉴权，决策 P-04；不新增路由，避免改组长的 router 表）
 * 数据：GET /api/v1/sales/leads、/leads/{id}、/conversations、/conversations/{id}，
 *       PATCH /leads/{id}（FR-028，契约外接口）
 * 说明：线索列表与详情展示完整联系方式，是对 §12.3「脱敏」的显式豁免（演示期业务要求）；
 *       招生侧话术与日志仍用脱敏值，全部时间已按北京时间返回。
 */
const tab = ref('profile')

const STATUS_LABEL = { new: '待跟进', following: '跟进中', converted: '已转化', closed: '已关闭' }
const STATUS_TAG = { new: 'warning', following: 'primary', converted: 'success', closed: 'info' }
const ROLE_LABEL = { user: '用户', assistant: '助手' }

const stats = ref({ leads: 0, pending: 0, converted: 0, conversations: 0 })
const statsLoading = ref(false)
const statsError = ref('')

const leads = ref([])
const leadTotal = ref(0)
const leadLoading = ref(false)
const leadError = ref('')
const page = ref(1)
const PAGE_SIZE = 10
const filters = reactive({ direction: '', source: '', vip: '', status: '', keyword: '' })

const drawer = ref(false)
const detail = ref(null)
const detailLoading = ref(false)
const saving = ref(false)
const detailForm = reactive({ followStatus: 'new', remark: '' })

const conversations = ref([])
const convLoading = ref(false)
const convError = ref('')
const activeConversationId = ref('')
const messages = ref([])
const messageLoading = ref(false)

const hasLeads = computed(() => leads.value.length > 0)

function fmt(iso) {
  return iso ? String(iso).replace('T', ' ').slice(0, 19) : '—'
}

async function loadStats() {
  statsLoading.value = true
  statsError.value = ''
  try {
    const [all, pending, converted, convs] = await Promise.all([
      fetchLeads({ limit: 1 }),
      fetchLeads({ limit: 1, status: 'new' }),
      fetchLeads({ limit: 1, status: 'converted' }),
      fetchConversations({ limit: 1 }),
    ])
    stats.value = {
      leads: all.total || 0,
      pending: pending.total || 0,
      converted: converted.total || 0,
      conversations: convs.total || 0,
    }
  } catch (error) {
    statsError.value = error?.message || '统计数据加载失败'
  } finally {
    statsLoading.value = false
  }
}

/** vip 是布尔筛选：'' / null / undefined 都表示「不限」，不能当成 false 传下去。 */
function vipFilter() {
  if (filters.vip === '' || filters.vip === null || filters.vip === undefined) return undefined
  return filters.vip === 'true'
}

function leadQuery() {
  return {
    direction: filters.direction || undefined,
    source: filters.source || undefined,
    vip: vipFilter(),
    status: filters.status || undefined,
    keyword: filters.keyword || undefined,
    limit: PAGE_SIZE,
    offset: (page.value - 1) * PAGE_SIZE,
  }
}

async function loadLeads() {
  leadLoading.value = true
  leadError.value = ''
  try {
    const data = await fetchLeads(leadQuery())
    leads.value = data.items || []
    leadTotal.value = data.total || 0
  } catch (error) {
    leadError.value = error?.message || '线索加载失败'
    leads.value = []
    leadTotal.value = 0
  } finally {
    leadLoading.value = false
  }
}

function searchLeads() {
  page.value = 1
  loadLeads()
}

function resetFilters() {
  filters.direction = ''
  filters.source = ''
  filters.vip = ''
  filters.status = ''
  filters.keyword = ''
  page.value = 1
  loadLeads()
}

function changePage(next) {
  page.value = next
  loadLeads()
}

async function openLead(row) {
  drawer.value = true
  detail.value = null
  detailLoading.value = true
  try {
    const data = await fetchLead(row.leadId)
    detail.value = data
    detailForm.followStatus = data.followStatus || 'new'
    detailForm.remark = data.remark || ''
  } catch (error) {
    ElMessage.error(error?.message || '线索详情加载失败')
    drawer.value = false
  } finally {
    detailLoading.value = false
  }
}

async function saveLead() {
  if (!detail.value) return
  saving.value = true
  try {
    // 不做乐观更新：等服务端返回成功再提示并刷新列表，避免改完表格没变
    const updated = await updateLead(detail.value.leadId, {
      followStatus: detailForm.followStatus,
      remark: detailForm.remark,
    })
    detail.value = updated
    ElMessage.success(`已保存：${STATUS_LABEL[updated.followStatus] || updated.followStatus}`)
    loadLeads()
    loadStats()
  } catch (error) {
    ElMessage.error(error?.message || '保存失败')
  } finally {
    saving.value = false
  }
}

async function loadConversations() {
  convLoading.value = true
  convError.value = ''
  try {
    const data = await fetchConversations({ limit: 50 })
    conversations.value = data.items || []
    if (conversations.value.length) {
      selectConversation(conversations.value[0].conversationId)
    }
  } catch (error) {
    convError.value = error?.message || '会话加载失败'
    conversations.value = []
  } finally {
    convLoading.value = false
  }
}

async function selectConversation(conversationId) {
  activeConversationId.value = conversationId
  messageLoading.value = true
  messages.value = []
  try {
    const data = await fetchConversation(conversationId)
    messages.value = data.messages || []
  } catch (error) {
    ElMessage.error(error?.message || '会话内容加载失败')
  } finally {
    messageLoading.value = false
  }
}

function switchTab(name) {
  tab.value = name
  if (name === 'profile') loadStats()
  if (name === 'leads') loadLeads()
  if (name === 'chats') loadConversations()
}

onMounted(loadStats)
</script>

<template>
  <div class="admin">
    <header class="admin__head">
      <div>
        <h1>销售线索后台</h1>
        <p>数据实时来自 lead / conversation_message · v1.0 内网演示、未接鉴权（P-04）</p>
      </div>
      <span class="admin__hint">入口 /chat?admin=1</span>
    </header>

    <el-tabs :model-value="tab" @tab-change="switchTab">
      <el-tab-pane label="管理员信息" name="profile">
        <div v-loading="statsLoading" class="stats">
          <div class="stat">
            <b>{{ stats.leads }}</b>
            <span>线索总数</span>
          </div>
          <div class="stat">
            <b>{{ stats.pending }}</b>
            <span>待跟进（new）</span>
          </div>
          <div class="stat">
            <b>{{ stats.converted }}</b>
            <span>已转化（converted）</span>
          </div>
          <div class="stat">
            <b>{{ stats.conversations }}</b>
            <span>会话数</span>
          </div>
        </div>

        <p v-if="statsError" class="admin__error">{{ statsError }}</p>

        <section class="card">
          <h2>当前账号</h2>
          <p>未接鉴权，所有人可访问（决策 P-04：v1.0 无鉴权）。</p>
          <p class="muted">
            演示期按业务要求：管理端线索列表与详情展示完整联系方式（对 §12.3 的显式豁免）；
            招生侧话术与日志仍使用脱敏值，时间统一为北京时间。
          </p>
        </section>
      </el-tab-pane>

      <el-tab-pane label="用户对话" name="chats">
        <div v-loading="convLoading" class="chats">
          <aside class="chats__list">
            <p v-if="convError" class="admin__error">{{ convError }}</p>
            <p v-else-if="!conversations.length" class="empty">还没有会话记录</p>
            <button
              v-for="item in conversations"
              :key="item.conversationId"
              type="button"
              class="conv"
              :class="{ 'conv--active': item.conversationId === activeConversationId }"
              @click="selectConversation(item.conversationId)"
            >
              <span class="conv__id">…{{ item.conversationId.slice(-10) }}</span>
              <span class="conv__meta">{{ item.messageCount }} 条 · {{ fmt(item.lastAt) }}</span>
              <span class="conv__q">{{ item.firstQuestion || '—' }}</span>
            </button>
          </aside>

          <section v-loading="messageLoading" class="chats__detail">
            <p v-if="!activeConversationId" class="empty">左侧选一个会话</p>
            <p v-else-if="!messages.length" class="empty">该会话没有消息</p>
            <div v-else class="bubbles">
              <div
                v-for="(m, i) in messages"
                :key="i"
                class="bubble-line"
                :class="{ 'bubble-line--mine': m.role === 'user' }"
              >
                <div class="bubble-line__who">
                  <el-tag size="small" :type="m.role === 'user' ? 'warning' : 'success'" effect="plain">
                    {{ ROLE_LABEL[m.role] || m.role }}
                  </el-tag>
                  <span>{{ fmt(m.createdAt) }}</span>
                </div>
                <p class="bubble-line__text">{{ m.message }}</p>
              </div>
            </div>
          </section>
        </div>
      </el-tab-pane>

      <el-tab-pane label="销售线索" name="leads">
        <section class="card">
          <div class="filters">
            <el-input v-model="filters.direction" placeholder="方向（如 人工智能）" clearable />
            <el-select v-model="filters.source" placeholder="全部来源" clearable>
              <el-option label="全部来源" value="" />
              <el-option label="sales_chat" value="sales_chat" />
            </el-select>
            <el-select v-model="filters.vip" placeholder="是否报 VIP" clearable>
              <el-option label="是否报 VIP" value="" />
              <el-option label="已报 VIP" value="true" />
              <el-option label="未报 VIP" value="false" />
            </el-select>
            <el-select v-model="filters.status" placeholder="全部状态" clearable>
              <el-option label="全部状态" value="" />
              <el-option
                v-for="(label, value) in STATUS_LABEL"
                :key="value"
                :label="label"
                :value="value"
              />
            </el-select>
            <el-input v-model="filters.keyword" placeholder="关键词（电话/微信/备注）" clearable />
            <el-button type="primary" @click="searchLeads">查询</el-button>
            <el-button @click="resetFilters">重置</el-button>
          </div>

          <p v-if="leadError" class="admin__error">{{ leadError }}</p>

          <el-table
            v-loading="leadLoading"
            :data="leads"
            class="lead-table"
            @row-click="openLead"
          >
            <el-table-column label="时间" width="170">
              <template #default="{ row }">{{ fmt(row.createdAt) }}</template>
            </el-table-column>
            <el-table-column label="方向" width="130">
              <template #default="{ row }">{{ row.intentDirection || '—' }}</template>
            </el-table-column>
            <el-table-column label="联系方式" min-width="150">
              <template #default="{ row }">{{ row.phone || row.wechat || '—' }}</template>
            </el-table-column>
            <el-table-column label="来源" width="120" prop="source" />
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="STATUS_TAG[row.followStatus] || 'info'" effect="plain">
                  {{ STATUS_LABEL[row.followStatus] || row.followStatus }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="备注" min-width="160" show-overflow-tooltip>
              <template #default="{ row }">{{ row.remark || '—' }}</template>
            </el-table-column>
          </el-table>

          <p v-if="!hasLeads && !leadLoading && !leadError" class="empty">没有符合条件的线索</p>

          <div class="table-foot">
            <span>共 {{ leadTotal }} 条</span>
            <el-pagination
              layout="prev, pager, next"
              :current-page="page"
              :page-size="PAGE_SIZE"
              :total="leadTotal"
              @current-change="changePage"
            />
          </div>
        </section>

        <el-drawer v-model="drawer" title="线索详情" size="420px">
          <div v-loading="detailLoading" class="detail">
            <template v-if="detail">
              <h2>{{ detail.phone || detail.wechat || '线索' }}</h2>
              <p class="muted">{{ detail.leadId }} · {{ fmt(detail.createdAt) }}</p>

              <label>咨询方向</label>
              <p>{{ detail.intentDirection || '—' }}</p>

              <label>来源 / 是否报 VIP</label>
              <p>{{ detail.source }} · {{ detail.isVipReported ? '已报 VIP' : '未报 VIP' }}</p>

              <label>跟进状态</label>
              <el-select v-model="detailForm.followStatus" class="detail__select">
                <el-option
                  v-for="(label, value) in STATUS_LABEL"
                  :key="value"
                  :label="label"
                  :value="value"
                />
              </el-select>

              <label>备注</label>
              <el-input v-model="detailForm.remark" type="textarea" :rows="3" maxlength="200" />

              <div class="detail__actions">
                <el-button type="primary" :loading="saving" @click="saveLead">保存</el-button>
                <el-button @click="drawer = false">关闭</el-button>
              </div>
            </template>
          </div>
        </el-drawer>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<style scoped>
.admin {
  padding: 8px 0 32px;
}
.admin__head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.admin__head h1 {
  margin: 0 0 4px;
  font-size: 20px;
  font-weight: 500;
  color: var(--mbz-ink);
}
.admin__head p {
  margin: 0;
  font-size: 12px;
  color: var(--mbz-muted);
}
.admin__hint {
  font-size: 12px;
  color: var(--mbz-muted);
}
.admin__error {
  margin: 8px 0;
  font-size: 13px;
  color: #b42318;
}
.card {
  padding: 16px;
  margin-bottom: 12px;
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-md);
}
.card h2 {
  margin: 0 0 6px;
  font-size: 14px;
  font-weight: 500;
}
.card p {
  margin: 0 0 4px;
  font-size: 13px;
  line-height: 1.6;
}
.muted {
  color: var(--mbz-muted);
  font-size: 12px;
}
.stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}
.stat {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 16px;
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-md);
}
.stat b {
  font-size: 26px;
  font-weight: 500;
  color: var(--mbz-brand);
}
.stat span {
  font-size: 12px;
  color: var(--mbz-muted);
}
.filters {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 8px;
  margin-bottom: 12px;
}
.lead-table {
  width: 100%;
}
.lead-table :deep(.el-table__row) {
  cursor: pointer;
}
.table-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 10px;
  font-size: 12px;
  color: var(--mbz-muted);
}
.chats {
  display: grid;
  grid-template-columns: 280px 1fr;
  gap: 12px;
  align-items: start;
}
.chats__list,
.chats__detail {
  min-height: 420px;
  max-height: 560px;
  overflow-y: auto;
  padding: 12px;
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-md);
}
.conv {
  display: flex;
  flex-direction: column;
  gap: 2px;
  width: 100%;
  margin-bottom: 6px;
  padding: 8px 10px;
  text-align: left;
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--mbz-radius-sm);
  cursor: pointer;
}
.conv:hover {
  background: var(--mbz-bg);
}
.conv--active {
  background: var(--mbz-brand-soft);
  border-color: var(--mbz-brand);
}
.conv__id {
  font-size: 13px;
  color: var(--mbz-ink);
}
.conv__meta,
.conv__q {
  font-size: 12px;
  color: var(--mbz-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.bubbles {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.bubble-line {
  max-width: 82%;
  padding: 8px 10px;
  background: var(--mbz-bg);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-sm);
}
.bubble-line--mine {
  align-self: flex-end;
  background: var(--mbz-brand-soft);
}
.bubble-line__who {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
  font-size: 12px;
  color: var(--mbz-muted);
}
.bubble-line__text {
  margin: 0;
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
}
.empty {
  margin: 8px 0;
  font-size: 13px;
  color: var(--mbz-muted);
}
.detail h2 {
  margin: 0 0 4px;
  font-size: 16px;
  font-weight: 500;
}
.detail label {
  display: block;
  margin: 14px 0 4px;
  font-size: 12px;
  color: var(--mbz-muted);
}
.detail p {
  margin: 0;
  font-size: 13px;
}
.detail__select {
  width: 100%;
}
.detail__actions {
  display: flex;
  gap: 8px;
  margin-top: 18px;
}
@media (max-width: 768px) {
  .chats {
    grid-template-columns: 1fr;
  }
}
</style>
