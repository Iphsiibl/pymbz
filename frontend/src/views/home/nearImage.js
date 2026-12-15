// 原生 lazy 在部分浏览器会提前加载数屏图片。保留布局尺寸，接近视口再设置 src。
let observer
const pending = new WeakMap()

function show(img) {
  img.src = pending.get(img)
  pending.delete(img)
  observer.unobserve(img)
}

export const vNearImage = {
  mounted(img, { value }) {
    if (typeof IntersectionObserver === 'undefined') {
      img.src = value
      return
    }
    observer ??= new IntersectionObserver(entries => {
      for (const { target, isIntersecting } of entries) {
        if (isIntersecting && pending.has(target)) show(target)
      }
    }, { rootMargin: '320px 0px' })
    pending.set(img, value)
    observer.observe(img)
  },
  updated(img, { value, oldValue }) {
    if (value === oldValue) return
    if (pending.has(img)) pending.set(img, value)
    else img.src = value
  },
  unmounted(img) {
    observer?.unobserve(img)
    pending.delete(img)
  },
}
