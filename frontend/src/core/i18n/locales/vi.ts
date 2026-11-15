const vi = {
  app: {
    name: 'XenMetaTool',
    tagline: 'Bảng điều khiển tự động hoá',
  },
  nav: {
    workspace: 'Không gian làm việc',
    shop: 'Shop bán hàng',
    system: 'Hệ thống',
    collapse: 'Thu gọn',
    expand: 'Mở rộng',
  },
  header: {
    search: 'Tìm kiếm hoặc chạy lệnh…',
    notifications: 'Thông báo',
    noNotifications: 'Không có thông báo mới',
    backendOnline: 'Backend v{{version}}',
    backendOffline: 'Backend mất kết nối',
    backendConnecting: 'Đang kết nối…',
  },
  theme: {
    label: 'Giao diện',
    light: 'Sáng',
    dark: 'Tối',
    system: 'Theo thiết bị',
  },
  language: {
    label: 'Ngôn ngữ',
  },
  command: {
    placeholder: 'Nhập lệnh hoặc tìm kiếm…',
    empty: 'Không tìm thấy kết quả.',
    navigation: 'Điều hướng',
    actions: 'Hành động',
    toggleTheme: 'Đổi giao diện sáng / tối',
  },
  common: {
    error: 'Đã xảy ra lỗi',
    retry: 'Thử lại',
  },
  realtime: {
    live: 'Realtime',
    reconnecting: 'Đang kết nối lại…',
    offline: 'Mất kết nối',
  },
  startup: {
    connecting: 'Đang khởi động backend…',
    failed: 'Không kết nối được backend',
    failedHint: 'Backend chưa chạy hoặc đã dừng. Kiểm tra cửa sổ terminal / log của backend rồi thử lại.',
  },
  update: {
    title: 'Có phiên bản mới',
    desc: 'Backend đã cập nhật lên v{{version}}. Tải lại để dùng bản mới nhất.',
    reload: 'Tải lại',
  },
  error: {
    title: 'Màn hình này gặp lỗi',
    desc: 'Các phần khác của ứng dụng vẫn hoạt động bình thường.',
  },
  notifications: {
    codes: {
      task_done: 'Tác vụ đã hoàn thành',
    },
    clear: 'Xoá tất cả',
    markRead: 'Đánh dấu đã đọc',
  },
  user: { profile: 'Tài khoản của tôi', logout: 'Đăng xuất', plan: 'Gói {{plan}}' },
  plans: { free: 'Miễn phí', pro: 'Pro', business: 'Business' },
  errors: {
    codes: {
      invalid_credentials: 'Email hoặc mật khẩu không đúng',
      account_disabled: 'Tài khoản đã bị vô hiệu hoá',
      email_unverified: 'Vui lòng xác minh email trước khi đăng nhập',
      email_taken: 'Email này đã được đăng ký',
      weak_password: 'Mật khẩu quá yếu: tối thiểu 10 ký tự, không lặp lại, không chứa tên email',
      registration_closed: 'Hiện không mở đăng ký',
      invalid_token: 'Liên kết/mã không hợp lệ hoặc đã hết hạn',
      invalid_password: 'Mật khẩu hiện tại không đúng',
      invalid_key: 'Key không hợp lệ, đã hết hạn hoặc đã dùng hết lượt',
      already_redeemed: 'Bạn đã dùng key này rồi',
      downgrade: 'Gói hiện tại của bạn đã cao hơn gói của key này',
      escalation: 'Bạn không thể cấp quyền mà chính bạn không có',
      last_admin: 'Phải luôn còn ít nhất một quản trị viên đang hoạt động',
      self_disable: 'Bạn không thể tự vô hiệu hoá tài khoản của mình',
      system_role: 'Không thể xoá hoặc đổi tên vai trò hệ thống',
      admin_immutable: 'Không thể sửa vai trò admin',
      role_exists: 'Tên vai trò đã tồn tại',
      mail_provider: 'Dịch vụ email tạm đang không phản hồi, thử lại sau ít phút',
      mailbox_limit: 'Đã đạt giới hạn số hộp thư của gói — xoá bớt hoặc nâng cấp',
      bad_local_part: 'Tên chỉ gồm chữ, số, dấu . _ -',
      bad_domain: 'Tên miền không hợp lệ',
      bad_plan: 'Key chỉ dùng để nâng lên gói trả phí',
    },
    status: {
      '402': 'Gói hiện tại không bao gồm tính năng này — hãy nâng cấp',
      '403': 'Bạn không có quyền thực hiện thao tác này',
      '429': 'Thao tác quá nhiều lần, vui lòng thử lại sau',
      '503': 'Tính năng tạm thời không khả dụng',
    },
  },
}

export default vi
export type CoreMessages = typeof vi
