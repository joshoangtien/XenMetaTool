import { describe, expect, it } from 'vitest'
import { grantCovers, menusForGrants, menusForPermission, setMenus } from './menus'

describe('menu → quyền', () => {
  setMenus([
    { id: 'shopCatalog', permission: 'shop.catalog', group: 'shop', order: 20 },
    { id: 'shopOrders', permission: 'shop.orders', group: 'shop', order: 30 },
    { id: 'tasks', permission: 'tasks.read', group: 'workspace', order: 10 },
    { id: 'settings', group: 'system', order: 100 },
  ])

  it('khớp quyền chính xác, wildcard và toàn quyền', () => {
    expect(grantCovers('shop.catalog', 'shop.catalog')).toBe(true)
    expect(grantCovers('shop.*', 'shop.orders')).toBe(true)
    expect(grantCovers('*', 'tasks.read')).toBe(true)
    expect(grantCovers('shop.*', 'shopx.orders')).toBe(false)
    expect(grantCovers('shop.view', 'shop.catalog')).toBe(false)
  })

  it('vai trò chỉ thấy menu có quyền (+ menu không cần quyền)', () => {
    expect(menusForGrants(['shop.catalog']).map((m) => m.id)).toEqual(['shopCatalog', 'settings'])
    expect(menusForGrants(['shop.*']).map((m) => m.id)).toEqual(['shopCatalog', 'shopOrders', 'settings'])
    expect(menusForGrants(['*']).map((m) => m.id)).toEqual(['tasks', 'shopCatalog', 'shopOrders', 'settings'])
    expect(menusForPermission('shop.orders').map((m) => m.id)).toEqual(['shopOrders'])
  })
})
