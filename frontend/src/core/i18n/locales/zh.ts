import type { CoreMessages } from './vi'

const zh: CoreMessages = {
  app: {
    name: 'XenMetaTool',
    tagline: '自动化控制台',
  },
  nav: {
    workspace: '工作区',
    shop: '商店',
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
  startup: {
    connecting: '正在启动后端…',
    failed: '无法连接后端',
    failedHint: '后端未运行或已停止。请检查后端终端/日志后重试。',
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
  user: { profile: '我的账户', logout: '退出登录', plan: '{{plan}} 套餐' },
  plans: { free: '免费版', pro: '专业版', business: '商业版' },
  errors: {
    codes: {
      invalid_credentials: '邮箱或密码错误',
      account_disabled: '该账户已被停用',
      email_unverified: '请先验证邮箱再登录',
      email_taken: '该邮箱已被注册',
      weak_password: '密码太弱：至少 10 个字符，不能过于重复，不能包含邮箱名',
      registration_closed: '暂不开放注册',
      invalid_token: '链接/代码无效或已过期',
      invalid_password: '当前密码不正确',
      invalid_key: '密钥无效、已过期或次数已用完',
      already_redeemed: '你已使用过此密钥',
      downgrade: '你当前的套餐已高于此密钥',
      escalation: '你不能授予自己没有的权限',
      last_admin: '必须至少保留一名启用的管理员',
      self_disable: '不能停用自己的账户',
      system_role: '系统角色不能删除或重命名',
      admin_immutable: '管理员角色不可修改',
      role_exists: '角色名称已存在',
      mail_provider: '临时邮箱服务暂无响应，请稍后再试',
      mailbox_limit: '已达到套餐的邮箱数量上限 — 请删除部分或升级',
      bad_local_part: '只能使用字母、数字和 . _ -',
      bad_domain: '域名无效',
      bad_plan: '密钥只能升级到付费套餐',
    },
    status: {
      '402': '当前套餐不包含此功能 — 请升级',
      '403': '你没有执行此操作的权限',
      '429': '操作过于频繁，请稍后再试',
      '503': '该功能暂时不可用',
    },
  },
}

export default zh
