const vi = {
  app: {
    name: 'XenMetaTool',
    tagline: 'Bảng điều khiển tự động hoá',
  },
  nav: {
    workspace: 'Không gian làm việc',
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
  auth: {
    title: 'Cần mã truy cập',
    desc: 'Backend yêu cầu API token. Nhập token để tiếp tục (chỉ lưu trong phiên này).',
    token: 'API token',
    submit: 'Kết nối',
    invalid: 'Token không hợp lệ',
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
}

export default vi
export type CoreMessages = typeof vi
