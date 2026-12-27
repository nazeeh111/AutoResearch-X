"""Change dispatch order or worker count without changing a sequential audit's purchases."""

from concurrent.futures import ALL_COMPLETED, FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from heapq import heappop, heappush
from secrets import randbelow

from .common import check
from .sequential import SequentialAudit


@dataclass(frozen=True)
class UniformAudit(SequentialAudit):
    """Give every candidate the same chance to go first, even with a generous cap.

    A serial run draws both orders independently of the budget. Use this when
    there is no trustworthy ranking or when time to a first success matters.
    """

    @property
    def protected(self):
        return 0


class _Window:
    """Reserve every unfinished row in full. Admit new rows strictly in draw order."""

    def __init__(self, order, checks, budget, *, prioritize=True):
        self.order = iter(order)
        self.priority = None if prioritize else {i: r for r, i in enumerate(order)}
        self.checks = checks
        self.credit = budget
        self.ready = []
        self.refund(0)

    def refund(self, amount):
        self.credit += amount
        while self.credit >= self.checks:
            i = next(self.order, None)
            if i is None:
                break
            rank = i if self.priority is None else self.priority[i]
            heappush(self.ready, (rank, i))
            self.credit -= self.checks

    def take(self):
        return heappop(self.ready)[1]


def _dispatch(design, draw, passes, workers=1, *, prioritize=True, barrier=False):
    order, tests = draw
    queue = _Window(order, design.checks, design.budget, prioritize=prioritize)
    answers = {}

    def assess(i):
        row = {}
        for j in tests[i]:
            ok = passes(i, j)
            check(type(ok) is bool, "a missing comparison is not a failed test")
            row[j] = ok
            if not ok:
                break
        return i, row

    def accept(result):
        i, row = result
        answers[i] = row
        queue.refund(design.checks - len(row))

    if workers == 1:
        while queue.ready:
            accept(assess(queue.take()))
    else:
        # At most one job per row, with no speculative work in the executor.
        pending = set()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            while queue.ready or pending:
                while queue.ready and len(pending) < workers:
                    pending.add(pool.submit(assess, queue.take()))
                done, pending = wait(
                    pending, return_when=ALL_COMPLETED if barrier else FIRST_COMPLETED
                )
                for job in done:
                    accept(job.result())

    # Reconcile in canonical order using only the paid responses, including all failures.
    result = design._run(draw, lambda i, j: answers[i][j])
    check(result["used"] == sum(map(len, answers.values())), "unexpected extra checks")
    return result


def _first(design, draw, passes):
    """Take a prefix of the serial draw and never start a row after a certificate."""
    order, tests = draw
    hit = False

    def rows():
        for i in order:
            yield i
            if hit:
                return

    def observe(i, j):
        nonlocal hit
        ok = passes(i, j)
        # A row reaches its last check only if all its earlier checks passed.
        hit = ok is True and j == tests[i][-1]
        return ok

    result = design._run((rows(), tests), observe)
    if hit:
        # The numerical count limit requires a completed fixed-cap draw.
        del result["remaining_upper"]
    return result


def find_one(design, passes):
    """Stop a serial SequentialAudit on its first fully checked winner.

    The event of no discovery is identical to that of the full audit.
    Success leaves any untested rows unresolved, with no estimated count.
    """
    check(isinstance(design, SequentialAudit), "expected a sequential design")
    return _first(design, design._draw(randbelow), passes)


def run_funded(design, passes, *, workers=1, prioritize=False):
    """Run fully funded rows on one or more workers. Set prioritize to prefer high ranks.

    Same inputs and verdict as SequentialAudit.run. With workers > 1 the assessor
    callback must support concurrent calls on distinct rows. A callback exception
    interrupts certification and outstanding work may still cost money. Use a
    trusted runner to enforce resources. For durable serial use see 'arx rescue'.
    """
    check(isinstance(design, SequentialAudit), "expected a sequential design")
    check(type(workers) is int and workers > 0, "expected a positive worker count")
    check(type(prioritize) is bool, "expected a Boolean priority switch")
    return _dispatch(design, design._draw(randbelow), passes, workers, prioritize=prioritize)
