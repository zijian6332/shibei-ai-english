'use strict'
;(() => {
  const byId = id => document.getElementById(id)
  const status = byId('status')
  const save = byId('save')
  const sources = new Set(['http://127.0.0.1:18762', 'http://127.0.0.1:18763'])
  if (window.top !== window || !sources.has(location.origin) || location.pathname !== '/static/legacy-export.html') {
    status.textContent = '请从拾贝设置中的旧版备份入口打开此页。'
    return
  }
  byId('source').textContent = '旧版 · ' + location.port
  const types = [
    ['notes', /^note:[a-zA-Z0-9]{24}$/],
    ['kinds', /^kind:[a-zA-Z0-9]{24}$/],
    ['words', /^shibei:word:v1:[0-9]+$/],
    ['sidebar', /^shibei:sidebar-collapsed$/]
  ]
  function inventory() {
    const keys = []
    const counts = Object.create(null)
    // Count matching names first. Read values only after the user requests a file.
    for (let i=0; i<localStorage.length; i++) {
      const key = localStorage.key(i)
      const type = key && types.find(([,pattern]) => pattern.test(key))
      if (!type) continue
      keys.push(key)
      counts[type[0]] = (counts[type[0]] || 0) + 1
    }
    for (const [name] of types) byId(name).textContent = String(counts[name] || 0)
    byId('counts').hidden = false
    save.hidden = keys.length === 0
    if (!keys.length) status.textContent = '这个旧版入口没有可备份的记录。如果用过另一个旧版入口，也可以去那里看看。'
    return keys
  }
  try {
    inventory()
  } catch {
    status.textContent = '暂时无法读取旧版拾贝的本地记录，请用之前打开拾贝的浏览器重试。'
    return
  }
  save.addEventListener('click', () => {
    try {
      const data = Object.create(null)
      for (const key of inventory()) {
        const value = localStorage.getItem(key)
        if (value !== null) data[key] = value
      }
      if (!Object.keys(data).length) return
      const blob = new Blob([JSON.stringify(data, null, 2)], {type: 'application/json;charset=utf-8'})
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      const stamp = new Date().toISOString().replace(/\D/g, '')
      a.download = 'shibei-' + location.port + '-' + stamp + '.json'
      a.href = url
      document.body.append(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 30000)
      status.textContent = '已请求下载 ' + a.download + '。请在浏览器的下载列表中确认。'
    } catch {
      status.textContent = '未能生成备份。旧版记录仍在，请重试。'
    }
  })
})()
