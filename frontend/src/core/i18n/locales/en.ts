import type { CoreMessages } from './vi'

const en: CoreMessages = {
  app: {
    name: 'XenMetaTool',
    tagline: 'Automation control panel',
  },
  nav: {
    workspace: 'Workspace',
    shop: 'Shop',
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
  startup: {
    connecting: 'Starting the backend…',
    failed: "Can't reach the backend",
    failedHint: "The backend isn't running or has stopped. Check its terminal / log, then retry.",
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
  user: { profile: 'My account', logout: 'Sign out', plan: '{{plan}} plan' },
  plans: { free: 'Free', pro: 'Pro', business: 'Business' },
  errors: {
    codes: {
      invalid_credentials: 'Incorrect e-mail or password',
      account_disabled: 'This account is disabled',
      email_unverified: 'Please verify your e-mail before signing in',
      email_taken: 'This e-mail is already registered',
      weak_password: 'Password too weak: at least 10 characters, not repetitive, not containing your e-mail name',
      registration_closed: 'Registration is closed',
      invalid_token: 'This link/code is invalid or has expired',
      invalid_password: 'Current password is incorrect',
      invalid_key: 'This key is invalid, expired or fully used',
      already_redeemed: 'You have already used this key',
      downgrade: 'Your current plan is already higher than this key',
      escalation: "You can't grant permissions you don't have",
      last_admin: 'At least one active administrator must remain',
      self_disable: "You can't disable your own account",
      system_role: "System roles can't be deleted or renamed",
      admin_immutable: "The admin role can't be changed",
      role_exists: 'A role with this name already exists',
      mail_provider: 'The temp-mail service is not responding, try again shortly',
      mailbox_limit: 'Mailbox limit reached for your plan — delete some or upgrade',
      bad_local_part: 'Use letters, digits, . _ - only',
      bad_domain: 'Unknown domain',
      bad_plan: 'Keys can only upgrade to a paid plan',
    },
    status: {
      '402': "Your plan doesn't include this — upgrade to unlock it",
      '403': "You don't have permission to do this",
      '429': 'Too many attempts, please try again later',
      '503': 'This feature is temporarily unavailable',
    },
  },
}

export default en
