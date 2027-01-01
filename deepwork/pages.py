"""Pages: things that used to pop up as separate windows open inside the window they were called from, with ‹ Back
at the top. Window is the one real dialog window left (Settings, which is wider than the timer)."""
import tkinter as tk

from .config import BG, FG, DIM, RED, ACCENT, ACCENT2, GREEN, BORDER
from .widgets import link, PillButton, TagMenu
from .winapi import style_window

PASS_KEYS = ("Tab", "ISO_Left_Tab", "F11")            # keys a page leaves alone: moving between fields, full screen
MODIFIERS = ("Key", "KeyPress", "Control", "Shift", "Alt")
NAMED_KEYS = ("Return", "Escape", "Left", "Right", "Up", "Down", "Prior", "Next", "Home", "End", "space", "Delete")


def _is_key(sequence):
    name = sequence.strip("<>")
    return name.split("-")[0] in MODIFIERS or name in NAMED_KEYS or len(name) == 1


class _Parts:
    """What pages and windows share: grey captions, the row of buttons and the error line above it."""
    wrap = 0                                          # captions wrap at this many pixels (0 = never)

    def caption(self, text, parent=None, pady=(10, 2)):
        tk.Label(parent or self, text=text, bg=BG, fg=DIM, font=self.f_small, anchor="w", justify="left",
                 wraplength=self.wrap).pack(fill="x", pady=pady)

    def _foot_box(self):
        return self

    def footer(self, buttons):
        """buttons: [(text, command, colour, side)]. Returns {text: button}."""
        box = self._foot_box()
        self.err = tk.Label(box, text="", bg=BG, fg=RED, font=self.f_small, anchor="w", justify="left",
                            wraplength=self.wrap or int(340 * self.app.k))
        self.err.pack(fill="x", pady=(10, 0))
        row = tk.Frame(box, bg=BG)
        row.pack(fill="x", pady=(8, 0))
        out = {}
        for text, cmd, colour, side in buttons:            # Apple-style pills: main action filled, delete in red
            kind = "destructive" if colour == RED else "primary" if colour in (ACCENT, ACCENT2, GREEN) else "plain"
            w = PillButton(row, text[:1].upper() + text[1:], cmd, self.f_ui, kind, self.app.k)
            w.pack(side=side, padx=(0, 10) if side == "left" else (10, 0))
            out[text] = w
        return out

    def error(self, msg):
        self.err.config(text=msg)


class Window(_Parts, tk.Toplevel):
    """A dialog in a window of its own."""

    def __init__(self, master, app, title):
        super().__init__(master)
        style_window(self)
        self.app = app
        self.title(title)
        self.configure(bg=BG, padx=int(28 * app.k), pady=int(20 * app.k))
        self.resizable(False, False)
        self.transient(master)
        self.f_ui, self.f_small, self.f_head = app.f_ui, app.f_small, (app.ui, 13)
        self.bind("<Escape>", lambda e: self.destroy())
        tk.Label(self, text=title, bg=BG, fg=FG, font=(app.ui, 18, "bold"), anchor="w").pack(fill="x", pady=(0, 8))


class Page(_Parts, tk.Frame):
    """A page over the window it was opened from. Build it like a frame: widgets go in self, buttons through
    footer(). ‹ Back, Escape or destroy() close it. When it is taller than the window it scrolls, with its buttons
    always in view. Keys pressed in it never reach the window underneath."""
    COLUMN = 560                                      # comfortable width of the content (unscaled)

    def __init__(self, master, app, title=None, back=True):
        host = master.winfo_toplevel()
        k = app.k
        self.host, self.app = host, app
        self.f_ui, self.f_small, self.f_head = app.f_ui, app.f_small, (app.ui, 13)
        self.margin = int(28 * k)
        self.wrap = int(max(200, min(self.COLUMN * k, max(host.winfo_width(), host.winfo_reqwidth()) - 2 * self.margin)))
        self.cover = tk.Frame(host, bg=BG)
        self.top = tk.Frame(self.cover, bg=BG)
        self.view = tk.Canvas(self.cover, bg=BG, highlightthickness=0, height=10)
        self.foot = tk.Frame(self.cover, bg=BG)
        super().__init__(self.view, bg=BG)
        self._tag, self._seqs, self._closing = f"page{id(self)}", [], False
        if back:
            link(self.top, "\u2039 Back", self.destroy, self.f_ui, ACCENT2).pack(anchor="w")
        if title:
            tk.Label(self.top, text=title, bg=BG, fg=FG, font=(app.ui, 18, "bold"), anchor="w").pack(fill="x", pady=(int(6 * k), 0))
        self.top.pack(fill="x", pady=(int(16 * k), int(8 * k)))
        self.view.pack(fill="x")
        self.foot.pack(fill="x", pady=(0, int(16 * k)))
        self._item = self.view.create_window(0, 0, window=self, anchor="nw")
        self.cover.place(x=0, y=0, relwidth=1, relheight=1, bordermode="ignore")
        self.cover.lift()
        pages = host.__dict__.setdefault("_pages", [])
        pages.append(self)
        if not host.__dict__.get("_pages_bound"):     # widgets a page adds later join it when they get the focus
            host.bind("<FocusIn>", Page._late_widget, add="+")
            host._pages_bound = True
        self._on("<Key>", lambda e: None if e.keysym in PASS_KEYS else "break")
        self._on("<Escape>", self._escape)
        self._on("<MouseWheel>", lambda e: self._scroll(-e.delta / 120 * 90))
        for seq, px in (("<Up>", -80), ("<Down>", 80), ("<Prior>", -400), ("<Next>", 400)):
            self._on(seq, lambda e, px=px: self._scroll(px))
        tk.Frame.bind(self, "<Configure>", self._layout)
        self.cover.bind("<Configure>", self._layout)
        self._adopt(self.cover)
        self.focus_set()
        self.after_idle(self._settle)

    # ---- keys: the page's own come first, and nothing it handles reaches the window underneath
    def _on(self, seq, func):
        self.host.bind_class(self._tag, seq, func)
        self._seqs.append(seq)

    def bind(self, sequence=None, func=None, add=None):
        if sequence and func and _is_key(sequence):
            return self._on(sequence, lambda e: (func(e), "break")[1])
        return super().bind(sequence, func, add)

    def grab_set(self):                               # a page covers its window already, and never blocks the others
        pass

    grab_release = grab_set

    def _escape(self, _e):
        menu = TagMenu._open(self.host)               # a dropdown on the page closes first
        (menu if menu is not None else self).destroy()
        return "break"

    def _adopt(self, w):
        """Give w and everything in it the page's keys (just before the window's own)."""
        tags = w.bindtags()
        if self._tag not in tags:
            i = tags.index(str(self.host)) if str(self.host) in tags else len(tags) - 1
            w.bindtags(tags[:i] + (self._tag,) + tags[i:])
        for child in w.winfo_children():
            self._adopt(child)

    @staticmethod
    def _late_widget(e):
        try:
            for page in getattr(e.widget.winfo_toplevel(), "_pages", []):
                if str(e.widget).startswith(str(page.cover) + "."):
                    page._adopt(e.widget)
        except (tk.TclError, AttributeError):
            pass

    # ---- layout
    def _settle(self):
        if not self._closing and self.winfo_exists():
            self._layout()

    def _layout(self, _e=None):
        """Centre the column; when it is too tall, scroll it and keep the buttons in view."""
        if self._closing:
            return
        self._adopt(self.cover)
        w, h = self.cover.winfo_width(), self.cover.winfo_height()
        if w < 20 or h < 20:
            return
        k = self.app.k
        col = max(self.winfo_reqwidth(), int(min(self.COLUMN * k, w - 2 * self.margin)))
        left = max(0, (w - col) // 2)
        for f in (self.top, self.foot):
            f.pack_configure(padx=(left, max(0, w - left - col)))
        need = self.winfo_reqheight()
        room = h - self.top.winfo_reqheight() - self.foot.winfo_reqheight() - int(40 * k)
        self._shown = max(int(60 * k), min(need, room))
        self._need = need
        self.view.config(height=self._shown, scrollregion=(0, 0, w, need))
        self.view.coords(self._item, left, 0)
        self.view.itemconfig(self._item, width=col)
        self._thumb()

    def _scroll(self, px):
        need, shown = getattr(self, "_need", 0), getattr(self, "_shown", 0)
        if need > shown:
            self.view.yview_moveto(max(0.0, min(1.0, (self.view.canvasy(0) + px) / need)))
            self._thumb()
        return "break"

    def _thumb(self):
        """A slim marker on the right edge while there is more to scroll to."""
        v = self.view
        v.delete("thumb")
        if self._need <= self._shown:
            v.yview_moveto(0)
            return
        k, top = self.app.k, v.canvasy(0)
        size = max(24 * k, self._shown * self._shown / self._need)
        y = top + (self._shown - size) * (top / max(1, self._need - self._shown))
        x = self.cover.winfo_width() - 8 * k
        v.create_rectangle(x, y, x + 3 * k, y + size, fill=BORDER, outline="", tags="thumb")

    def _foot_box(self):
        return self.foot

    def footer(self, buttons):
        """As in a window, but a lone Done or Cancel is left out: that is what ‹ Back is for."""
        if not any(text == "save" for text, *_ in buttons):
            buttons = [b for b in buttons if b[1] != self.destroy]
        return super().footer(buttons)

    def destroy(self):
        if self._closing:                             # being torn down with the page (or its window)
            super().destroy()
            return
        self._closing = True
        pages = self.host.__dict__.get("_pages", [])
        if self in pages:
            pages.remove(self)
        try:
            for seq in self._seqs:
                self.host.unbind_class(self._tag, seq)
            (pages[-1] if pages else self.host).focus_set()
        except tk.TclError:                           # the window itself is closing
            pass
        self.cover.destroy()
