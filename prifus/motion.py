from time import monotonic

from .chrome import composite_children


def stop(widget):
    job = getattr(widget, "_motion_job", None)
    if job:
        widget.after_cancel(job)
        widget._motion_job = None


def animate(widget, draw, done=None, duration=.26):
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

    # Let Tk map the destination and lay out its rows before starting the clock.
    def ready():
        widget._motion_job = None
        widget.update_idletasks()
        if widget.winfo_exists():
            frame()

    draw(0)
    widget._motion_job = widget.after(1, ready)


def slide(pages, previous, label):
    page = pages[label]
    container = page.master
    stop(container)
    position = page.place_info().get("relx")
    for name, child in pages.items():
        if name != label and name != previous:
            child.place_forget()
    page.place(relwidth=1, relheight=1)
    page.lift()
    if not previous or not container.winfo_viewable():
        if previous:
            composite_children(container, False)
        page.place_configure(relx=0)
        if previous:
            pages[previous].place_forget()
        return
    order = list(pages)
    composite_children(container, True)
    direction = 1 if order.index(label) > order.index(previous) else -1
    # Tk unmaps a completely clipped page. Keep one pixel inside the viewport
    # so its virtual table can allocate the visible rows before the first move.
    start = float(position) if position is not None else direction * (1 - 1 / container.winfo_width())
    old = pages[previous]

    def move(progress):
        offset = start * (1 - progress)
        page.place_configure(relx=offset)
        old.place_configure(relx=offset - direction)

    def finish():
        old.place_forget()
        composite_children(container, False)

    animate(container, move, finish)
