"""浅色工具面板：原生纯色容器、矢量卡片和缓存的小型圆角控件。"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from PIL import Image, ImageColor, ImageDraw, ImageTk

# 固定浅色主题；大面积区域使用原生纯色，不生成背景图片。
BG = "#F3F5F9"
PANEL = BG
HEAD_BG = BG
CARD = "#FFFFFF"
CARD2 = "#F0F3F8"
CARD3 = "#DFE6F0"
SEP = "#DEE5EF"
TEXT = "#18263B"
TEXT2 = "#47566C"
TEXT3 = "#62718A"
BLUE = "#2563EB"
GREEN = "#16804A"
RED = "#D63C4C"
YELLOW = "#A66A00"
ORANGE = "#C45C10"

FONT = "Microsoft YaHei UI"
FS = 10                 # 正文字号
FS_SMALL = 9
FS_TITLE = 15

CARD_RADIUS = 18        # 大圆角，但不至于像药丸
BTN_RADIUS = 11
PILL_RADIUS = 20

_img_cache: dict[tuple, ImageTk.PhotoImage] = {}


def _schedule_paint(widget, draw) -> None:
    """同一窗口分批绘制，批次之间把事件循环交还给输入和定时器。"""
    root = widget.winfo_toplevel()
    pending = getattr(root, "_theme_paints", None)
    if pending is None:
        pending = {}
        root._theme_paints = pending
    pending[(widget, draw.__name__)] = draw
    if getattr(root, "_theme_paint_scheduled", False):
        return
    root._theme_paint_scheduled = True

    def flush():
        deadline = time.perf_counter() + 0.008
        while pending:
            key = next(iter(pending))
            callback = pending.pop(key)
            if key[0].winfo_exists():
                callback()
            if time.perf_counter() >= deadline:
                break
        if pending:
            root.after(1, flush)
        else:
            root._theme_paint_scheduled = False

    root.after(1, flush)


def round_image(w: int, h: int, radius: int, color: str,
                outline: str | None = None, width: int = 1,
                outside: str | None = None) -> ImageTk.PhotoImage:
    """生成抗锯齿圆角矩形，带缓存。

    outside: 圆角外填充色。⚠️ 不要留空 —— Tk 的 Canvas 会把 RGBA 里
    alpha=0 的像素**画成黑色**，这就是圆角处那四个「黑角」。传父容器的
    实际底色即可（开关、按钮这类小控件传自己所在的卡片色）。
    """
    w, h = max(1, int(w)), max(1, int(h))
    radius = max(0, min(int(radius), min(w, h) // 2))
    key = (w, h, radius, color, outline, width, outside)
    cached = _img_cache.get(key)
    if cached is not None:
        return cached
    # 直角 + 无描边：不需要抗锯齿，直接铺一块色。大面积容器（左右栏、
    # 页面容器）都是 radius=0，走这条快路径能省掉整个超采样流程
    if radius <= 0 and not outline:
        img = Image.new("RGB", (w, h), ImageColor.getrgb(color))
        photo = ImageTk.PhotoImage(img)
        if len(_img_cache) > 400:
            _img_cache.clear()
        _img_cache[key] = photo
        return photo
    # 简约档只做 2x 超采样 + BILINEAR：圆角已经够顺滑，
    # 没必要在低配机上为 4x + LANCZOS 多花几倍时间
    scale = 2
    base = (ImageColor.getrgb(outside) + (255,)) if outside else (0, 0, 0, 0)
    img = Image.new("RGBA", (w * scale, h * scale), base)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        (0, 0, w * scale - 1, h * scale - 1),
        radius=radius * scale,
        fill=color,
        outline=outline,
        width=width * scale if outline else 0,
    )
    img = img.resize((w, h), Image.BILINEAR if scale == 2 else Image.LANCZOS)
    photo = ImageTk.PhotoImage(img)
    if len(_img_cache) > 400:                   # 别无限涨
        _img_cache.clear()
    _img_cache[key] = photo
    return photo


def round_points(x1: float, y1: float, x2: float, y2: float,
                 r: float) -> list[float]:
    """圆角矩形的多边形点集（配合 create_polygon(smooth=True)）。

    简约档用矢量代替贴图：不用建 PIL 图、不用超采样、不用 resize，
    窗口随便缩放也不掉帧。
    """
    r = max(0.0, min(float(r), (x2 - x1) / 2, (y2 - y1) / 2))
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


def toggle_image(w: int, h: int, on: bool, track: str, bg: str,
                 knob: str = "#FFFFFF") -> ImageTk.PhotoImage:
    """把开关的「轨道 + 滑块」画成一整张图。

    为什么不能分两张：滑块是圆的，但它的贴图是个正方形，圆角外必须
    填一个颜色 —— 填轨道色就在胶囊外面戳出绿方块，填底色就在绿轨道上
    留下白方块（用户看到的「按钮是方的」就是这个）。合成一张图后只有
    胶囊自己的圆角，怎么放大都干净。
    """
    w, h = max(2, int(w)), max(4, int(h))
    key = ("toggle", w, h, bool(on), track, bg, knob)
    cached = _img_cache.get(key)
    if cached is not None:
        return cached
    S = 4
    img = Image.new("RGB", (w * S, h * S), bg)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w * S - 1, h * S - 1),
                        radius=(h * S) // 2, fill=track)
    r = (h // 2 - 2) * S
    cy = (h * S) // 2
    cx = (w - h // 2) * S if on else (h // 2) * S
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=knob)
    img = img.resize((w, h), Image.LANCZOS)
    photo = ImageTk.PhotoImage(img)
    if len(_img_cache) > 400:
        _img_cache.clear()
    _img_cache[key] = photo
    return photo


class FlatPane(tk.Canvas):
    """支持 Canvas 布局和滚动的纯色容器。"""
    def __init__(self, master, fill: str = BG, **kw):
        super().__init__(master, highlightthickness=0, bd=0, bg=fill, **kw)


class RoundCard(tk.Canvas):
    """圆角卡片容器。子控件放进 .body。"""

    def __init__(self, master, radius: int = CARD_RADIUS, fill: str = CARD,
                 pad: int = 0, bottom_band: int = 0,
                 bg: str = BG, **kw):
        super().__init__(master, highlightthickness=0, bd=0, bg=bg, **kw)
        self.radius = radius
        self.fill = fill
        self.pad = pad
        self.bottom_band = bottom_band
        self.body = tk.Frame(self, bg=fill, bd=0)
        self._win = self.create_window(pad, pad, anchor="nw", window=self.body)
        self._bg_id = None
        self._drawn_size = None
        self._autosize = True
        self.bind("<Configure>", lambda _e: self._request_redraw())
        self.body.bind("<Configure>", self._sync_height)
        self._height_pending = False
        self._content_binding = self.winfo_toplevel().bind(
            "<Configure>", self._content_configure, add=True)

    def _content_configure(self, event) -> None:
        if not str(event.widget).startswith(str(self.body) + "."):
            return
        if self._height_pending:
            return
        self._height_pending = True
        self.after_idle(self._sync_content_height)

    def _sync_content_height(self) -> None:
        self._height_pending = False
        self._sync_height()
        self._request_redraw()

    def destroy(self) -> None:
        self.winfo_toplevel().unbind("<Configure>", self._content_binding)
        super().destroy()

    def _cur_height(self) -> int:
        """当前请求高度（像素）。

        ⚠️ Tk 的 Canvas 默认 height 是字符串 "7c"（7 厘米），直接 int() 会抛
        ValueError: invalid literal for int() with base 10: '7c' ——
        内容第一次 Configure 时就会踩到，日志里刷一屏 Tkinter 回调异常。
        """
        try:
            return int(float(self["height"]))
        except Exception:
            try:
                return int(self.winfo_reqheight())
            except Exception:
                return 0

    def _sync_height(self, _event=None) -> None:
        """让画布高度跟着内容走，不用手写固定尺寸。"""
        if not self._autosize:
            return
        need = (self.body.winfo_reqheight() + self.pad * 2
                + self.bottom_band)
        if abs(need - self._cur_height()) > 2:
            self.configure(height=need)

    def _request_redraw(self) -> None:
        self.itemconfigure(self._win,
                           width=max(1, self.winfo_width() - self.pad * 2),
                           height=max(1, self.winfo_height() - self.pad * 2 - self.bottom_band))
        _schedule_paint(self, self._redraw)

    def _redraw(self, event=None) -> None:
        w, h = self.winfo_width(), self.winfo_height()
        if (w, h) == self._drawn_size:
            return
        points = round_points(0.5, 0.5, w - 0.5, h - 0.5, self.radius)
        if self._bg_id is None:
            self._bg_id = self.create_polygon(points, smooth=True, fill=self.fill,
                                              outline=SEP, width=1)
            self.tag_lower(self._bg_id)
        else:
            self.coords(self._bg_id, *points)
        self._drawn_size = (w, h)

    def refresh(self) -> None:
        """往 .body 里动态增删控件之后必须调一次。

        卡片里的 body 高度是画布窗口项**强制**的，新加的控件没有空间就
        不会 map（也不触发 body 的 <Configure>），表现为「加了控件但看不见」。
        这里先放开强制高度，让 body 按自己的需求尺寸重新算，再同步画布。
        """
        try:
            self.itemconfig(self._win, height=0)
            self.update_idletasks()
            need = self.body.winfo_reqheight() + self.pad * 2
            if abs(need - int(self["height"])) > 0:
                self.configure(height=need)
            self.update_idletasks()
            self._redraw()
        except Exception:
            pass

class WinButton(tk.Canvas):
    """窗口控制按钮（最小化 / 最大化 / 关闭）。

    去标题栏后系统那三个按钮没了，自己画。默认是极淡的灰线，
    悬停才浮出来 —— 不抢视线，但指到就知道能点。
    """

    def __init__(self, master, kind: str, command=None, bg: str = HEAD_BG,
                 size: int = 30, **kw):
        super().__init__(master, width=size, height=size,
                         highlightthickness=0, bd=0, bg=bg,
                         cursor="hand2", **kw)
        self._kind = kind
        self._bg = bg
        self._size = size
        self._hover = False
        # 关闭键悬停用红色，和系统习惯一致
        self._hover_fill = "#E81123" if kind == "close" else CARD3
        self._draw()
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._command = command

    def _on_enter(self, _e=None):
        self._hover = True
        self._draw()

    def _on_leave(self, _e=None):
        self._hover = False
        self._draw()

    def _on_release(self, e):
        if 0 <= e.x <= self._size and 0 <= e.y <= self._size and self._command:
            self._command()

    def _draw(self) -> None:
        self.delete("all")
        s = self._size
        if self._hover:
            fill = self._hover_fill
            photo = round_image(s, s, 8, color=fill, outside=self._bg)
            self.create_image(0, 0, anchor="nw", image=photo)
            self._photo = photo
            fg = "#FFFFFF" if self._kind == "close" else TEXT
        else:
            fg = TEXT3

        cx = cy = s / 2
        w = 2 if self._kind == "close" else 1.6
        if self._kind == "close":
            # ×
            cv = 4.5
            self.create_line(cx - cv, cy - cv, cx + cv, cy + cv,
                             fill=fg, width=w, capstyle="round")
            self.create_line(cx - cv, cy + cv, cx + cv, cy - cv,
                             fill=fg, width=w, capstyle="round")
        elif self._kind == "max":
            # □
            r = 4.5
            self.create_rectangle(cx - r, cy - r, cx + r, cy + r,
                                  outline=fg, width=w)
        elif self._kind == "restore":
            # 两个叠起来的小方框（还原）
            r = 3.6
            self.create_rectangle(cx - r + 1.6, cy - r - 0.6,
                                  cx + r + 0.8, cy + r - 3.0,
                                  outline=fg, width=w)
            self.create_rectangle(cx - r - 0.8, cy - r + 2.2,
                                  cx + r - 1.6, cy + r + 0.4,
                                  outline=fg, width=w)
        else:
            # ─
            self.create_line(cx - 5, cy, cx + 5, cy,
                             fill=fg, width=w, capstyle="round")


class TextLog(tk.Text):
    """日志使用原生文本控件，换行和滚动交给 Tk。"""
    def __init__(self, master, font=None, fg: str = TEXT2,
                 padding: int = 10, line_gap: int = 3, **kw):
        super().__init__(master, font=font or (FONT, FS_SMALL), fg=fg,
                         bg=CARD, bd=0, highlightthickness=0, wrap="word",
                         padx=padding, pady=padding, spacing3=line_gap,
                         state="disabled", **kw)

    def append(self, line: str) -> None:
        self.configure(state="normal")
        self.insert("end", line + "\n")
        if int(self.index("end-1c").split(".")[0]) > 2000:
            self.delete("1.0", "501.0")
        self.configure(state="disabled")
        self.see("end")

    def clear(self) -> None:
        self.configure(state="normal")
        self.delete("1.0", "end")
        self.configure(state="disabled")

    def set_fg(self, color: str) -> None:
        self.configure(fg=color)


class RoundButton(tk.Canvas):
    """圆角按钮，带 hover / 按下反馈。"""

    def __init__(self, master, text: str, command=None, width: int = 96,
                 height: int = 32, radius: int = BTN_RADIUS,
                 fill: str = CARD2, fg: str = TEXT, hover: str = CARD3,
                 font_size: int = FS, bold: bool = False, bg: str = CARD, **kw):
        # bg 必须是「父容器」的颜色：画布底色和圆角外露出的就是这个色，
        # 写死成窗口背景会在卡片里挖出四个暗角
        super().__init__(master, width=width, height=height,
                         highlightthickness=0, bd=0, bg=bg, **kw)
        self._text = text
        self._command = command
        self._fill = fill
        self._hover = hover
        self._fg = fg
        self._radius = radius
        self._font = (FONT, font_size, "bold") if bold else (FONT, font_size)
        self._enabled = True
        self._draw(fill)
        self.bind("<Enter>", lambda _e: self._draw(self._hover))
        self.bind("<Leave>", lambda _e: self._draw(self._fill))
        self.bind("<ButtonPress-1>", lambda _e: self._draw(self._hover))
        self.bind("<ButtonRelease-1>", self._on_release)

    def _draw(self, color: str) -> None:
        self.delete("all")
        w, h = int(self["width"]), int(self["height"])
        photo = round_image(w, h, self._radius, color=color, outside=self.cget('bg'))
        self.create_image(0, 0, anchor="nw", image=photo)
        self._photo = photo
        fg = self._fg if self._enabled else TEXT3
        self.create_text(w // 2, h // 2, text=self._text,
                         fill=fg, font=self._font)

    def _on_release(self, event) -> None:
        self._draw(self._hover)
        inside = 0 <= event.x <= int(self["width"]) and 0 <= event.y <= int(self["height"])
        if inside and self._enabled and self._command:
            self._command()

    def set_text(self, text: str) -> None:
        self._text = text
        self._draw(self._fill)

    def set_enabled(self, ok: bool) -> None:
        self._enabled = bool(ok)
        self._draw(self._fill)

    def set_command(self, command) -> None:
        """换绑点击回调（任务完成后把「更新」换成「重启」这类）。"""
        self._command = command

    def set_fill(self, fill: str) -> None:
        """换底色（开关类按钮用：开启绿、关闭灰）。"""
        self._fill = fill
        self._draw(fill)


class RoundProgress(tk.Canvas):
    """圆角进度条。ttk.Progressbar 在 clam 主题下样式不跟配色走，自己画。"""

    def __init__(self, master, width: int = 420, height: int = 8,
                 fill: str = BLUE, track: str = CARD2, bg: str = PANEL, **kw):
        super().__init__(master, width=width, height=height,
                         highlightthickness=0, bd=0, bg=bg, **kw)
        # 别用 self._w / self._h —— self._w 是 tkinter 内部的控件路径名，覆盖了会炸
        self._bar_w, self._bar_h = width, height
        self._fill, self._track = fill, track
        self._value = 0.0
        self._track_id = self.create_rectangle(
            0, 0, width, height, fill=track, outline="")
        self._bar_id = self.create_rectangle(
            0, 0, 0, height, fill=fill, outline="")

    def set_value(self, pct: float) -> None:
        self._value = max(0.0, min(100.0, float(pct)))
        w = self._bar_w * self._value / 100.0
        self.coords(self._bar_id, 0, 0, w, self._bar_h)

    def get_value(self) -> float:
        return self._value


class RoundEntry(tk.Frame):
    """圆角输入框：圆角背景 + 无边框 Entry。

    placeholder：水印提示，聚焦时消失、失焦且空时复原。
    """

    def __init__(self, master, width: int = 200, height: int = 30,
                 radius: int = BTN_RADIUS, fill: str = CARD2,
                 show: str = "", bg: str = CARD,
                 placeholder: str = "", **kw):
        super().__init__(master, bg=bg, **kw)
        self._ph = placeholder
        self._show = show
        self._showing_ph = False
        # 不能叫 _w / _h（tkinter Widget 内部属性）
        self._ew, self._eh = int(width), int(height)
        self._er = radius
        self._efill = fill
        self._bg = bg
        self.canvas = tk.Canvas(self, width=width, height=height,
                                highlightthickness=0, bd=0, bg=bg)
        self.canvas.pack()
        self._photo = None
        self._draw()
        self.entry = tk.Entry(self.canvas, bd=0, relief="flat", bg=fill,
                              fg=TEXT, insertbackground=TEXT,
                              font=(FONT, FS), show=show)
        self.canvas.create_window(10, height // 2, anchor="w", window=self.entry,
                                  width=max(20, width - 20), height=height - 8)
        if self._ph:
            self.entry.bind("<FocusIn>", self._on_focus_in)
            self.entry.bind("<FocusOut>", self._on_focus_out)
            self._apply_ph()

    def _draw(self) -> None:
        """绘制缓存的纯色圆角背景。"""
        bg = self.cget("bg")
        photo = round_image(self._ew, self._eh, self._er, color=self._efill, outside=bg)
        self._photo = photo
        self.canvas.delete("bgimg")
        self.canvas.create_image(0, 0, anchor="nw", image=photo,
                                 tags="bgimg")
        self.canvas.tag_lower("bgimg")

    def refresh(self, bg: str | None = None) -> None:
        """更新控件底色。"""
        if bg:
            self._bg = bg
            try:
                self.configure(bg=bg)
                self.canvas.configure(bg=bg)
            except Exception:
                pass
        self._draw()

    # -------- 水印 --------
    def _apply_ph(self) -> None:
        self.entry.configure(fg=TEXT3, show="")            # 水印时不能遮码
        self.entry.delete(0, "end")
        self.entry.insert(0, self._ph)
        self._showing_ph = True

    def _clear_ph(self) -> None:
        self.entry.delete(0, "end")
        self.entry.configure(fg=TEXT, show=self._show)
        self._showing_ph = False

    def _on_focus_in(self, _event=None) -> None:
        if self._showing_ph:
            self._clear_ph()

    def _on_focus_out(self, _event=None) -> None:
        if not self._showing_ph and not self.entry.get().strip():
            self._apply_ph()

    # -------- 对外 API（保持与旧版一致）--------
    def get(self) -> str:
        return "" if self._showing_ph else self.entry.get()

    def set(self, text: str) -> None:
        if self._showing_ph:
            self._clear_ph()
        self.entry.delete(0, "end")
        self.entry.insert(0, text)
        if not text and self._ph:
            self._apply_ph()


class RoundCombo(tk.Canvas):
    """纯色圆角下拉框，选项显示在可滚动的独立弹出层中。"""

    ROW_H = 28          # 每项高度（实际按文本量算，这是下限）
    PAD = 8             # 弹出层上下留白

    def __init__(self, master, values: list[str], width: int = 200,
                 height: int = 30, radius: int = BTN_RADIUS,
                 fill: str = CARD2, readonly: bool = True,
                 bg: str = CARD, **kw):
        super().__init__(master, width=width, height=height,
                         highlightthickness=0, bd=0, bg=bg,
                         cursor="hand2", **kw)
        # 注意：不能叫 _w / _h —— 那是 tkinter Widget 内部属性
        self._cw, self._ch = int(width), int(height)
        self._radius = radius
        self._fill = fill
        self._bg = bg
        self._readonly = readonly
        self._ph = None
        self._values = [str(v) for v in values]
        self.var = tk.StringVar(value=self._values[0] if self._values else "")
        self._on_select = None
        self._pop = None
        self._pop_cv = None
        self._pop_photo = None
        self._scroll = 0
        self._row_h = []
        self._geom = []
        self._pop_w = int(width)
        self._pop_h = 0
        self._draw()
        self.bind("<Button-1>", self._toggle)
        self.var.trace_add("write", lambda *_a: self._draw())

    # ---------------------------------------------------------------- 主控件
    def _fit_text(self, text: str, max_w: int) -> str:
        """太长就截断加省略号，保证永远单行。"""
        text = str(text or "")
        if not text or max_w <= 8:
            return text
        try:
            if not hasattr(self, "_fnt"):
                self._fnt = tkfont.Font(font=(FONT, FS))
            f = self._fnt
            if f.measure(text) <= max_w:
                return text
            lo, hi = 0, len(text)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if f.measure(text[:mid] + "…") <= max_w:
                    lo = mid
                else:
                    hi = mid - 1
            return (text[:lo] + "…") if lo > 0 else "…"
        except Exception:
            return text

    def _draw(self) -> None:
        self.delete("all")
        photo = round_image(self._cw, self._ch, self._radius, color=self._fill, outside=self.cget('bg'))
        self._ph = photo
        self.create_image(0, 0, anchor="nw", image=photo)

        arrow_w = 20
        pad = 11
        # 单行 + 超长省略：「变声器输出 (VB-Audio Virtual Cable)」这种
        # 折成两行会溢出 30px 高的控件，下拉框本来就该是一行
        avail = max(24, self._cw - pad - arrow_w - 4)
        text = self._fit_text(self.var.get(), avail)
        self.create_text(pad, self._ch // 2, anchor="w", text=text,
                         fill=TEXT, font=(FONT, FS))
        # 小箭头：两条线折成 V，比默认三角轻
        cx, cy = self._cw - 13, self._ch / 2 - 1
        self.create_line(cx - 4, cy - 2, cx, cy + 2.5, cx + 4, cy - 2,
                         fill=TEXT2, width=1.6, capstyle="round",
                         joinstyle="round")

    # ---------------------------------------------------------------- 弹出层
    def _toggle(self, _e=None) -> None:
        if self._pop is not None:
            self._close()
        else:
            self._open()

    def _measure_rows(self, text_w: int) -> list[int]:
        """量每一项排完要占多高。

        必须量：像「变声器输出 (VB-Audio Virtual Cable)」这种长名字在
        窄下拉里会折成两行，行高固定 28 就会互相压字（实测就是这样）。
        """
        meas = tk.Canvas(self)
        out = []
        try:
            for v in self._values:
                it = meas.create_text(0, 0, anchor="nw", text=v,
                                      font=(FONT, FS), width=text_w)
                bb = meas.bbox(it)
                h = (bb[3] - bb[1]) if bb else 18
                out.append(max(26, h + 10))
        except Exception:
            out = [28] * len(self._values)
        finally:
            try:
                meas.destroy()
            except Exception:
                pass
        return out

    def _open(self) -> None:
        if not self._values or self._pop is not None:
            return
        w = max(self._cw, 140)
        text_w = max(60, w - self.PAD * 2 - 26)
        self._row_h = self._measure_rows(text_w)
        total = sum(self._row_h) + self.PAD * 2
        h = min(total, 340)
        self._pop_h = h
        self._pop_w = w

        x = self.winfo_rootx()
        y = self.winfo_rooty() + self._ch + 4
        try:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        except Exception:
            sw = sh = 0
        if sh and y + h > sh - 10:
            y = max(8, self.winfo_rooty() - h - 4)
        if sw and x + w > sw - 10:
            x = max(8, sw - w - 10)

        top = tk.Toplevel(self)
        try:
            top.overrideredirect(True)
        except Exception:
            pass
        try:
            top.attributes("-topmost", True)
        except Exception:
            pass

        # 不用 -transparentcolor：圆角是抗锯齿画的，边缘像素会和透明色
        # 混成一道粉边（实测四个角都有）。这里直接把圆角外画成面板色，
        # 浅色界面下面板和它所在卡片同色，四角看不出差异
        try:
            top.configure(bg=CARD)
            top.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            pass

        cv = tk.Canvas(top, width=w, height=h, highlightthickness=0, bd=0,
                       bg=CARD, cursor="hand2")
        cv.pack(fill="both", expand=True)

        photo = round_image(w, h, 13, CARD, outline="#9AA0AE",
                            outside=CARD)
        cv.create_image(0, 0, anchor="nw", image=photo)
        cv._bg_photo = photo          # 防 GC

        self._pop = top
        self._pop_cv = cv
        self._hl = cv.create_rectangle(0, 0, 0, 0, fill="#DCE9FF",
                                       outline="", state="hidden")
        self._geom = []
        self._layout()

        cv.bind("<Motion>", self._on_motion)
        cv.bind("<Button-1>", self._on_click)
        cv.bind("<ButtonRelease-1>", self._on_click)
        cv.bind("<MouseWheel>", self._on_wheel)
        cv.bind("<Leave>", lambda _e: cv.itemconfigure(self._hl,
                                                       state="hidden"))
        top.bind("<Escape>", lambda _e: self._close())
        try:
            self.winfo_toplevel().bind_all("<Button-1>", self._maybe_close,
                                           add="+")
        except Exception:
            pass
        try:
            top.focus_force()
        except Exception:
            pass

    def _layout(self) -> None:
        """从 self._scroll 开始往下排，装不下就停（剩下的靠滚轮）。"""
        cv = self._pop_cv
        if cv is None:
            return
        cv.delete("row")
        self._geom = []
        cur = self.var.get()
        avail = self._pop_h - self.PAD * 2
        y = float(self.PAD)
        used = 0.0
        text_w = max(60, self._pop_w - self.PAD * 2 - 26)
        for i in range(self._scroll, len(self._values)):
            rh = self._row_h[i] if i < len(self._row_h) else 28
            if used + rh > avail + 0.5:
                break
            v = self._values[i]
            cv.create_text(self.PAD + 22, y + rh / 2, anchor="w", text=v,
                           fill=TEXT, font=(FONT, FS), width=text_w,
                           tags=("row",))
            if v == cur:
                mid = y + rh / 2
                cv.create_line(self.PAD + 6, mid,
                               self.PAD + 9, mid + 3.2,
                               self.PAD + 13, mid - 3.2,
                               fill=BLUE, width=1.8, capstyle="round",
                               joinstyle="round", tags=("row",))
            self._geom.append((y, y + rh, i))
            y += rh
            used += rh

    def _visible(self) -> int:
        return len(self._geom) or 1

    def _index_at(self, y) -> int:
        for y0, y1, i in self._geom:
            if y0 <= y < y1:
                return i
        return -1

    def _on_motion(self, e) -> None:
        if self._pop_cv is None:
            return
        for y0, y1, _i in self._geom:
            if y0 <= e.y < y1:
                w = self._pop_w
                self._pop_cv.coords(self._hl, self.PAD + 4, y0 + 1,
                                    w - self.PAD - 4, y1 - 1)
                self._pop_cv.itemconfigure(self._hl, state="normal")
                self._pop_cv.tag_lower(self._hl, "row")
                return
        self._pop_cv.itemconfigure(self._hl, state="hidden")

    def _on_click(self, e) -> None:
        i = self._index_at(e.y)
        if i >= 0:
            self._pick(self._values[i])

    def _on_wheel(self, e) -> None:
        if self._pop is None:
            return
        if sum(self._row_h) + self.PAD * 2 <= self._pop_h + 1:
            return                      # 全都塞得下，不用滚
        step = -1 if e.delta > 0 else 1
        self._scroll = max(0, min(len(self._values) - 1,
                                  self._scroll + step))
        self._layout()
        if self._pop_cv is not None:
            self._pop_cv.itemconfigure(self._hl, state="hidden")

    def _maybe_close(self, _e=None) -> None:
        """点了主窗口其他地方就收起列表。"""
        if self._pop is None:
            return
        try:
            px, py = self._pop.winfo_rootx(), self._pop.winfo_rooty()
            pw, ph = self._pop.winfo_width(), self._pop.winfo_height()
            wx = self.winfo_pointerx()
            wy = self.winfo_pointery()
            inside = (px <= wx <= px + pw) and (py <= wy <= py + ph)
            mine = (self.winfo_rootx() <= wx <= self.winfo_rootx() + self._cw
                    and self.winfo_rooty() <= wy
                    <= self.winfo_rooty() + self._ch)
            if not inside and not mine:
                self._close()
        except Exception:
            pass

    def _pick(self, value: str) -> None:
        self.var.set(value)
        self._close()
        if self._on_select:
            self._on_select()

    def _close(self) -> None:
        pop = self._pop
        self._pop = None
        self._pop_cv = None
        self._scroll = 0
        self._geom = []
        try:
            self.winfo_toplevel().unbind_all("<Button-1>")
        except Exception:
            pass
        if pop is not None:
            try:
                pop.destroy()
            except Exception:
                pass

    def refresh(self, bg: str | None = None) -> None:
        """更新控件底色。"""
        if bg:
            self._bg = bg
            try:
                self.configure(bg=bg)
            except Exception:
                pass
        self._draw()

    # ---------------------------------------------------------------- 接口
    def get(self) -> str:
        return self.var.get()

    def set(self, value: str) -> None:
        self.var.set(value)

    def set_values(self, values: list[str]) -> None:
        self._values = [str(v) for v in values]
        if self._pop is not None:
            self._close()
        self._draw()

    def bind_select(self, func) -> None:
        self._on_select = func

    def destroy(self):
        self._close()
        super().destroy()

    # 兼容字典式访问（cb["values"] = [...]）
    def __setitem__(self, key, value):
        if key == "values":
            self.set_values(list(value))
        else:
            super().__setitem__(key, value)

    def __getitem__(self, key):
        if key == "values":
            return self._values
        return super().__getitem__(key)


class ToggleRow(tk.Frame):
    """iOS 风格开关行：左边文字，右边胶囊开关。

    extra 是文字和开关之间的空位，调用方可以往里塞附加控件
    （比如手机遥控的地址 + 二维码按钮），保持一行。
    """

    def __init__(self, master, text: str, variable: tk.BooleanVar,
                 command=None, bg: str = CARD, **kw):
        super().__init__(master, bg=bg, **kw)
        self.var = variable
        self.command = command
        self._bg = bg
        # 注意：不能叫 _w / _h，那是 tkinter Widget 内部的 widget path
        self._sw, self._sh = 42, 24
        self._label = tk.Label(self, text=text, bg=bg, fg=TEXT,
                               font=(FONT, FS), anchor="w")
        self._label.pack(side="left")
        self.switch = tk.Canvas(self, width=self._sw, height=self._sh,
                                highlightthickness=0, bd=0, bg=bg,
                                cursor="hand2")
        self.switch.pack(side="right", padx=(10, 0))
        # 中间扩展区（默认不占位，有子控件才显形）
        self.extra = tk.Frame(self, bg=bg)
        self._draw()
        self.switch.bind("<Button-1>", self._toggle)
        self._label.bind("<Button-1>", self._toggle)

    def pack_extra(self) -> None:
        """把 extra 插到文字和开关之间。有内容时调一次即可。"""
        if not self.extra.winfo_manager():
            self.extra.pack(side="left", fill="x", expand=True,
                            padx=(10, 0))

    def _draw(self) -> None:
        c = self.switch
        c.delete("all")
        on = bool(self.var.get())
        color = GREEN if on else CARD3
        # 轨道和滑块合成一张图：分两张的话，滑块的方图圆角外总得填个色，
        # 填轨道色会在胶囊外戳出方块、填底色会在绿底上留白方块
        photo = toggle_image(self._sw, self._sh, on, color, self.cget("bg"))
        c.create_image(0, 0, anchor="nw", image=photo)
        self._photo = photo

    def refresh(self, bg: str | None = None) -> None:
        """更新开关底色。"""
        if bg:
            self._bg = bg
            try:
                self.configure(bg=bg)
                self._label.configure(bg=bg)
                self.extra.configure(bg=bg)
                self.switch.configure(bg=bg)
            except Exception:
                pass
        self._draw()

    def _toggle(self, _event=None) -> None:
        self.var.set(not self.var.get())
        self._draw()
        if self.command:
            self.command()


def make_styles() -> None:
    """全局 ttk 样式：滚动条、日志框等。"""
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("Vertical.TScrollbar", background=CARD3, troughcolor=PANEL,
                    bordercolor=PANEL, lightcolor=CARD3, darkcolor=CARD3,
                    arrowcolor=PANEL, relief="flat", width=6, borderwidth=0,
                    arrowsize=0)
    style.map("Vertical.TScrollbar",
              background=[("active", "#5A5A72"), ("pressed", "#6A6A84")])
    # 去掉上下箭头，只留一根细滑块 —— 默认那两个小三角在深色界面上很扎眼
    try:
        style.layout("Vertical.TScrollbar", [
            ("Vertical.Scrollbar.trough", {
                "sticky": "nsew",
                "children": [
                    ("Vertical.Scrollbar.thumb",
                     {"expand": "1", "sticky": "nswe"}),
                ],
            }),
        ])
    except Exception:
        pass


class ThinScrollbar(tk.Canvas):
    """自研浅色细滚动条，替代 ttk.Scrollbar。

    ttk 滚动条在 clam 下用自定义 layout 时物理宽度会塌陷成 1px、且 trough
    是近黑色，在浅色界面上就是一条黑线。这里用普通 Canvas：宽度固定、
    trough 与背景同色、圆角浅色 thumb，完全可控。

    接口与 ttk 滚动条对齐：
    - set(first, last)：作为 yscrollcommand 回调，更新 thumb 位置与大小
    - command（目标 Canvas 的 yview）：拖动时调用 yview("moveto", frac)
    """

    WIDTH = 8
    MIN_THUMB = 26
    TROUGH = BG          # 和背景同色，视觉隐形，只剩滑块
    THUMB = "#B4B4BE"           # 浅灰滑块，悬停加深

    def __init__(self, master, command=None, **kw):
        super().__init__(master, width=self.WIDTH, highlightthickness=0,
                         bd=0, bg=self.TROUGH, cursor="arrow", **kw)
        self._target = command
        self._f = 0.0
        self._l = 1.0
        self._drag_offset = None
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)

    def set_command(self, cmd) -> None:
        self._target = cmd

    def set(self, first, last) -> None:
        try:
            self._f = max(0.0, min(1.0, float(first)))
            self._l = max(0.0, min(1.0, float(last)))
        except Exception:
            return
        self._draw()

    def _thumb_geom(self):
        h = max(1, self.winfo_height())
        th = max(self.MIN_THUMB, (self._l - self._f) * h)
        y0 = self._f * (h - th) if self._l - self._f < 0.999 else 0
        return y0, th

    def _draw(self) -> None:
        self.delete("thumb")
        h = self.winfo_height()
        if h < 8 or self._l - self._f >= 0.999:
            return
        y0, th = self._thumb_geom()
        x0, x1 = 2, self.WIDTH - 2
        r = (x1 - x0) / 2
        pts = [
            x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r,
            x1, y0 + th - r, x1, y0 + th, x1 - r, y0 + th,
            x0 + r, y0 + th, x0, y0 + th, x0, y0 + th - r,
            x0, y0 + r, x0, y0,
        ]
        self.create_polygon(pts, smooth=True, fill=self.THUMB, outline="",
                            tags="thumb")

    def _moveto(self, frac) -> None:
        frac = max(0.0, min(1.0, float(frac)))
        if self._target:
            try:
                self._target("moveto", frac)
            except Exception:
                pass

    def _press(self, e) -> None:
        y0, th = self._thumb_geom()
        if y0 <= e.y <= y0 + th:
            self._drag_offset = e.y - y0
        else:
            frac = (e.y - th / 2) / max(1, self.winfo_height() - th)
            self._moveto(frac)
            self._drag_offset = th / 2

    def _drag(self, e) -> None:
        if self._drag_offset is None:
            return
        th = self._thumb_geom()[1]
        frac = (e.y - self._drag_offset) / max(1, self.winfo_height() - th)
        self._moveto(frac)

    def _release(self, _e=None) -> None:
        self._drag_offset = None