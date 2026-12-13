"""Bounded, ordered CPU rendering for independent project frames. No GPU dependency."""

from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context, shared_memory


def start_worker(path, font, story, work, width, buffer, slots):
    import art
    from project import Project
    from stage import Stage
    import presenter
    import storyboard

    global canvas, timeline, ring, depth
    art.select_font(font, storyboard.lines(story))
    project = Project(path, None, None, None)
    project.prepare(story, work)
    presenter.prepare(story)
    canvas, timeline = Stage(width, project), story
    ring = shared_memory.SharedMemory(name=buffer)
    depth = slots


def paint_frame(i):
    data = canvas.draw(timeline, i / timeline["fps"])
    start = (i % depth) * len(data)
    ring.buf[start:start + len(data)] = data
    return i


def render(output, story, project, work, width, frames, workers):
    """Wait in display order, reuse each slot only after its frame has left the pipe."""
    stride = width * (width * 9 // 16) * 4
    slots = min(workers * 2, frames)
    memory = shared_memory.SharedMemory(create=True, size=stride * slots)
    try:
        args = (project.path, project.font, story, work, width, memory.name, slots)
        with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn"),
                                 initializer=start_worker, initargs=args) as pool:
            jobs = [pool.submit(paint_frame, i) for i in range(slots)]
            for i in range(frames):
                slot = i % slots
                if jobs[slot].result() != i:
                    raise RuntimeError("Unexpected project frame order")
                output.write(memory.buf[slot * stride:(slot + 1) * stride])
                if i + slots < frames:
                    jobs[slot] = pool.submit(paint_frame, i + slots)
                if (i + 1) % (story["fps"] * 10) == 0:
                    print(f"Frames {i + 1}/{frames}", flush=True)
    finally:
        memory.close()
        memory.unlink()
