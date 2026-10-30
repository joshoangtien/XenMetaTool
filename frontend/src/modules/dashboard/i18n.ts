/** Strings for the dashboard module — available as t('dashboard.<key>'). Every locale must match `vi`'s shape. */
const vi = {
  title: 'Tổng quan',
  subtitle: 'Tình trạng hệ thống và tác vụ gần đây',
  greeting: 'Chào mừng trở lại 👋',
  total: 'Tổng tác vụ',
  running: 'Đang chạy',
  done: 'Hoàn thành',
  failed: 'Lỗi',
  recent: 'Tác vụ gần đây',
  viewAll: 'Xem tất cả',
  successRate: 'Tỉ lệ thành công',
  success: 'Thành công',
  failure: 'Thất bại',
  colName: 'Tên',
  colStatus: 'Trạng thái',
  colProgress: 'Tiến độ',
  colCreated: 'Tạo lúc',
  empty: 'Chưa có tác vụ nào',
  emptyHint: 'Tạo tác vụ đầu tiên để bắt đầu',
}

export type DashboardMessages = typeof vi

const en: DashboardMessages = {
  title: 'Overview',
  subtitle: 'System health and recent tasks',
  greeting: 'Welcome back 👋',
  total: 'Total tasks',
  running: 'Running',
  done: 'Completed',
  failed: 'Failed',
  recent: 'Recent tasks',
  viewAll: 'View all',
  successRate: 'Success rate',
  success: 'Succeeded',
  failure: 'Failed',
  colName: 'Name',
  colStatus: 'Status',
  colProgress: 'Progress',
  colCreated: 'Created',
  empty: 'No tasks yet',
  emptyHint: 'Create your first task to get started',
}

const zh: DashboardMessages = {
  title: '概览',
  subtitle: '系统状态与最近任务',
  greeting: '欢迎回来 👋',
  total: '任务总数',
  running: '运行中',
  done: '已完成',
  failed: '失败',
  recent: '最近任务',
  viewAll: '查看全部',
  successRate: '成功率',
  success: '成功',
  failure: '失败',
  colName: '名称',
  colStatus: '状态',
  colProgress: '进度',
  colCreated: '创建时间',
  empty: '暂无任务',
  emptyHint: '创建第一个任务开始使用',
}

export default { vi, en, zh }
