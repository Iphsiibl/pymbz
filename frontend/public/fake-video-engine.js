/**
 * FakeVideoEngine —— 假视频引擎 v1.1（仅供测试，零媒体文件）
 *
 * 画面 = renderer(t) 纯函数：任何时刻的画面由虚拟时间 t 即时算出，
 * 进度条可以精确 seek 到任意位置。时钟用墙钟锚点（按真实流逝计时），
 * rAF 被节流时有共享看门狗兜底，非法值不会污染时间轴。
 *
 * v1.1 逼真化：贴片大播放键、顶部标题栏、控制栏浮层自动隐藏、
 * 全屏（按钮 + 双击）、倍速菜单、音量按钮、进度气泡、装饰缓冲条、
 * 大跳转假缓冲动画，以及 onEnded / onProgress 回调（供业务联动）。
 *
 * 用法：
 *   const v = new FakeVideoEngine('#mount', {
 *     title: '课程 A · 第 1 讲',
 *     subtitle: '第 1 章 · 机器学习概述',   // 顶部标题栏副标题（可选）
 *     duration: 1500,                       // 秒，可任意大
 *     sceneCount: 1,                        // 单个视频通常 1；多章合成时 >1
 *     chapters: ['概述', ...],              // sceneCount > 1 时每章标题
 *     palette: [{c1,c2}, ...],              // 每章渐变配色
 *     renderer: (ctx, w, h, t, info) => {}, // 自定义画面（可选）
 *     onEnded: () => {},                    // 播到结尾（一次性）
 *     onProgress: (t, watchedDelta) => {},                // 播放中每 ≥5 秒 / 暂停 / seek 后回调
 *   })
 *   v.play(); v.seek(30); v.destroy();
 */
;(function (global) {
  'use strict'

  const CSS = `
.fve-root{background:#000;border-radius:14px;overflow:hidden;box-shadow:0 14px 40px rgba(20,40,30,.2);outline:none}
.fve-root:focus-visible{outline:3px solid #f26f20;outline-offset:3px}
.fve-stage{position:relative;background:#000}
.fve-screen{display:block;width:100%;height:auto;cursor:pointer}
.fve-root:fullscreen{border-radius:0}
.fve-root:fullscreen .fve-stage{height:100vh;display:flex;align-items:center;justify-content:center}
.fve-root:fullscreen .fve-screen{width:100vw;height:100vh;object-fit:contain}
.fve-root:fullscreen .fve-controls{position:absolute}
.fve-top{position:absolute;top:0;left:0;right:0;display:flex;justify-content:space-between;align-items:center;gap:12px;padding:30px 18px 34px;background:linear-gradient(rgba(0,0,0,.72),rgba(0,0,0,0));transition:opacity .25s;z-index:3}
.fve-top-text{min-width:0}
.fve-top-text b{display:block;color:#fff;font-size:16px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.fve-top-text span{display:block;color:rgba(255,255,255,.75);font-size:12.5px;margin-top:3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.fve-badge{flex:none;color:#ffd9b8;border:1px solid rgba(255,217,184,.5);border-radius:999px;padding:3px 10px;font-size:11px;letter-spacing:1px}
.fve-controls{position:absolute;left:0;right:0;bottom:0;display:flex;align-items:center;gap:10px;padding:30px 14px 12px;background:linear-gradient(rgba(0,0,0,0),rgba(0,0,0,.78));transition:opacity .25s;z-index:3}
.fve-idle .fve-top,.fve-idle .fve-controls{opacity:0;pointer-events:none}
.fve-idle .fve-screen{cursor:none}
.fve-btn{border:0;background:transparent;color:#fff;border-radius:8px;min-width:36px;height:34px;font:inherit;font-size:15px;cursor:pointer;display:grid;place-items:center;padding:0 8px;position:relative}
.fve-btn:hover{color:#f26f20}
.fve-btn:focus-visible{outline:2px solid #f26f20;outline-offset:1px}
.fve-time{font-variant-numeric:tabular-nums;font-size:12.5px;color:#e3eae5;white-space:nowrap}
.fve-bar{position:relative;flex:1;height:24px;cursor:pointer;display:flex;align-items:center;touch-action:none;min-width:0}
.fve-bar:focus-visible{outline:2px solid #f26f20;outline-offset:2px;border-radius:6px}
.fve-bar-track{position:relative;width:100%;height:5px;border-radius:999px;background:rgba(255,255,255,.25)}
.fve-bar-buffer{position:absolute;top:0;bottom:0;left:0;width:0;border-radius:999px;background:rgba(255,255,255,.35)}
.fve-bar-fill{position:absolute;top:0;bottom:0;left:0;width:0%;border-radius:999px;background:#f26f20}
.fve-bar-tick{position:absolute;top:-3px;width:2px;height:11px;background:rgba(255,255,255,.4);border-radius:1px;transform:translateX(-1px)}
.fve-bar-thumb{position:absolute;top:50%;left:0%;width:13px;height:13px;background:#fff;border:2px solid #f26f20;border-radius:50%;transform:translate(-50%,-50%);box-shadow:0 1px 4px rgba(0,0,0,.5);pointer-events:none}
.fve-tip{position:absolute;bottom:26px;transform:translateX(-50%);background:rgba(0,0,0,.82);color:#fff;padding:3px 8px;border-radius:6px;font-size:12px;white-space:nowrap;display:none;pointer-events:none}
.fve-menu{position:absolute;right:8px;bottom:56px;background:rgba(12,17,15,.96);border:1px solid #2c3732;border-radius:10px;padding:6px;display:none;flex-direction:column;min-width:86px;z-index:4}
.fve-menu.open{display:flex}
.fve-menu button{border:0;background:transparent;color:#fff;border-radius:7px;padding:7px 12px;font:inherit;font-size:13px;cursor:pointer;text-align:left}
.fve-menu button:hover{background:#1e2a24;color:#f26f20}
.fve-menu button[aria-checked="true"]{color:#f26f20;font-weight:700}
.fve-center{position:absolute;inset:0;display:grid;place-items:center;background:rgba(0,0,0,.35);transition:opacity .3s;z-index:2}
.fve-center.gone{opacity:0;pointer-events:none}
.fve-bigplay{width:78px;height:78px;border-radius:50%;border:0;background:rgba(242,111,32,.94);color:#fff;font-size:27px;cursor:pointer;box-shadow:0 10px 30px rgba(0,0,0,.45);display:grid;place-items:center;padding-left:6px}
.fve-bigplay:hover{transform:scale(1.06)}
.fve-bigplay:focus-visible{outline:3px solid #fff;outline-offset:3px}
.fve-spinner{position:absolute;inset:0;display:grid;place-items:center;background:rgba(0,0,0,.28);opacity:0;pointer-events:none;transition:opacity .18s;z-index:2}
.fve-spinner.on{opacity:1}
.fve-spinner i{width:44px;height:44px;border:4px solid rgba(255,255,255,.25);border-top-color:#f26f20;border-radius:50%;animation:fve-spin .8s linear infinite}
@keyframes fve-spin{to{transform:rotate(360deg)}}
`

  // —— 全部实例共享一个看门狗：rAF 被节流/隐藏时进度仍按真实时间前进 ——
  const instances = new Set()
  let watchdog = 0
  function ensureWatchdog() {
    if (watchdog) return
    watchdog = setInterval(() => {
      for (const inst of instances) inst._fallbackTick()
    }, 500)
  }

  const RATES = [0.5, 1, 1.25, 1.5, 2]

  const fmt = (s) => {
    s = Math.max(0, Math.round(s))
    return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
  }

  function autoPalette(count) {
    const out = []
    for (let i = 0; i < count; i++) {
      const hue = Math.round((210 + (i * 300) / count) % 360)
      out.push({ c1: `hsl(${hue} 45% 20%)`, c2: `hsl(${hue} 55% 36%)` })
    }
    return out
  }

  class FakeVideoEngine {
    constructor(mount, config = {}) {
      this.mount = typeof mount === 'string' ? document.querySelector(mount) : mount
      if (!this.mount) throw new Error('FakeVideoEngine: 挂载元素不存在')
      const cfg = (this.cfg = {
        title: '演示课程',
        subtitle: '',
        duration: 90,
        sceneCount: 1,
        sceneLen: 0,
        palette: null,
        chapters: null,
        renderer: null,
        rate: 1,
        rates: RATES,
        showTimecode: true,
        autoplay: false,
        onEnded: null,
        onProgress: null,
        ...config,
      })
      if (cfg.sceneLen <= 0) cfg.sceneLen = cfg.duration / cfg.sceneCount
      this._palette = cfg.palette && cfg.palette.length ? cfg.palette : autoPalette(cfg.sceneCount)

      this.t = 0
      this.playing = false
      this.started = false
      this.ended = false
      this.muted = false
      this.rate = cfg.rate
      this.anchorNow = 0
      this.anchorT = 0
      this.rafId = 0
      this.idleTimer = 0
      this._wasPlaying = false
      this._lastReport = 0
      this._rateIdx = Math.max(0, cfg.rates.indexOf(cfg.rate))

      this._buildDom()
      this._wire()
      instances.add(this)
      ensureWatchdog()
      this._render()
      if (cfg.autoplay) this.play()
    }

    _buildDom() {
      if (!document.getElementById('fve-style')) {
        const style = document.createElement('style')
        style.id = 'fve-style'
        style.textContent = CSS
        document.head.appendChild(style)
      }
      const root = (this.root = document.createElement('div'))
      root.className = 'fve-root'
      root.tabIndex = 0
      root.setAttribute(
        'aria-label',
        `假视频播放器：${this.cfg.title}，空格播放暂停，左右键快退快进 5 秒`,
      )
      root.innerHTML = `
        <div class="fve-stage">
          <canvas class="fve-screen" width="960" height="540"></canvas>
          <div class="fve-top">
            <div class="fve-top-text"><b></b><span></span></div>
            <span class="fve-badge">假视频 · 测试占位</span>
          </div>
          <div class="fve-center">
            <button class="fve-bigplay" aria-label="播放">▶</button>
          </div>
          <div class="fve-spinner" aria-hidden="true"><i></i></div>
          <div class="fve-controls">
            <button class="fve-btn fve-play" aria-label="播放">▶</button>
            <span class="fve-time">00:00 / ${fmt(this.cfg.duration)}</span>
            <div class="fve-bar" role="slider" tabindex="0" aria-label="进度"
                 aria-valuemin="0" aria-valuemax="${Math.round(this.cfg.duration)}" aria-valuenow="0">
              <div class="fve-bar-track">
                <div class="fve-bar-buffer"></div>
                <div class="fve-bar-fill"></div>
                <div class="fve-bar-thumb"></div>
              </div>
              <span class="fve-tip">00:00</span>
            </div>
            <button class="fve-btn fve-vol" aria-label="静音">${this.muted ? '🔇' : '🔊'}</button>
            <button class="fve-btn fve-gear" aria-label="倍速" aria-haspopup="true">${this.rate}×</button>
            <button class="fve-btn fve-full" aria-label="全屏">⛶</button>
            <div class="fve-menu" role="menu" aria-label="倍速选择"></div>
          </div>
        </div>`
      this.mount.appendChild(root)

      this.stage = root.querySelector('.fve-stage')
      this.canvas = root.querySelector('.fve-screen')
      this.ctx = this.canvas.getContext('2d')
      root.querySelector('.fve-top-text b').textContent = this.cfg.title
      root.querySelector('.fve-top-text span').textContent = this.cfg.subtitle
      this.center = root.querySelector('.fve-center')
      this.bigPlay = root.querySelector('.fve-bigplay')
      this.spinner = root.querySelector('.fve-spinner')
      this.playBtn = root.querySelector('.fve-play')
      this.rateBtn = root.querySelector('.fve-gear')
      this.volBtn = root.querySelector('.fve-vol')
      this.fullBtn = root.querySelector('.fve-full')
      this.menu = root.querySelector('.fve-menu')
      this.bar = root.querySelector('.fve-bar')
      this.barTrack = root.querySelector('.fve-bar-track')
      this.barBuffer = root.querySelector('.fve-bar-buffer')
      this.barFill = root.querySelector('.fve-bar-fill')
      this.barThumb = root.querySelector('.fve-bar-thumb')
      this.tip = root.querySelector('.fve-tip')
      this.timeText = root.querySelector('.fve-time')

      for (const r of this.cfg.rates) {
        const b = document.createElement('button')
        b.type = 'button'
        b.setAttribute('role', 'menuitemradio')
        b.setAttribute('aria-checked', String(r === this.rate))
        b.textContent = r + '×'
        b.addEventListener('click', () => {
          this.setRate(r)
          this._closeMenu()
        })
        this.menu.appendChild(b)
      }
      for (let i = 1; i < this.cfg.sceneCount; i++) {
        const tick = document.createElement('div')
        tick.className = 'fve-bar-tick'
        tick.style.left = ((i * this.cfg.sceneLen) / this.cfg.duration) * 100 + '%'
        this.barTrack.appendChild(tick)
      }
    }

    _wire() {
      this._onBig = () => this.play()
      this._onPlayBtn = () => this.toggle()
      this._onCanvas = () => this.toggle()
      this._onVol = () => {
        this.muted = !this.muted
        this.volBtn.textContent = this.muted ? '🔇' : '🔊'
      }
      this._onFull = () => this.toggleFullscreen()
      this._onDbl = () => this.toggleFullscreen()
      this._onGear = (e) => {
        e.stopPropagation()
        this.menu.classList.toggle('open')
      }
      this._onRootDown = (e) => {
        if (!this.menu.contains(e.target)) this._closeMenu()
      }
      this._onKey = (e) => {
        if (e.key === ' ') {
          e.preventDefault()
          this.toggle()
        } else if (e.key === 'ArrowLeft') {
          e.preventDefault()
          this.nudge(-5)
        } else if (e.key === 'ArrowRight') {
          e.preventDefault()
          this.nudge(5)
        } else if (e.key === 'Home') {
          e.preventDefault()
          this.seek(0)
        } else if (e.key === 'End') {
          e.preventDefault()
          this.seek(this.cfg.duration)
        } else if (e.key === 'f' || e.key === 'F') {
          e.preventDefault()
          this.toggleFullscreen()
        }
      }
      this._onMove = () => this._wake()
      this._onLeave = () => {
        if (this.playing) this.root.classList.add('fve-idle')
      }
      this._onBarMove = (e) => {
        if (this._dragging) return
        const x = Number(e.clientX)
        const rect = this.bar.getBoundingClientRect()
        if (!Number.isFinite(x) || rect.width <= 0) return
        const pct = Math.min(1, Math.max(0, (x - rect.left) / rect.width))
        this.tip.style.left = pct * 100 + '%'
        this.tip.textContent = fmt(pct * this.cfg.duration)
        this.tip.style.display = 'block'
      }
      this._onBarLeave = () => {
        this.tip.style.display = 'none'
      }
      this._onBarDown = (e) => {
        this.bar.setPointerCapture(e.pointerId)
        this._dragging = true
        this._wasPlaying = this.playing
        const played = Math.max(0, this._nowT() - this._lastReport)
        this._setPlaying(false, false)
        this.seek(this._barTime(e))
        const move = (ev) => this.seek(this._barTime(ev))
        const up = () => {
          this.bar.removeEventListener('pointermove', move)
          this.bar.removeEventListener('pointerup', up)
          this.bar.removeEventListener('pointercancel', up)
          this._dragging = false
          this._commitSeek(played)
          if (this._wasPlaying && this.t < this.cfg.duration) this._setPlaying(true)
        }
        this.bar.addEventListener('pointermove', move)
        this.bar.addEventListener('pointerup', up)
        this.bar.addEventListener('pointercancel', up)
      }
      this.bigPlay.addEventListener('click', this._onBig)
      this.playBtn.addEventListener('click', this._onPlayBtn)
      this.canvas.addEventListener('click', this._onCanvas)
      this.canvas.addEventListener('dblclick', this._onDbl)
      this.volBtn.addEventListener('click', this._onVol)
      this.fullBtn.addEventListener('click', this._onFull)
      this.rateBtn.addEventListener('click', this._onGear)
      this.root.addEventListener('pointerdown', this._onRootDown)
      this.root.addEventListener('keydown', this._onKey)
      this.stage.addEventListener('pointermove', this._onMove)
      this.stage.addEventListener('pointerleave', this._onLeave)
      this.bar.addEventListener('pointermove', this._onBarMove)
      this.bar.addEventListener('pointerleave', this._onBarLeave)
      this.bar.addEventListener('pointerdown', this._onBarDown)
    }

    _closeMenu() {
      this.menu.classList.remove('open')
    }

    _wake() {
      this.root.classList.remove('fve-idle')
      clearTimeout(this.idleTimer)
      if (this.playing) {
        this.idleTimer = setTimeout(() => this.root.classList.add('fve-idle'), 2500)
      }
    }

    _buffer(ms = 320) {
      this.spinner.classList.add('on')
      setTimeout(() => this.spinner.classList.remove('on'), ms)
    }

    _report(played = Math.max(0, this.t - this._lastReport)) {
      if (typeof this.cfg.onProgress !== 'function') return
      this._lastReport = this.t
      try {
        this.cfg.onProgress(this.t, played)
      } catch {
        /* 业务回调异常不影响播放器 */
      }
    }

    // —— 墙钟时钟：时间按真实流逝计算，rAF 节流也不冻结 ——
    _nowT() {
      if (!this.playing) return this.t
      const v = this.anchorT + ((performance.now() - this.anchorNow) / 1000) * this.rate
      return Number.isFinite(v) ? Math.min(this.cfg.duration, Math.max(0, v)) : this.anchorT
    }

    _fallbackTick() {
      if (!this.playing) return
      const v = this._nowT()
      if (v !== this.t) {
        this.t = v
        this._render()
        this._maybeProgress()
        if (this.t >= this.cfg.duration) this._finish()
      }
    }

    _tick() {
      this.t = this._nowT()
      this._render()
      this._maybeProgress()
      if (this.t >= this.cfg.duration) {
        this._finish()
        return
      }
      this.rafId = requestAnimationFrame(() => this._tick())
    }

    _maybeProgress() {
      if (this.t < this.cfg.duration && this.t - this._lastReport >= 5) {
        this._report()
      }
    }

    _finish(played = Math.max(0, this.cfg.duration - this._lastReport)) {
      this.t = this.cfg.duration
      this._render()
      this._setPlaying(false, false)
      if (this.ended) return
      this.ended = true
      this._lastReport = this.t
      // 结尾只发一次，避免暂停、进度、完成三个并发请求互相覆盖。
      if (typeof this.cfg.onEnded !== 'function') return this._report(played)
      try {
        this.cfg.onEnded(played)
      } catch {
        /* 业务回调异常不影响播放器 */
      }
    }

    _setPlaying(on, report = true) {
      if (!on) this.t = this._nowT()
      this.playing = on
      this.playBtn.textContent = on ? '❚❚' : '▶'
      this.playBtn.setAttribute('aria-label', on ? '暂停' : '播放')
      cancelAnimationFrame(this.rafId)
      if (on) {
        this.started = true
        this.center.classList.add('gone')
        this.anchorNow = performance.now()
        this.anchorT = this.t
        this._wake()
        this.rafId = requestAnimationFrame(() => this._tick())
      } else {
        this.root.classList.remove('fve-idle')
        clearTimeout(this.idleTimer)
        if (report) this._report()
      }
    }

    _barTime(event) {
      const x = Number(event.clientX)
      const rect = this.bar.getBoundingClientRect()
      if (!Number.isFinite(x) || rect.width <= 0) return this.t
      return ((x - rect.left) / rect.width) * this.cfg.duration
    }

    _sceneInfo(t) {
      const cfg = this.cfg
      const idx = Math.max(0, Math.min(cfg.sceneCount - 1, Math.floor(t / cfg.sceneLen) || 0))
      const colors = this._palette[idx] || this._palette[0]
      const title =
        (cfg.chapters && cfg.chapters[idx]) ||
        (cfg.sceneCount > 1 ? `第 ${idx + 1} 章` : cfg.subtitle || cfg.title)
      return {
        index: idx,
        count: cfg.sceneCount,
        title,
        course: cfg.title,
        c1: colors.c1,
        c2: colors.c2,
        progress: Math.min(1, Math.max(0, (t - idx * cfg.sceneLen) / cfg.sceneLen)),
      }
    }

    _drawDefault(ctx, w, h, t, info) {
      const grad = ctx.createLinearGradient(0, 0, w, h)
      grad.addColorStop(0, info.c1)
      grad.addColorStop(1, info.c2)
      ctx.fillStyle = grad
      ctx.fillRect(0, 0, w, h)

      ctx.fillStyle = 'rgba(255,255,255,.85)'
      for (let i = 0; i < 9; i++) {
        const x = ((i / 8) * w * 0.9 + t * 0.4) % (w * 0.95)
        const y = h * 0.52 + Math.sin(t * 0.02 + i * 0.9) * 46
        ctx.globalAlpha = 0.25 + 0.5 * Math.abs(Math.sin(t * 0.03 + i))
        ctx.beginPath()
        ctx.arc(x, y, 7, 0, Math.PI * 2)
        ctx.fill()
      }
      ctx.globalAlpha = 1

      ctx.fillStyle = '#fff'
      ctx.font = 'bold 40px "Segoe UI", "Microsoft YaHei", sans-serif'
      ctx.fillText(info.title, 48, 108)
      ctx.font = '20px "Segoe UI", sans-serif'
      ctx.fillStyle = 'rgba(255,255,255,.75)'
      ctx.fillText(`${info.course} · 章节 ${info.index + 1} / ${info.count}`, 48, 146)

      ctx.strokeStyle = 'rgba(255,255,255,.35)'
      ctx.lineWidth = 10
      ctx.beginPath()
      ctx.arc(w - 96, 92, 34, -Math.PI / 2, -Math.PI / 2 + info.progress * Math.PI * 2)
      ctx.stroke()
    }

    _render() {
      const w = this.canvas.width
      const h = this.canvas.height
      const t = Number.isFinite(this.t) ? this.t : 0
      const info = this._sceneInfo(t)
      const custom = this.cfg.renderer
      if (custom) custom(this.ctx, w, h, t, info)
      else this._drawDefault(this.ctx, w, h, t, info)

      if (this.cfg.showTimecode) {
        this.ctx.font = 'bold 30px Consolas, monospace'
        this.ctx.fillStyle = 'rgba(0,0,0,.45)'
        this.ctx.fillRect(w - 250, h - 66, 202, 44)
        this.ctx.fillStyle = '#ffd9b8'
        this.ctx.fillText(`${fmt(t)} / ${fmt(this.cfg.duration)}`, w - 240, h - 36)
      }
      const vig = this.ctx.createRadialGradient(w / 2, h / 2, h * 0.4, w / 2, h / 2, h * 0.95)
      vig.addColorStop(0, 'rgba(0,0,0,0)')
      vig.addColorStop(1, 'rgba(0,0,0,.38)')
      this.ctx.fillStyle = vig
      this.ctx.fillRect(0, 0, w, h)

      const pct = (t / this.cfg.duration) * 100
      this.barFill.style.width = pct + '%'
      this.barThumb.style.left = pct + '%'
      // 装饰缓冲条：随进度缓慢前移，纯视觉
      const buffered = Math.min(100, pct + 10 + 8 * Math.abs(Math.sin(t / 9)))
      this.barBuffer.style.width = buffered + '%'
      this.timeText.textContent = `${fmt(t)} / ${fmt(this.cfg.duration)}`
      this.bar.setAttribute('aria-valuenow', String(Math.round(t)))
      this.bar.setAttribute('aria-valuetext', `${fmt(t)} / ${fmt(this.cfg.duration)}`)
    }

    // —— 公开 API ——
    play() {
      if (this.t >= this.cfg.duration) {
        this.t = 0
        this._lastReport = 0
        this.ended = false
      }
      this._buffer(260)
      this._setPlaying(true)
    }
    pause() {
      this._setPlaying(false)
    }
    toggle() {
      if (this.playing) this.pause()
      else this.play()
    }
    setRate(r) {
      this.t = this._nowT()
      this.rate = r
      if (this.playing) {
        this.anchorNow = performance.now()
        this.anchorT = this.t
      }
      this._rateIdx = this.cfg.rates.indexOf(r)
      this.rateBtn.textContent = r + '×'
      for (const b of this.menu.children) {
        b.setAttribute('aria-checked', String(b.textContent === r + '×'))
      }
    }
    _commitSeek(played) {
      if (this.t >= this.cfg.duration) this._finish(played)
      else this._report(played)
    }
    seek(v, { silent = false } = {}) {
      // 跳过的区间不算观看时长。拖动期间只预览，松开时统一上报。
      const played = Math.max(0, this._nowT() - this._lastReport)
      const nv = Number(v)
      if (!Number.isFinite(nv)) return
      const target = Math.min(this.cfg.duration, Math.max(0, nv))
      if (!this._dragging && Math.abs(target - this.t) > 10) this._buffer()
      this.t = target
      this.ended = this.t >= this.cfg.duration ? this.ended : false
      if (this.playing) {
        this.anchorNow = performance.now()
        this.anchorT = this.t
      }
      this._render()
      if (silent) this._lastReport = target
      else if (!this._dragging) this._commitSeek(played)
    }
    nudge(d) {
      this.seek(this.t + d)
    }
    toggleFullscreen() {
      if (document.fullscreenElement) document.exitFullscreen()
      else if (this.root.requestFullscreen) this.root.requestFullscreen()
    }
    destroy() {
      cancelAnimationFrame(this.rafId)
      clearTimeout(this.idleTimer)
      instances.delete(this)
      if (!instances.size) {
        clearInterval(watchdog)
        watchdog = 0
      }
      this.bigPlay.removeEventListener('click', this._onBig)
      this.playBtn.removeEventListener('click', this._onPlayBtn)
      this.canvas.removeEventListener('click', this._onCanvas)
      this.canvas.removeEventListener('dblclick', this._onDbl)
      this.volBtn.removeEventListener('click', this._onVol)
      this.fullBtn.removeEventListener('click', this._onFull)
      this.rateBtn.removeEventListener('click', this._onGear)
      this.root.removeEventListener('pointerdown', this._onRootDown)
      this.root.removeEventListener('keydown', this._onKey)
      this.stage.removeEventListener('pointermove', this._onMove)
      this.stage.removeEventListener('pointerleave', this._onLeave)
      this.bar.removeEventListener('pointermove', this._onBarMove)
      this.bar.removeEventListener('pointerleave', this._onBarLeave)
      this.bar.removeEventListener('pointerdown', this._onBarDown)
      this.root.remove()
    }
  }

  FakeVideoEngine.version = '1.2.0'
  global.FakeVideoEngine = FakeVideoEngine
  if (typeof module !== 'undefined' && module.exports) module.exports = FakeVideoEngine
})(typeof window !== 'undefined' ? window : globalThis)
