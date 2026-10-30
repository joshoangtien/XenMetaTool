import type { CoreMessages } from './vi'

const en: CoreMessages = {
  app: {
    name: 'XenMetaTool',
    tagline: 'Automation control panel',
  },
  nav: {
    workspace: 'Workspace',
    system: 'System',
    collapse: 'Collapse',
    expand: 'Expand',
  },
  header: {
    search: 'Search or run a command…',
    notifications: 'Notifications',
    noNotifications: 'No new notifications',
    backendOnline: 'Backend v{{version}}',
    backendOffline: 'Backend offline',
    backendConnecting: 'Connecting…',
  },
  theme: {
    label: 'Theme',
    light: 'Light',
    dark: 'Dark',
    system: 'System',
  },
  language: {
    label: 'Language',
  },
  command: {
    placeholder: 'Type a command or search…',
    empty: 'No results found.',
    navigation: 'Navigation',
    actions: 'Actions',
    toggleTheme: 'Toggle light / dark',
  },
  common: {
    error: 'Something went wrong',
    retry: 'Retry',
  },
  realtime: {
    live: 'Realtime',
    reconnecting: 'Reconnecting…',
    offline: 'Disconnected',
  },
  auth: {
    title: 'Access token required',
    desc: 'The backend requires an API token. Enter it to continue (kept for this session only).',
    token: 'API token',
    submit: 'Connect',
    invalid: 'Invalid token',
  },
  update: {
    title: 'New version available',
    desc: 'The backend was updated to v{{version}}. Reload to get the latest version.',
    reload: 'Reload',
  },
  error: {
    title: 'This screen crashed',
    desc: 'The rest of the app keeps working.',
  },
  notifications: {
    codes: {
      task_done: 'Task completed',
    },
    clear: 'Clear all',
    markRead: 'Mark as read',
  },
}

export default en
