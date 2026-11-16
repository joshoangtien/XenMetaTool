/**
 * Bảng menu → quyền, do app nạp từ registry module lúc khởi động (core không import modules/).
 * Dùng ở màn Vai trò để hiện "quyền này mở menu nào" — cùng nguồn với cơ chế ẩn menu/route thật.
 */
export type MenuInfo = { id: string; permission?: string; group: string; order: number }

let menus: MenuInfo[] = []

export function setMenus(list: MenuInfo[]) {
  menus = [...list].sort((a, b) => a.order - b.order)
}

export const getMenus = () => menus

/** Quyền `grant` (kể cả `*`, `shop.*`) có bao trùm mã `code` không. */
export function grantCovers(grant: string, code: string): boolean {
  return grant === '*' || grant === code || (grant.endsWith('.*') && code.startsWith(grant.slice(0, -1)))
}

/** Menu mà một mã quyền mở ra. */
export const menusForPermission = (code: string) => menus.filter((m) => m.permission === code)

/** Menu thấy được với danh sách quyền của một vai trò (menu không cần quyền: ai đăng nhập cũng thấy). */
export const menusForGrants = (grants: string[]) =>
  menus.filter((m) => !m.permission || grants.some((g) => grantCovers(g, m.permission!)))
