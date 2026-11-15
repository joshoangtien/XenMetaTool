import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Copy, ExternalLink, Globe, Lock } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { Switch } from '@/shared/components/ui/switch'
import { Field, Panel, SettingRow, shopApi, shopKeys, Textarea, useConfirm, usePrompt, useShopMutation, type Post } from '@/modules/shop'
import { cn } from '@/shared/lib/utils'

const publicUrl = (p: Post) => `${location.origin}/blog/${p.slug}`

type Patch = (b: Record<string, unknown>, okMsg?: string) => Promise<Post>

export function SharePanel({ post, patch, onClose, onDeleted }: { post: Post; patch: Patch; onClose: () => void; onDeleted: () => void }) {
  const { t } = useTranslation()
  const [confirm, confirmUi] = useConfirm()
  const [prompt, promptUi] = usePrompt()
  const [slug, setSlug] = useState(post.slug)
  const [summary, setSummary] = useState(post.summary)
  const [busy, setBusy] = useState(false)
  const remove = useShopMutation(() => shopApi.deletePost(post.id), { invalidate: [shopKeys.posts], success: t('shop.common.deleted'), onSuccess: onDeleted })
  const run = async (b: Record<string, unknown>, msg: string) => {
    setBusy(true)
    try {
      const p = await patch(b, msg)
      setSlug(p.slug)
    } catch {
      /* patch đã báo lỗi */
    } finally {
      setBusy(false)
    }
  }
  const url = publicUrl(post)
  const dirty = slug !== post.slug || summary !== post.summary

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url)
      if (post.is_public) toast.success(t('shop.blog.copied'))
      else toast.warning(t('shop.blog.copiedPrivate'))
    } catch {
      toast.error(t('shop.blog.copyFailed'))
    }
  }
  const setPassword = async () => {
    const v = await prompt({
      title: post.has_password ? t('shop.blog.changePassword') : t('shop.blog.setPassword'),
      message: post.has_password ? t('shop.blog.passwordMsgChange') : t('shop.blog.passwordMsgNew'),
      fields: [{ name: 'password', label: t('shop.blog.passwordLabel'), required: true, maxLength: 128, placeholder: 'vd: vip2026' }],
      confirmText: t('shop.common.save'),
    })
    if (!v) return
    if (v.password.length < 4) return void toast.error(t('shop.blog.passwordLabel'))
    await run({ password: v.password }, t('shop.blog.passwordSaved'))
  }
  const removePassword = async () => {
    if (await confirm({ title: t('shop.blog.removePassword'), message: t('shop.blog.removePasswordMsg'), confirmText: t('shop.common.delete'), danger: true }))
      await run({ password: null }, t('shop.blog.passwordRemoved'))
  }
  const vis = (pub: boolean, icon: React.ReactNode, title: string, hint: string) => (
    <button
      type="button"
      role="radio"
      aria-checked={post.is_public === pub}
      disabled={busy}
      onClick={() => post.is_public !== pub && void run({ is_public: pub }, pub ? t('shop.blog.madePublic') : t('shop.blog.madePrivate'))}
      className={cn('flex flex-1 items-start gap-3 rounded-xl border p-3 text-left transition-colors', post.is_public === pub ? 'border-primary bg-primary/5' : 'hover:bg-muted')}
    >
      <span className={cn('mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg', post.is_public === pub ? 'bg-primary text-primary-foreground' : 'bg-muted')}>{icon}</span>
      <span>
        <span className="block text-sm font-medium">{title}</span>
        <span className="block text-xs text-muted-foreground">{hint}</span>
      </span>
    </button>
  )

  return (
    <Panel
      open
      onClose={onClose}
      title={t('shop.blog.share')}
      footer={
        <>
          <Button
            variant="ghost"
            className="mr-auto text-destructive hover:text-destructive"
            disabled={remove.isPending}
            onClick={async () => {
              if (await confirm({ title: t('shop.blog.deletePost'), message: t('shop.blog.deletePostMsg', { title: post.title || t('shop.blog.thisPost') }), confirmText: t('shop.common.delete'), danger: true }))
                remove.mutate(undefined)
            }}
          >
            {t('shop.common.delete')}
          </Button>
          <Button variant="outline" onClick={onClose}>
            {t('shop.common.close')}
          </Button>
          <Button disabled={!dirty || busy} onClick={() => void run({ slug, summary }, t('shop.common.saved'))}>
            {t('shop.common.save')}
          </Button>
        </>
      }
    >
      <div className="grid gap-5">
        <div role="radiogroup" aria-label={t('shop.blog.whoCanView')} className="flex flex-col gap-2 sm:flex-row">
          {vis(false, <Lock className="size-4" />, t('shop.blog.private'), t('shop.blog.privateHint'))}
          {vis(true, <Globe className="size-4" />, t('shop.blog.public'), t('shop.blog.publicHint'))}
        </div>

        <div className={cn('flex items-center gap-2 rounded-xl border bg-muted/30 p-2 pl-3', !post.is_public && 'opacity-60')}>
          <span className="min-w-0 flex-1 truncate font-mono text-xs">{url.replace(/^https?:\/\//, '')}</span>
          <Button size="sm" variant="outline" onClick={copy}>
            <Copy /> {t('shop.blog.copy')}
          </Button>
          <Button size="sm" variant="ghost" asChild>
            <a href={url} target="_blank" rel="noopener noreferrer">
              <ExternalLink /> {t('shop.blog.open')}
            </a>
          </Button>
        </div>

        <div className="divide-y rounded-xl border px-4">
          <SettingRow
            title={t('shop.blog.password')}
            hint={post.has_password ? t('shop.blog.passwordSet') : t('shop.blog.passwordNone')}
            control={
              <span className="flex gap-1">
                <Button size="sm" variant="outline" disabled={busy} onClick={(e) => (e.preventDefault(), void setPassword())}>
                  {post.has_password ? t('shop.blog.change') : t('shop.blog.set')}
                </Button>
                {post.has_password && (
                  <Button size="sm" variant="ghost" className="text-destructive hover:text-destructive" disabled={busy} onClick={(e) => (e.preventDefault(), void removePassword())}>
                    {t('shop.common.delete')}
                  </Button>
                )}
              </span>
            }
          />
          <SettingRow
            title={t('shop.blog.listed')}
            hint={t('shop.blog.listedHint')}
            control={
              <Switch checked={post.is_listed} disabled={busy} onCheckedChange={(v) => void run({ is_listed: v }, v ? t('shop.blog.shownInBlog') : t('shop.blog.hiddenFromBlog'))} />
            }
          />
        </div>

        <Field label={t('shop.blog.slug')}>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs text-muted-foreground">/blog/</span>
            <Input className="font-mono" maxLength={120} autoComplete="off" spellCheck={false} value={slug} onChange={(e) => setSlug(e.target.value)} />
          </div>
        </Field>
        <Field label={t('shop.blog.summary')} hint={t('shop.blog.summaryHint')}>
          <Textarea maxLength={300} rows={3} placeholder={post.excerpt} value={summary} onChange={(e) => setSummary(e.target.value)} />
        </Field>
      </div>
      {confirmUi}
      {promptUi}
    </Panel>
  )
}
