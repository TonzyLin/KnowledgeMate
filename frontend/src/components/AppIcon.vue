<script setup lang="ts">
/**
 * 统一的线性图标集（stroke 使用 currentColor）。
 * 用线稿替代彩色 emoji，保持企业简洁风的克制视觉。
 */
export type IconName =
  | 'chat'
  | 'bot'
  | 'library'
  | 'flask'
  | 'search'
  | 'chart-bar'
  | 'chart-line'
  | 'folder'
  | 'file-text'
  | 'edit'
  | 'trash'
  | 'refresh'
  | 'plus'
  | 'send'
  | 'upload'
  | 'download'
  | 'arrow-left'
  | 'collapse-left'
  | 'chevron-down'
  | 'check'
  | 'close'
  | 'play'
  | 'stop'
  | 'logout'
  | 'user'
  | 'database'

withDefaults(
  defineProps<{
    name: IconName
    size?: number
  }>(),
  { size: 18 },
)

const paths: Record<IconName, string[]> = {
  chat: [
    'M21 11.5a8.4 8.4 0 0 1-8.5 8.5H7l-4 3v-5.2A8.5 8.5 0 1 1 21 11.5z',
  ],
  bot: [
    'M12 8V4',
    'M4 9h16v9a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3z',
    'M9 13h.01',
    'M15 13h.01',
    'M9 17h6',
  ],
  library: [
    'M4 19.5A2.5 2.5 0 0 1 6.5 17H20',
    'M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z',
  ],
  flask: [
    'M9 3h6',
    'M10 3v6L4.6 19a2 2 0 0 0 1.7 3h11.4a2 2 0 0 0 1.7-3L14 9V3',
    'M8.5 14h7',
  ],
  search: ['M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14z', 'M16.5 16.5 21 21'],
  'chart-bar': ['M4 20V10', 'M10 20V4', 'M16 20v-7', 'M3 20h18'],
  'chart-line': ['M3 17l6-6 4 4 7-7', 'M17 8h4v4'],
  folder: [
    'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  ],
  'file-text': [
    'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z',
    'M14 2v6h6',
    'M8 13h8',
    'M8 17h5',
  ],
  edit: ['M12 20h9', 'M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z'],
  trash: ['M3 6h18', 'M8 6V4h8v2', 'M19 6l-1 14H6L5 6', 'M10 11v6', 'M14 11v6'],
  refresh: ['M20 11a8 8 0 1 0-2.3 6.3', 'M20 5v6h-6'],
  plus: ['M12 5v14', 'M5 12h14'],
  send: ['M22 2 11 13', 'M22 2l-7 20-4-9-9-4z'],
  upload: ['M12 16V4', 'M6 10l6-6 6 6', 'M4 20h16'],
  download: ['M12 4v12', 'M6 14l6 6 6-6', 'M4 20h16'],
  'arrow-left': ['M19 12H5', 'M11 18l-6-6 6-6'],
  'collapse-left': ['M14 5l-6 7 6 7', 'M19 4v16'],
  'chevron-down': ['M6 9l6 6 6-6'],
  check: ['M4 12l5 5L20 6'],
  close: ['M6 6l12 12', 'M18 6 6 18'],
  play: ['M7 4l13 8-13 8z'],
  stop: ['M7 7h10v10H7z'],
  logout: ['M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4', 'M16 17l5-5-5-5', 'M21 12H9'],
  user: ['M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', 'M4 21a8 8 0 0 1 16 0'],
  database: [
    'M12 8c4.4 0 8-1.3 8-3s-3.6-3-8-3-8 1.3-8 3 3.6 3 8 3z',
    'M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5',
    'M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
  ],
}
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="2.15"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    focusable="false"
  >
    <path v-for="(d, index) in paths[name]" :key="index" :d="d" />
  </svg>
</template>
