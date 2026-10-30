import type { CoreMessages } from './vi'

const zh: CoreMessages = {
  app: {
    name: 'XenMetaTool',
    tagline: '自动化控制台',
  },
  nav: {
    workspace: '工作区',
    system: '系统',
    collapse: '收起',
    expand: '展开',
  },
  header: {
    search: '搜索或执行命令…',
    notifications: '通知',
    noNotifications: '暂无新通知',
    backendOnline: '后端 v{{version}}',
    backendOffline: '后端离线',
    backendConnecting: '连接中…',
  },
  theme: {
    label: '主题',
    light: '浅色',
    dark: '深色',
    system: '跟随系统',
  },
  language: {
    label: '语言',
  },
  command: {
    placeholder: '输入命令或搜索…',
    empty: '没有找到结果。',
    navigation: '导航',
    actions: '操作',
    toggleTheme: '切换浅色 / 深色',
  },
  common: {
    error: '出错了',
    retry: '重试',
  },
  realtime: {
    live: '实时',
    reconnecting: '正在重连…',
    offline: '已断开',
  },
  auth: {
    title: '需要访问令牌',
    desc: '后端需要 API 令牌，输入后继续（仅在本次会话中保存）。',
    token: 'API 令牌',
    submit: '连接',
    invalid: '令牌无效',
  },
  update: {
    title: '有新版本',
    desc: '后端已更新到 v{{version}}，重新加载以使用最新版本。',
    reload: '重新加载',
  },
  error: {
    title: '此页面出错了',
    desc: '应用的其他部分仍可正常使用。',
  },
  notifications: {
    codes: {
      task_done: '任务已完成',
    },
    clear: '全部清除',
    markRead: '标为已读',
  },
}

export default zh
