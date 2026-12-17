from time import monotonic


def stop(widget):
    job = getattr(widget, "_motion_job", None)
    if job:
        widget.after_cancel(job)
        widget._motion_job = None


def animate(widget, draw, done=None, duration=.17):
    """Run one transition per widget, replacing any unfinished motion."""
    if not hasattr(widget, "_motion_job"):
        widget.bind("<Destroy>", lambda _: stop(widget), add="+")
    stop(widget)
    start = monotonic()

    def frame():
        widget._motion_job = None
        t = min(1, (monotonic() - start) / duration)
        draw(1 - (1 - t) ** 3)
        if t < 1:
            widget._motion_job = widget.after(15, frame)
        elif done:
            done()

    frame()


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
        page.place_configure(relx=0)
        if previous:
            pages[previous].place_forget()
        return
    order = list(pages)
    direction = 1 if order.index(label) > order.index(previous) else -1
    start = float(position) if position is not None else direction
    old = pages[previous]

    def move(progress):
        offset = start * (1 - progress)
        page.place_configure(relx=offset)
        old.place_configure(relx=offset - direction)

    animate(container, move, old.place_forget)
