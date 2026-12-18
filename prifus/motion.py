from time import monotonic

from .chrome import clip_view
from .overlay import Overlay


def release(widget):
    layer = getattr(widget, "_overlay", None)
    if layer:
        layer.close()
        widget._overlay = None


def cancel(widget):
    stop(widget)
    release(widget)


def watch(widget):
    if not hasattr(widget, "_motion_job"):
        widget._motion_job = None
        widget.bind("<Destroy>", lambda event: cancel(widget) if event.widget is widget else None, add="+")


def stop(widget):
    job = getattr(widget, "_motion_job", None)
    if job:
        widget.after_cancel(job)
        widget._motion_job = None


def animate(widget, draw, done=None, duration=.23):
    """Run one transition per widget, replacing any unfinished motion."""
    watch(widget)
    stop(widget)
    elapsed = 0
    previous = None

    def frame():
        nonlocal previous, elapsed
        widget._motion_job = None
        now = monotonic()
        if previous is not None:
            # A late layout or icon refresh should not skip half the slide.
            elapsed += min(now - previous, .032)
        previous = now
        t = min(1, elapsed / duration)
        # An owned popup has screen coordinates. Never leave it behind during
        # a resize, a drag or minimization of the application window.
        layer = getattr(widget, "_overlay", None)
        if layer and not layer.aligned():
            t = 1
        draw(t * t * (3 - 2 * t))
        if t < 1:
            delay = max(1, round(10 - (monotonic() - now) * 1000))
            widget._motion_job = widget.after(delay, frame)
        elif done:
            done()

    frame()


def reveal_from(dialog, button, *, foreground=False):
    root = dialog.master
    cancel(root)
    x = button.winfo_rootx() - root.winfo_rootx() + button.winfo_width() / 2
    y = button.winfo_rooty() - root.winfo_rooty() + button.winfo_height() / 2

    layer = dialog._overlay = Overlay.capture(dialog if foreground else root)
    if layer and foreground:
        # After a palette change the old background is stale. Animate the
        # settings snapshot while Tk paints the new page once underneath.
        clip_view(dialog, (0, 0, 0, 0))

    elif layer:
        clip_view(dialog)

    def reveal(progress):
        nonlocal layer
        # Reuse the background on close, without repainting a complex table
        # behind a moving cutout. A move or resize invalidates that snapshot.
        if layer and (not layer.hwnd or not layer.aligned()):
            release(dialog)
            layer = None
        if progress >= 1 and not (foreground and layer):
            if layer:
                layer.hide()
            else:
                clip_view(dialog)
            return
        left = round(x * (1 - progress))
        top = round(y * (1 - progress))
        width = round(root.winfo_width() * progress)
        height = round(root.winfo_height() * progress)
        radius = round(min(width, height) * (1 - progress) / 2)
        bounds = left, top, left + width, top + height
        if layer:
            layer.mask(bounds, radius, not foreground)
        else:
            clip_view(dialog, bounds, radius)

    return reveal


def finish_dialog(dialog, done):
    layer = getattr(dialog, "_overlay", None)
    if not layer or layer.hidden or layer.widget is not dialog._root():
        done()
        return
    # Keep the last complete frame until Tk has processed the expose events
    # caused by removing the dialog, including the header and footer.
    root = dialog.master
    watch(root)
    cancel(root)
    dialog._overlay = None
    root._overlay = layer

    def wait_for_paint(attempt=0):
        # Changed server data may legitimately alter the view. Bound retries.
        if not layer.aligned() or attempt >= 12 or layer.background_ready():
            root._motion_job = root.after(32, lambda: cancel(root))
        else:
            root._motion_job = root.after(16, wait_for_paint, attempt + 1)

    done()
    root._motion_job = root.after(16, wait_for_paint)


def slide(pages, previous, label):
    page = pages[label]
    container = page.master
    stop(container)
    if not previous:
        page.place(x=0, y=0, relwidth=1, relheight=1)
        page.lift()
        return

    cancel(container.winfo_toplevel())
    old = pages[previous]
    order = list(pages)
    backward = order.index(label) < order.index(previous)
    layer = getattr(container, "_overlay", None)
    if layer and (page not in layer.pair or not layer.buffer):
        release(container)
        layer = None
    if not layer:
        layer = container._overlay = Overlay.capture(container)
        # Capture the outgoing frame before detaching its entire widget tree.
        old.place_forget()
        page.place(x=0, y=0, relwidth=1, relheight=1)
        if not layer:
            page.lift()
            return
        layer.pair = old, page
        layer.direction = 1 if backward else -1
        layer.offset = 0
        page.lift()
        watch(container)

        def ready():
            container._motion_job = None
            # Process pending native paint events as well as Tk layout. Another
            # navigation or a theme rebuild can supersede this request meanwhile.
            page.update()
            if container._overlay is not layer:
                return
            if not layer.aligned() or not layer.load_pages(layer.direction):
                release(container)
                return
            scroll_pages(container, layer, page)

        container._motion_job = container.after(1, ready)
        return
    # On reversal the overlay already holds both pages.
    old.place_forget()
    page.place(x=0, y=0, relwidth=1, relheight=1)
    page.lift()
    scroll_pages(container, layer, page)


def scroll_pages(container, layer, page):
    start = layer.offset
    end = 0 if page is layer.pair[0] else layer.width * layer.direction

    def move(progress):
        layer.offset = round(start + (end - start) * progress)
        layer.scroll(layer.offset)

    def finish():
        release(container)

    distance = abs(end - start) / layer.width
    if distance:
        animate(container, move, finish, duration=max(.06, .23 * distance))
    else:
        finish()
