/** Strings for the settings module — available as t('settings.<key>'). Every locale must match `vi`'s shape. */
const vi = {
  title: 'Cài đặt',
  subtitle: 'Tuỳ chỉnh ứng dụng theo cách của bạn',
  appearance: 'Giao diện',
  appearanceHint: 'Chủ đề màu và ngôn ngữ hiển thị',
  general: 'Chung',
  generalHint: 'Áp dụng cho toàn bộ tác vụ',
  concurrency: 'Số luồng song song',
  concurrencyHint: 'Số tác vụ chạy cùng lúc',
  proxy: 'Proxy mặc định',
  proxyHint: 'Để trống nếu không dùng',
  logLevel: 'Mức log',
  logLevelHint: 'Mức chi tiết của nhật ký',
  save: 'Lưu thay đổi',
  saved: 'Đã lưu cài đặt',
  offline: 'Không tải được cài đặt — backend đang offline?',
}

export type SettingsMessages = typeof vi

const en: SettingsMessages = {
  title: 'Settings',
  subtitle: 'Make the app yours',
  appearance: 'Appearance',
  appearanceHint: 'Colour theme and display language',
  general: 'General',
  generalHint: 'Applies to every task',
  concurrency: 'Concurrency',
  concurrencyHint: 'Number of tasks running at once',
  proxy: 'Default proxy',
  proxyHint: 'Leave empty to disable',
  logLevel: 'Log level',
  logLevelHint: 'How verbose logs are',
  save: 'Save changes',
  saved: 'Settings saved',
  offline: 'Couldn\'t load settings — is the backend offline?',
}

const zh: SettingsMessages = {
  title: '设置',
  subtitle: '按你的习惯定制应用',
  appearance: '外观',
  appearanceHint: '颜色主题与显示语言',
  general: '通用',
  generalHint: '应用于所有任务',
  concurrency: '并发数',
  concurrencyHint: '同时运行的任务数量',
  proxy: '默认代理',
  proxyHint: '留空表示不使用',
  logLevel: '日志级别',
  logLevelHint: '日志的详细程度',
  save: '保存更改',
  saved: '设置已保存',
  offline: '无法加载设置 — 后端是否离线？',
}

export default { vi, en, zh }
