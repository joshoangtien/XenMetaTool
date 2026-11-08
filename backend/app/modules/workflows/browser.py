"""Browser steps, in the spirit of Automa: open a browser, go to pages, click, type, read, screenshot.

One browser per run, shared by every browser step (and every loop pass and repeat) of that run, closed when the
run ends however it ends. Driven by CloakBrowser (stealth Chromium + Playwright API): same machine, same network.
Shown or hidden (`headless`) is chosen on the Open step; a backend with no screen always runs hidden.

The binary is CloakBrowser's patched Chromium by default. Set `workflows.browser_path` (or `XENMETA_BROWSER_PATH`)
only to force a different executable (tests / custom builds) — that skips the stealth binary.

A profile keeps cookies and sign-ins between runs: one folder per workflow, or the account's own folder, the same
one the desktop app opens with "Open in Chrome". Chromium can't open a folder twice, so close that window first.
"""

import asyncio
import ipaddress
import os
import re
import socket
import sys
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

from app.core.config import get_settings
from app.db import session_scope
from app.modules.system.models import Setting
from app.modules.workflows.nodes import NodeContext, NodeError, NodeResult, NodeType, private_network_allowed
from app.modules.workflows.template import to_text

ID = re.compile(r"^[A-Za-z0-9]{1,64}$")
FILE = re.compile(r"^[A-Za-z0-9_-]{1,80}\.png$")


def files_dir(run_id: str) -> Path:
    if not ID.match(run_id):
        raise ValueError("bad run id")
    return get_settings().data_dir / "workflow-files" / run_id


def _setting(key: str) -> str:
    with session_scope() as s:
        row = s.get(Setting, key)
    return (row.value if row else "").strip()


def browser_executable() -> str | None:
    """Optional override; empty means CloakBrowser picks its own stealth Chromium."""
    return _setting("workflows.browser_path") or os.environ.get("XENMETA_BROWSER_PATH", "") or None


def _cloak_key_from_dotenv() -> str:
    """CLOAKBROWSER_* is outside XENMETA_ prefix, so Settings ignores it — read .env ourselves."""
    try:
        from dotenv import dotenv_values

        from app.core.config import BACKEND_DIR

        return (dotenv_values(BACKEND_DIR / ".env").get("CLOAKBROWSER_LICENSE_KEY") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def cloak_license_key() -> str | None:
    """License for the CloakBrowser binary: Settings → env → backend/.env → ~/.cloakbrowser/license.key."""
    configured = (
        _setting("workflows.cloakbrowser_key")
        or os.environ.get("CLOAKBROWSER_LICENSE_KEY", "").strip()
        or _cloak_key_from_dotenv()
    )
    try:
        from cloakbrowser.license import resolve_license_key

        return resolve_license_key(configured or None)
    except ImportError:  # pragma: no cover
        return configured or None


def cloak_claim_url() -> str:
    try:
        from cloakbrowser.license import claim_link, get_claim_code

        return claim_link(get_claim_code())
    except Exception:  # noqa: BLE001 — package missing / cache unusable
        return "https://cloakbrowser.dev/"


def has_display() -> bool:
    if sys.platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


class BrowserSession:
    """The run's browser. Created on the first browser step, closed by the engine when the run ends."""

    def __init__(self, workflow_id: str, owner: str | None) -> None:
        self.workflow_id = workflow_id
        self.owner = owner
        self._browser: Any = None
        self._context: Any = None
        self.page: Any = None
        self._settings: tuple | None = None  # what it was opened with: same settings → reuse it
        self._resolved: dict[str, bool] = {}

    @property
    def is_open(self) -> bool:
        return self.page is not None

    async def open(self, p: "OpenParams", log) -> Any:
        try:
            from cloakbrowser import launch_async, launch_persistent_context_async
        except ImportError:  # pragma: no cover
            raise NodeError("Browser steps need the cloakbrowser package on the backend") from None
        wanted = (p.headless, p.profile, p.account_id, p.width, p.height)
        if self.is_open and wanted == self._settings and not self.page.is_closed():
            return self.page  # a repeat or a loop pass: keep the window, its tabs and its sign-ins
        if self.is_open:
            await self.close()

        headless = p.headless
        if not headless and not has_display():
            log("No screen on the backend: running the browser hidden")
            headless = True
        license_key = cloak_license_key()
        if not license_key:
            raise NodeError(
                "CloakBrowser needs a free license key. Open "
                f"{cloak_claim_url()} — then paste the cb_… key in Settings "
                "(workflows.cloakbrowser_key) or set CLOAKBROWSER_LICENSE_KEY"
            )
        exe = browser_executable()
        args = ["--no-first-run", "--no-default-browser-check"]
        launch: dict[str, Any] = {"headless": headless, "args": args, "license_key": license_key}
        if exe:
            launch["executable_path"] = exe
        viewport = {"width": p.width, "height": p.height}

        try:
            profile = self._profile_dir(p)
            if profile:
                profile.mkdir(parents=True, exist_ok=True)
                self._context = await launch_persistent_context_async(str(profile), viewport=viewport, **launch)
                self.page = self._context.pages[0] if self._context.pages else await self._context.new_page()
            else:
                self._browser = await launch_async(**launch)
                self._context = await self._browser.new_context(viewport=viewport)
                self.page = await self._context.new_page()
        except Exception as e:
            await self.close()
            text = str(e)
            name = type(e).__name__
            if name == "CloakBrowserLicenseError" or "license" in text.lower():
                raise NodeError(
                    "CloakBrowser license rejected. Claim a free key at "
                    f"{cloak_claim_url()} then save it in Settings, or: {text.splitlines()[0][:200]}"
                ) from None
            if "Executable doesn't exist" in text or "ensure_binary" in text or "download" in text.lower():
                raise NodeError(
                    "No CloakBrowser binary: install with `pip install cloakbrowser` "
                    "(first launch downloads Chromium), or set workflows.browser_path"
                ) from None
            if "ProcessSingleton" in text or "user data directory is already in use" in text:
                raise NodeError("This profile is open in another Chrome window: close it and run again") from None
            raise NodeError(f"Cannot start the browser: {text.splitlines()[0][:300]}") from None

        self._settings = wanted
        if not private_network_allowed():
            await self._context.route("**/*", self._guard)
        log(f"Browser opened ({'hidden' if headless else 'visible'}{', profile' if profile else ''})")
        return self.page

    def _profile_dir(self, p: "OpenParams") -> Path | None:
        root = get_settings().data_dir
        if p.profile == "workflow":
            return root / "workflow-profiles" / self.workflow_id
        if p.profile == "account":
            if not ID.match(p.account_id):
                raise NodeError("Choose the account whose profile to use")
            from app.modules.accounts.models import Account

            with session_scope() as s:
                if s.get(Account, p.account_id) is None:
                    raise NodeError("That account no longer exists")
            return root / "profiles" / p.account_id  # the desktop app's "Open in Chrome" folder
        return None

    async def _guard(self, route: Any) -> None:
        """Server installs: pages can't reach into the server's own network (same rule as HTTP Request)."""
        host = urlsplit(route.request.url).hostname or ""
        if route.request.url.startswith(("data:", "blob:", "about:")):
            await route.continue_()
            return
        if host not in self._resolved:
            try:
                infos = await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)
                self._resolved[host] = all(ipaddress.ip_address(i[4][0]).is_global for i in infos)
            except (socket.gaierror, ValueError):
                self._resolved[host] = False
        if self._resolved[host]:
            await route.continue_()
        else:
            await route.abort("blockedbyclient")

    async def current(self, log) -> Any:
        if not self.is_open:
            await self.open(OpenParams(), log)
        return self.page

    async def close(self) -> None:
        # CloakBrowser patches Browser/Context.close() to also stop Playwright.
        for closer in (self._context, self._browser):
            if closer is None:
                continue
            try:
                await closer.close()
            except Exception:  # noqa: BLE001,S110 — already gone (window closed by hand)
                pass
        self._browser = self._context = self.page = None
        self._settings = None


def _ms(seconds: float) -> float:
    return seconds * 1000


def _friendly(e: Exception, what: str) -> NodeError:
    name = type(e).__name__
    if name == "TimeoutError":
        return NodeError(f"Timed out waiting for {what}")
    if isinstance(e, NodeError):
        return e
    return NodeError(f"{what}: {str(e).splitlines()[0][:300]}")


class _Text(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def _strings(cls, v: Any, info) -> Any:
        field = cls.model_fields[info.field_name]
        return to_text(v) if field.annotation is str else v


class OpenParams(_Text):
    headless: bool = False  # False = the window is shown
    url: str = Field(default="", max_length=4000)
    profile: Literal["none", "workflow", "account"] = "none"
    account_id: str = Field(default="", max_length=64)
    width: int = Field(default=1280, ge=320, le=3840)
    height: int = Field(default=800, ge=240, le=2160)


def _check_url(url: str) -> str:
    url = url.strip()
    if urlsplit(url).scheme not in ("http", "https"):
        raise NodeError("URL must start with http:// or https://")
    return url


async def _open(ctx: NodeContext, p: OpenParams) -> NodeResult:
    session = ctx.browser()
    page = await session.open(p, ctx.log)
    if p.url:
        try:
            await page.goto(_check_url(p.url))
        except Exception as e:  # noqa: BLE001
            raise _friendly(e, p.url) from None
    return NodeResult({"url": page.url, "title": await page.title()})


class GotoParams(_Text):
    url: str = Field(min_length=1, max_length=4000)
    wait_until: Literal["load", "domcontentloaded", "networkidle"] = "load"
    timeout: float = Field(default=30, ge=1, le=300)


async def _goto(ctx: NodeContext, p: GotoParams) -> NodeResult:
    page = await ctx.browser().current(ctx.log)
    url = _check_url(p.url)
    ctx.log(f"Go to {url}")
    try:
        response = await page.goto(url, wait_until=p.wait_until, timeout=_ms(p.timeout))
    except Exception as e:  # noqa: BLE001
        raise _friendly(e, url) from None
    return NodeResult({"url": page.url, "title": await page.title(), "status": response.status if response else None})


class ClickParams(_Text):
    selector: str = Field(min_length=1, max_length=1000)
    button: Literal["left", "right", "middle"] = "left"
    double: bool = False
    timeout: float = Field(default=30, ge=1, le=300)


async def _click(ctx: NodeContext, p: ClickParams) -> NodeResult:
    page = await ctx.browser().current(ctx.log)
    ctx.log(f"Click {p.selector}")
    try:
        target = page.locator(p.selector).first
        if p.double:
            await target.dblclick(button=p.button, timeout=_ms(p.timeout))
        else:
            await target.click(button=p.button, timeout=_ms(p.timeout))
    except Exception as e:  # noqa: BLE001
        raise _friendly(e, p.selector) from None
    return NodeResult({"url": page.url})


class TypeParams(_Text):
    selector: str = Field(min_length=1, max_length=1000)
    text: str = Field(default="", max_length=100_000)
    clear: bool = True
    press_enter: bool = False
    delay_ms: int = Field(default=0, ge=0, le=1000)  # between keys, to type like a person
    timeout: float = Field(default=30, ge=1, le=300)


async def _type(ctx: NodeContext, p: TypeParams) -> NodeResult:
    page = await ctx.browser().current(ctx.log)
    ctx.log(f"Type into {p.selector}")  # never the text: it may be a password
    try:
        target = page.locator(p.selector).first
        if p.clear:
            await target.fill("", timeout=_ms(p.timeout))
        if p.delay_ms:
            await target.press_sequentially(p.text, delay=p.delay_ms, timeout=_ms(p.timeout) + len(p.text) * p.delay_ms)
        elif p.clear:
            await target.fill(p.text, timeout=_ms(p.timeout))
        else:
            await target.press_sequentially(p.text, timeout=_ms(p.timeout))
        if p.press_enter:
            await target.press("Enter", timeout=_ms(p.timeout))
    except Exception as e:  # noqa: BLE001
        raise _friendly(e, p.selector) from None
    return NodeResult({"typed": len(p.text)})


# "filled": wait until the element's value / text is non-empty — e.g. a captcha token field after it resolves.
WAIT_STATES = ("visible", "hidden", "attached", "detached", "filled")


class WaitForParams(_Text):
    selector: str = Field(min_length=1, max_length=1000)
    state: Literal[WAIT_STATES] = "visible"  # type: ignore[valid-type]
    timeout: float = Field(default=30, ge=1, le=600)


async def _wait_for(ctx: NodeContext, p: WaitForParams) -> NodeResult:
    page = await ctx.browser().current(ctx.log)
    ctx.log(f"Wait for {p.selector} ({p.state})")
    try:
        locator = page.locator(p.selector).first
        if p.state == "filled":
            # a form field (or any element) that has a non-empty value or text; polls in the page
            await locator.wait_for(state="attached", timeout=_ms(p.timeout))
            await page.wait_for_function(
                "el => { const v = (el.value ?? el.textContent ?? '').trim(); return v.length > 0; }",
                arg=await locator.element_handle(),
                timeout=_ms(p.timeout),
            )
        else:
            await locator.wait_for(state=p.state, timeout=_ms(p.timeout))
    except Exception as e:  # noqa: BLE001
        raise _friendly(e, p.selector) from None
    return NodeResult({"found": p.state in ("visible", "attached", "filled")})


class ExtractParams(_Text):
    selector: str = Field(min_length=1, max_length=1000)
    attribute: str = Field(default="", max_length=100)  # empty = visible text; "value" for inputs
    all: bool = False
    timeout: float = Field(default=30, ge=1, le=300)


async def _extract(ctx: NodeContext, p: ExtractParams) -> NodeResult:
    page = await ctx.browser().current(ctx.log)
    try:
        loc = page.locator(p.selector)
        await loc.first.wait_for(state="attached", timeout=_ms(p.timeout))

        async def read(el: Any) -> Any:
            if not p.attribute:
                return (await el.inner_text()).strip()
            if p.attribute == "value":
                return await el.input_value()
            return await el.get_attribute(p.attribute)

        if p.all:
            values = [await read(el) for el in (await loc.all())[:1000]]
            return NodeResult({"values": values, "count": len(values)})
        return NodeResult({"value": await read(loc.first)})
    except Exception as e:  # noqa: BLE001
        raise _friendly(e, p.selector) from None


KIND_OF_INPUT = "el => el.tagName.toLowerCase() + ':' + (el.type || '')"


class FillField(BaseModel):
    key: str = Field(min_length=1, max_length=1000)  # the input's selector
    value: Any = ""


class FillParams(_Text):
    fields: list[FillField] = Field(min_length=1, max_length=50)
    submit: str = Field(default="", max_length=1000)  # selector of the button to click afterwards
    delay_ms: int = Field(default=0, ge=0, le=1000)
    timeout: float = Field(default=30, ge=1, le=300)


async def _fill(ctx: NodeContext, p: FillParams) -> NodeResult:
    """Several inputs in one step, then optionally the submit button. Values are never logged."""
    page = await ctx.browser().current(ctx.log)
    ctx.log(f"Fill {len(p.fields)} field(s)" + (f", then click {p.submit}" if p.submit else ""))
    current = ""
    try:
        for f in p.fields:
            current = f.key
            target = page.locator(f.key).first
            text = to_text(f.value)
            tag = await target.evaluate(KIND_OF_INPUT, timeout=_ms(p.timeout))
            if tag.startswith("select"):
                await target.select_option(text, timeout=_ms(p.timeout))
            elif tag in ("input:checkbox", "input:radio"):
                await target.set_checked(text.lower() in ("1", "true", "yes", "on"), timeout=_ms(p.timeout))
            elif p.delay_ms:
                await target.fill("", timeout=_ms(p.timeout))
                await target.press_sequentially(text, delay=p.delay_ms)
            else:
                await target.fill(text, timeout=_ms(p.timeout))
        if p.submit:
            current = p.submit
            await page.locator(p.submit).first.click(timeout=_ms(p.timeout))
    except Exception as e:  # noqa: BLE001
        raise _friendly(e, current) from None
    return NodeResult({"filled": len(p.fields), "submitted": bool(p.submit)})


class CheckParams(_Text):
    success: str = Field(min_length=1, max_length=1000)  # selector that means it worked, e.g. text=Thành công
    failure: str = Field(default="", max_length=1000)  # selector that means it didn't, e.g. .error
    timeout: float = Field(default=30, ge=1, le=600)


async def _check(ctx: NodeContext, p: CheckParams) -> NodeResult:
    """Wait for whichever comes first, the success or the failure element, and follow that branch."""
    page = await ctx.browser().current(ctx.log)
    ctx.log(f"Waiting for {p.success}" + (f" or {p.failure}" if p.failure else ""))
    watched = {"success": page.locator(p.success).first}
    if p.failure:
        watched["failure"] = page.locator(p.failure).first
    timeout = _ms(p.timeout)
    tasks = {asyncio.create_task(loc.wait_for(state="visible", timeout=timeout)): name for name, loc in watched.items()}
    pending = set(tasks)
    try:
        while pending:
            done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                if task.exception() is None:
                    outcome = tasks[task]
                    loc = watched[outcome]
                    try:
                        text = (await loc.inner_text(timeout=2000)).strip()[:2000]
                    except Exception:  # noqa: BLE001 — gone again already: the outcome still stands
                        text = ""
                    ctx.log(f"Result: {outcome}" + (f" — {text[:200]}" if text else ""))
                    return NodeResult({"result": outcome, "text": text, "url": page.url}, outcome)
    finally:
        for task in pending:
            task.cancel()
    raise NodeError(f"Neither the success nor the failure element appeared within {p.timeout:g}s")


class ScreenshotParams(_Text):
    full_page: bool = False
    selector: str = Field(default="", max_length=1000)  # empty = the page


async def _screenshot(ctx: NodeContext, p: ScreenshotParams) -> NodeResult:
    page = await ctx.browser().current(ctx.log)
    folder = files_dir(ctx.run_id)
    folder.mkdir(parents=True, exist_ok=True)
    n = len(list(folder.glob(f"{ctx.node_id}-*.png"))) + 1
    name = f"{ctx.node_id}-{n}.png"
    try:
        if p.selector:
            await page.locator(p.selector).first.screenshot(path=str(folder / name))
        else:
            await page.screenshot(path=str(folder / name), full_page=p.full_page)
    except Exception as e:  # noqa: BLE001
        raise _friendly(e, p.selector or "the page") from None
    return NodeResult({"file": name, "url": page.url})


# Toasts (Element Plus `.el-message`, notifications, snackbars) appear and disappear on their own, so reading once
# after an action usually misses them. "watch" installs a DOM observer that buffers every matching message as it
# appears; "read" returns and clears the buffer. Put "watch" before the action, "read" after.
_TOAST_WATCH = """(selector) => {
  if (!window.__xmToast) {
    window.__xmToast = { buf: [], sel: selector, seen: new WeakSet() };
    const t = window.__xmToast;
    const grab = (node) => {
      if (!node || node.nodeType !== 1) return;
      const els = [];
      if (node.matches && node.matches(t.sel)) els.push(node);
      if (node.querySelectorAll) els.push(...node.querySelectorAll(t.sel));
      for (const el of els) {
        if (t.seen.has(el)) continue;
        t.seen.add(el);
        const text = (el.innerText || el.textContent || '').trim();
        if (text) t.buf.push(text);
      }
    };
    t.obs = new MutationObserver((muts) => { for (const m of muts) for (const n of m.addedNodes) grab(n); });
    t.obs.observe(document.documentElement, { childList: true, subtree: true });
    document.querySelectorAll(t.sel).forEach(grab);
  } else {
    window.__xmToast.sel = selector;
  }
}"""
_TOAST_READ = "() => { const t = window.__xmToast; if (!t) return []; const b = t.buf; t.buf = []; return b; }"


class ToastParams(_Text):
    action: Literal["watch", "read"] = "read"
    selector: str = Field(default=".el-message, .el-notification", max_length=1000)
    wait: float = Field(default=0, ge=0, le=60)  # read: poll up to this long for at least one message


async def _toast(ctx: NodeContext, p: ToastParams) -> NodeResult:
    page = await ctx.browser().current(ctx.log)
    if p.action == "watch":
        await page.evaluate(_TOAST_WATCH, p.selector)
        ctx.log(f"Watching toasts ({p.selector})")
        return NodeResult({"watching": True})
    deadline = asyncio.get_running_loop().time() + p.wait
    toasts: list[str] = []
    while True:
        try:
            toasts.extend(await page.evaluate(_TOAST_READ))
        except Exception:  # noqa: BLE001 — a navigation can wipe the buffer; report what we have
            break
        if toasts or asyncio.get_running_loop().time() >= deadline:
            break
        await asyncio.sleep(0.25)
    if toasts:
        ctx.log("Toasts: " + " | ".join(toasts)[:500])
    return NodeResult({"toasts": toasts, "last": toasts[-1] if toasts else "", "count": len(toasts)})


class NoParams(BaseModel):
    pass


async def _close(ctx: NodeContext, p: NoParams) -> NodeResult:
    session = ctx.browser()
    was_open = session.is_open
    await session.close()
    if was_open:
        ctx.log("Browser closed")
    return NodeResult({"closed": was_open})


BROWSER = "workflows.browser"
BROWSER_NODES: dict[str, NodeType] = {
    "browser.open": NodeType(OpenParams, _open, permission=BROWSER),
    "browser.goto": NodeType(GotoParams, _goto, permission=BROWSER),
    "browser.click": NodeType(ClickParams, _click, permission=BROWSER),
    "browser.type": NodeType(TypeParams, _type, permission=BROWSER),
    "browser.wait": NodeType(WaitForParams, _wait_for, permission=BROWSER),
    "browser.fill": NodeType(FillParams, _fill, permission=BROWSER),
    "browser.check": NodeType(CheckParams, _check, outputs=("success", "failure"), permission=BROWSER),
    "browser.extract": NodeType(ExtractParams, _extract, permission=BROWSER),
    "browser.toast": NodeType(ToastParams, _toast, permission=BROWSER),
    "browser.screenshot": NodeType(ScreenshotParams, _screenshot, permission=BROWSER),
    "browser.close": NodeType(NoParams, _close, permission=BROWSER),
}
