import axios from 'axios'
import { ref } from 'vue'

const key = 'mbz_admin_session'
export const profile = ref(null)
export const roles = { admin: '管理员', teacher: '教师 / 教研', sales: '销售顾问' }
export const modules = {
  courses: ['课程管理', 'book', '课程名或课程 ID'],
  questions: ['题目管理', 'note', '课程名、题目或视频 ID'],
  leads: ['销售线索', 'user', '意向方向或线索 ID'],
  conversations: ['会话抽检', 'chat', '学员或会话 ID'],
}
export const kinds = {
  indefinite: '不定项选择',
  essay: '论述题',
  scenario: '场景分析',
  code: '代码填空',
}
export const states = { active: '已上架', deprecated: '已下架' }
export const follow = { new: '待跟进', following: '跟进中', converted: '已转化', closed: '已关闭' }
export const sources = { sales: '售前咨询', teaching: '教学答疑' }
export const time = (value) => value?.replace('T', ' ').slice(0, 16) || '—'

export function logout() {
  sessionStorage.removeItem(key)
  profile.value = null
}

export async function request(path, params = {}, method = 'get') {
  const token = sessionStorage.getItem(key)
  try {
    const { data } = await axios({
      baseURL: '/api/v1/admin',
      url: path,
      method,
      timeout: 15000,
      headers: token && path !== 'login' ? { Authorization: 'Bearer ' + token } : {},
      ...(method === 'get' ? { params } : { data: params }),
    })
    if (data.code !== 0) throw new Error(data.message)
    return data.data
  } catch (e) {
    if (e.response?.status === 401 && token === sessionStorage.getItem(key)) logout()
    throw new Error(
      e.response?.data?.message || (e.isAxiosError ? '暂时无法连接服务，请重试' : e.message),
    )
  }
}

export async function login(username, password) {
  const { token, ...user } = await request('login', { username, password }, 'post')
  sessionStorage.setItem(key, token)
  profile.value = user
}
export async function restore() {
  if (sessionStorage.getItem(key)) profile.value = await request('me')
}
