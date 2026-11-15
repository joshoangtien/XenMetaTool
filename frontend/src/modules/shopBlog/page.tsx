import { useSearchParams } from 'react-router'
import { PostEditor } from './editor'
import { PostList } from './list'

/** /shop/blog = danh sách; /shop/blog?id=… = trình soạn thảo. */
export default function ShopBlog() {
  const [params] = useSearchParams()
  const id = Number(params.get('id'))
  return id ? <PostEditor key={id} id={id} /> : <PostList />
}
