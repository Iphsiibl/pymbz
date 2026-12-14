import http from './http'

export const fetchPlans = () => http.get('/catalog/vip/plans')
export const fetchVip = () => http.get('/me/vip')
export const fetchLearningCourses = (params) => http.get('/me/learning-courses', { params })
export const subscribe = (planCode) => http.post('/me/vip', { planCode })
export const cancelTestMembership = (id) => http.delete('/me/vip/' + encodeURIComponent(id))
export const stopRenewal = (id) => http.delete('/me/vip/' + encodeURIComponent(id) + '/renewal')
export const fetchStudy = (id) => http.get('/me/courses/' + encodeURIComponent(id) + '/study')
