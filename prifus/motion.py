from time import monotonic

from .chrome import clip_view


def stop(widget):
    job = getattr(widget, "_motion_job", None)
    if job:
        widget.after_cancel(job)
        widget._motion_job = None


def animate(widget, draw, done=None, duration=.23):
    """Run one transition per widget, replacing any unfinished motion."""
    if not hasattr(widget, "_motion_job"):
        widget.bind("<Destroy>", lambda _: stop(widget), add="+")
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
        draw(t * t * (3 - 2 * t))
        if t < 1:
            delay = max(1, round(10 - (monotonic() - now) * 1000))
            widget._motion_job = widget.after(delay, frame)
        elif done:
            done()

    frame()


def reveal_from(dialog, button):
    root = dialog.master
    x = button.winfo_rootx() - root.winfo_rootx() + button.winfo_width() / 2
    y = button.winfo_rooty() - root.winfo_rooty() + button.winfo_height() / 2

    def reveal(progress):
        if progress >= 1:
            clip_view(dialog)
            return
        left = round(x * (1 - progress))
        top = round(y * (1 - progress))
        width = round(root.winfo_width() * progress)
        height = round(root.winfo_height() * progress)
        radius = round(min(width, height) * (1 - progress) / 2)
        clip_view(dialog, (left, top, left + width, top + height), radius)

    return reveal


def slide(pages, previous, label):
    page = pages[label]
    container = page.master
    stop(container)
    if not previous:
        # Keep the actual tables laid out and ready underneath the active page.
        for child in pages.values():
            child.place(x=0, y=0, relwidth=1, relheight=1)
        page.lift()
        return

    old = pages[previous]
    order = list(pages)
    backward = order.index(label) < order.index(previous)
    # Always clip the right-hand page. Reversing uses the exact same edge.
    front, back = (old, page) if backward else (page, old)
    start = getattr(front, "_visible_fraction", int(backward))
    for child in pages.values():
        if child is not front and hasattr(child, "_visible_fraction"):
            clip_view(child)
            del child._visible_fraction

    def move(progress):
        fraction = start + (int(not backward) - start) * progress
        front._visible_fraction = fraction
        width = container.winfo_width()
        clip_view(front, (round(width * (1 - fraction)), 0, width, container.winfo_height()))

    def finish():
        page.lift()
        clip_view(front)
        if hasattr(front, "_visible_fraction"):
            del front._visible_fraction

    if not container.winfo_viewable():
        finish()
        return
    move(0)
    front.lift()
    back.lower(front)
    animate(container, move, finish)
