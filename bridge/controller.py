"""Drive the Claude desktop app through CuaDriver's accessibility tools."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any, Iterable, Protocol


class ControllerError(RuntimeError):
    pass


class CuaLike(Protocol):
    def list_windows(self, on_screen_only: bool = False) -> list[dict[str, Any]]: ...
    def get_window_state(
        self,
        pid: int,
        window_id: int,
        *,
        include_screenshot: bool = False,
        max_elements: int = 400,
        max_depth: int = 20,
        session: str | None = None,
    ) -> dict[str, Any]: ...
    def click(
        self,
        pid: int,
        window_id: int,
        *,
        element_token: str | None = None,
        element_index: int | None = None,
        snapshot_id: str | None = None,
        x: int | None = None,
        y: int | None = None,
        session: str | None = None,
    ) -> dict[str, Any]: ...
    def type_text(
        self,
        pid: int,
        window_id: int,
        text: str,
        *,
        element_token: str | None = None,
        element_index: int | None = None,
        snapshot_id: str | None = None,
        session: str | None = None,
        delivery_mode: str | None = None,
    ) -> dict[str, Any]: ...
    def press_key(
        self,
        pid: int,
        window_id: int,
        key: str,
        *,
        modifiers: list[str] | None = None,
        element_token: str | None = None,
        element_index: int | None = None,
        snapshot_id: str | None = None,
        session: str | None = None,
    ) -> dict[str, Any]: ...


@dataclass(frozen=True)
class Element:
    index: int
    token: str
    role: str
    label: str
    value: str
    actions: tuple[str, ...]
    frame: dict[str, Any]
    parent_index: int | None

    @property
    def text(self) -> str:
        return (self.value or "").strip()

    @property
    def area(self) -> float:
        try:
            return float(self.frame.get("w", 0)) * float(self.frame.get("h", 0))
        except (TypeError, ValueError):
            return 0.0


@dataclass(frozen=True)
class Window:
    window_id: int
    pid: int
    app_name: str
    title: str
    bounds: dict[str, Any]
    z_index: int | None
    is_on_screen: bool


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _new_session() -> str:
    return f"bridge-{uuid.uuid4().hex}"


ASSISTANT_PREFIXES = ("claude responded:", "claude:", "assistant:")


def _assistant_reply(
    elements: Iterable[Element],
    base_texts: set[str],
    prompt: str,
) -> str:
    """Return the assistant turn, not page chrome or the user's message."""
    headings: list[str] = []
    for el in elements:
        for text in (el.text, el.label):
            clean = (text or "").strip()
            if not clean:
                continue
            low = clean.lower()
            for prefix in ASSISTANT_PREFIXES:
                if low.startswith(prefix):
                    content = clean[len(prefix):].strip()
                    if content:
                        headings.append(content)
                    break

    if headings:
        # Claude keeps the full transcript in the accessibility tree, so
        # only the newest assistant heading belongs to this request.
        return headings[-1]

    # Fallback for UIs that do not expose a "Claude responded:" heading.
    # Ignore the composer label, status chrome, and the user's own turn.
    chrome_markers = (
        "computer actions available",
        "john’s macbook air",
        "claude is ai and can make mistakes",
        "write your prompt to claude",
        "model:",
        "permission mode:",
        "use the up and down arrow keys",
        "notifications",
    )
    groups: dict[int | None, list[str]] = {}
    for el in elements:
        text = el.text or el.label or ""
        clean = text.strip()
        if not clean or len(clean) < 20:
            continue
        if clean == prompt or clean.startswith("you said:"):
            continue
        low = clean.lower()
        if any(marker in low for marker in chrome_markers):
            continue
        if clean in base_texts:
            continue
        groups.setdefault(el.parent_index, []).append(clean)

    candidates = [
        "\n".join(dict.fromkeys(group))
        for group in groups.values()
        if any(group)
    ]
    return max(candidates, key=len) if candidates else ""


def _window_from_raw(raw: dict[str, Any]) -> Window:
    return Window(
        window_id=_as_int(raw.get("window_id")),
        pid=_as_int(raw.get("pid")),
        app_name=str(raw.get("app_name") or ""),
        title=str(raw.get("title") or ""),
        bounds=raw.get("bounds") or {},
        z_index=raw.get("z_index"),
        is_on_screen=bool(raw.get("is_on_screen", True)),
    )


def _element_from_raw(raw: dict[str, Any]) -> Element:
    frame = raw.get("frame") or {}
    if not isinstance(frame, dict):
        frame = {}
    return Element(
        index=_as_int(raw.get("element_index")),
        token=str(raw.get("element_token") or ""),
        role=str(raw.get("role") or "").lower(),
        label=str(raw.get("label") or ""),
        value=str(raw.get("value") or ""),
        actions=tuple(raw.get("actions") or ()),
        frame=frame,
        parent_index=(
            _as_int(raw.get("parent_index")) if raw.get("parent_index") is not None else None
        ),
    )


def _elements(state: dict[str, Any]) -> list[Element]:
    raw_elements = state.get("elements") or []
    return [_element_from_raw(e) for e in raw_elements if isinstance(e, dict)]





def _choose_window(
    windows: Iterable[dict[str, Any]],
    app_name: str,
    project_name: str = "",
) -> Window:
    wanted = app_name.strip().lower()
    raw_matches = [
        w
        for w in windows
        if wanted in str(w.get("app_name") or "").lower()
        or str(w.get("app_name") or "").lower() in wanted
    ]
    if not raw_matches:
        raise ControllerError(
            f"Claude app window not found (looked for app containing {app_name!r}). "
            "Is Claude running and on the current Space?"
        )
    matches = [_window_from_raw(w) for w in raw_matches]
    on_screen = [w for w in matches if w.is_on_screen]
    pool = on_screen or matches
    if project_name.strip():
        needle = project_name.strip().lower()
        projected = [w for w in pool if needle in (w.title or "").lower()]
        if not projected:
            raise ControllerError(
                f"Claude project {project_name!r} not found. "
                "The bridge is pinned to that project and will not use another window."
            )
        pool = projected
    with_z = [w for w in pool if isinstance(w.z_index, int)]
    if with_z:
        return max(with_z, key=lambda w: w.z_index)
    return pool[0]


def _find_input(elements: Iterable[Element]) -> Element | None:
    best: Element | None = None
    best_score = 0.0
    for el in elements:
        role = el.role
        label = f"{el.label} {el.value}".lower()
        score = 0.0
        if any(k in role for k in ("text", "input", "area", "field", "editor")):
            score += 3.0
        if any(k in label for k in ("message", "prompt", "ask", "send a message", "type a message")):
            score += 4.0
        if el.text:
            score -= 1.0
        # Prefer the largest-ish control; a zero-height node is usually noise.
        if el.frame.get("h", 1) == 0:
            score -= 2.0
        if score > best_score:
            best, best_score = el, score
    return best if best_score > 0 else None


def _find_button(elements: Iterable[Element], words: Iterable[str]) -> Element | None:
    wanted = [w.lower() for w in words]
    best: Element | None = None
    best_score = 0.0
    for el in elements:
        if not any(k in el.role for k in ("button", "link", "tab", "menuitem")):
            continue
        label = el.label.lower()
        score = 0.0
        for word in wanted:
            if word in label:
                score += 3.0 + len(word) * 0.1
        if score > best_score:
            best, best_score = el, score
    return best if best_score > 0 else None


class ClaudeAppController:
    def __init__(
        self,
        cua: CuaLike,
        *,
        app_name: str = "Claude",
        timeout_sec: float = 900,
        poll_sec: float = 2.0,
        stable_polls: int = 3,
        project_name: str = "",
    ) -> None:
        self.cua = cua
        self.app_name = app_name
        self.timeout_sec = timeout_sec
        self.poll_sec = poll_sec
        self.stable_polls = stable_polls
        self.project_name = project_name

    # -- discovery -----------------------------------------------------
    def window(self) -> Window:
        windows = self.cua.list_windows(on_screen_only=False)
        return _choose_window(windows, self.app_name, self.project_name)

    def _state(self, win: Window, session: str | None = None) -> dict[str, Any]:
        state = self.cua.get_window_state(
            win.pid, win.window_id, session=session
        )
        if state.get("degraded_reason") or not state.get("elements"):
            raise ControllerError(
                "Claude's accessibility tree is empty or degraded: "
                f"{state.get('degraded_reason') or 'no elements'}"
            )
        return state

    # -- actions ---------------------------------------------------------
    def new_chat(self) -> str:
        win = self.window()
        session = _new_session()
        state = self._state(win, session)
        elements = _elements(state)

        candidates = _find_button(
            elements,
            ("new chat", "new conversation", "new project", "start new chat", "plus"),
        )
        if candidates is not None and candidates.token:
            self.cua.click(
                win.pid,
                win.window_id,
                element_token=candidates.token,
                session=session,
            )
            return "Started a new chat."

        # Fallback: command-n. This is app-specific and may open a new window.
        self.cua.press_key(
            win.pid,
            win.window_id,
            "n",
            modifiers=["cmd"],
            session=session,
        )
        return "Sent Command+N; if that did not start a chat, click New chat manually."

    def stop(self) -> str:
        win = self.window()
        session = _new_session()
        state = self._state(win, session)
        elements = _elements(state)
        stop = _find_button(elements, ("stop generating", "stop response", "stop"))
        if stop is not None and stop.token:
            self.cua.click(
                win.pid,
                win.window_id,
                element_token=stop.token,
                session=session,
            )
            return "Stopped generation."
        self.cua.press_key(
            win.pid, win.window_id, "escape", session=session
        )
        return "Sent Escape; if generation continued, click Stop manually."

    def status(self) -> dict[str, Any]:
        win = self.window()
        session = _new_session()
        state = self._state(win, session)
        elements = _elements(state)
        stop = _find_button(elements, ("stop generating", "stop response", "stop"))
        return {
            "running": True,
            "window": win.title or win.app_name,
            "busy": stop is not None and bool(stop.token),
            "elements": len(elements),
        }

    # -- main flow --------------------------------------------------------
    def ask(self, prompt: str) -> str:
        prompt = prompt.strip()
        if not prompt:
            raise ControllerError("Empty prompt.")

        win = self.window()
        session = _new_session()
        base_state = self._state(win, session)
        base_elements = _elements(base_state)
        base_texts = {el.text for el in base_elements if len(el.text) >= 20}

        target = _find_input(base_elements)
        if target is None:
            raise ControllerError(
                "Could not find Claude's message box in the accessibility tree. "
                "The app may have changed its UI, or the tree is degraded."
            )

        # Type into the field. CuaDriver's AX write is preferred; it does not
        # steal focus for native controls.
        self.cua.type_text(
            win.pid,
            win.window_id,
            prompt,
            element_token=target.token,
            session=session,
            delivery_mode="foreground",
        )

        # Enter sends in Claude's composer. If the composer has a explicit
        # Send button, Enter still works; this keeps the action count low.
        self.cua.press_key(
            win.pid,
            win.window_id,
            "return",
            session=session,
        )

        deadline = time.monotonic() + self.timeout_sec
        last_reply = ""
        stable = 0

        while time.monotonic() < deadline:
            time.sleep(self.poll_sec)
            state = self._state(win, session)
            elements = _elements(state)

            reply = _assistant_reply(elements, base_texts, prompt)

            stop = _find_button(elements, ("stop generating", "stop response", "stop"))
            generating = stop is not None and bool(stop.token)

            if generating:
                stable = 0
            elif reply == last_reply:
                stable += 1
            else:
                stable = 0
                last_reply = reply

            if stable >= self.stable_polls and last_reply.strip():
                return last_reply

        raise ControllerError(
            f"Timed out after {self.timeout_sec:.0f}s waiting for Claude to finish."
        )
