import { shallowRef } from 'vue'

const KEY = 'nightdeck.searches'
const MAX = 10

/** 搜索历史：存本地，最多 10 条，重复的提到最前 */
const keywords = shallowRef<string[]>(load())

function load(): string[] {
  try {
    return JSON.parse(localStorage.getItem(KEY) || '[]')
  } catch {
    return []
  }
}

function persist() {
  localStorage.setItem(KEY, JSON.stringify(keywords.value))
}

export function useSearchHistory() {
  function push(keyword: string) {
    const text = keyword.trim()
    if (!text) return
    keywords.value = [text, ...keywords.value.filter((k) => k !== text)].slice(0, MAX)
    persist()
  }

  function remove(keyword: string) {
    keywords.value = keywords.value.filter((k) => k !== keyword)
    persist()
  }

  function clear() {
    keywords.value = []
    persist()
  }

  return { keywords, push, remove, clear }
}
