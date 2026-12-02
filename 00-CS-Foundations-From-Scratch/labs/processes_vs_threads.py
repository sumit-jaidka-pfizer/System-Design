# `multiprocessing` starts separate OS processes; `get_context` lets this lab choose how a child starts.
from multiprocessing import get_context
# `queue.Queue` is a thread-safe message line, so the worker can return its count to the main thread.
from queue import Queue
# `Thread` starts another execution path inside this process, which is how we test shared memory.
from threading import Thread
# `Protocol` describes an expected method shape for type checkers, without requiring one concrete queue class.
from typing import Protocol

# Rich's `Console` prints readable, styled output instead of an unformatted sequence of numbers.
from rich.console import Console
# Rich's `Table` aligns the two experiments so their counts are easy to compare.
from rich.table import Table


# A protocol is a type-checking interface: any report object with a compatible `put` method can be passed here.
class CountReport(Protocol):
    # `obj: int` documents the message as an integer, and `/` means callers must pass it by position.
    # `-> None` means the method's return value is not used; `...` is a declaration with no method body.
    def put(self, obj: int, /) -> None: ...


# This small function isolates the list update so both worker types run exactly the same operation.
def record_order(orders: list[str], order_id: str) -> None:
    # `list[str]` says the list contains strings; appending mutates that particular list object.
    # Keeping this as the same object-changing step makes the visibility comparison fair.
    orders.append(order_id)


# This wrapper lets the lab verify the append happened inside each worker, even in a separate process.
def record_order_and_report(orders: list[str], order_id: str, report: CountReport) -> None:
    # Reuses the same append function so any difference comes from memory sharing, not different work.
    record_order(orders, order_id)
    # Sends only the resulting length through a queue; the separate process does not send its list back.
    # `len` counts elements, so a report of 2 proves the worker's append succeeded.
    report.put(len(orders))


# `main` groups the setup, worker execution, checks, and display into one runnable entry point.
def main() -> None:
    # Starts with one recognizable order so the append changes the expected count from 1 to 2.
    starting_orders = ["order-41"]
    # Gives both workers the same new value so the test changes only how the worker is run.
    next_order = "order-42"

    # `copy()` makes a new list with the same initial contents, keeping experiments independent.
    thread_orders = starting_orders.copy()
    # `Queue[int]` marks this as a queue of integers; it carries the thread's count back to main.
    thread_report: Queue[int] = Queue()
    # `Thread` runs the target function in another thread of this same process.
    thread = Thread(
        # `target` names the function the new thread should execute.
        target=record_order_and_report,
        # `args` is the positional-argument tuple passed to `target`; the thread shares this list object.
        args=(thread_orders, next_order, thread_report),
    )  # The closing parenthesis finishes constructing the configured Thread object.
    # `start()` schedules the new thread to begin; it does not wait for the work to finish.
    thread.start()
    # `join()` waits for the thread to finish so the count is read only after its append and report.
    thread.join()
    # `get_nowait()` reads the already-sent count; join guarantees the thread has put it.
    thread_worker_count = thread_report.get_nowait()

    # `spawn` starts a fresh Python interpreter, making the child's memory separate from the parent's.
    context = get_context("spawn")
    # Makes a fresh parent-side list with the same one-order starting state as the thread test.
    parent_orders = starting_orders.copy()
    # A multiprocessing queue transfers messages between processes; unlike an ordinary list, it is explicit IPC.
    process_report = context.Queue()
    # `Process` describes a separate OS process that will run the same worker function.
    process = context.Process(
        # Sets the child process's entry function, just as `target` did for the thread.
        target=record_order_and_report,
        # `spawn` serializes these arguments to the child; its list is reconstructed as a separate object.
        args=(parent_orders, next_order, process_report),
    )  # The closing parenthesis finishes configuring the Process object.
    # `start()` launches the child interpreter; it returns without merging child memory into the parent.
    process.start()
    # `try` marks work that needs cleanup whether it succeeds or raises an error.
    try:
        # `get(timeout=15)` waits at most 15 seconds for proof the child appended to its own list.
        process_worker_count: int = process_report.get(timeout=15)
        # Waits for process exit after the report; a timeout prevents an accidental indefinite wait.
        process.join(timeout=15)
        # `is_alive()` is true if the process has not exited, including if the join timed out.
        if process.is_alive():
            # `raise` stops normal execution with an error so a hung child cannot look like a valid result.
            raise TimeoutError("The child process did not finish in 15 seconds")
        # Exit code 0 means success by convention; any other code indicates child failure.
        if process.exitcode != 0:
            # Includes the exit code in the error so the failure is visible rather than silently ignored.
            raise RuntimeError(f"The child process exited with code {process.exitcode}")
    # `finally` always runs, including when a timeout or nonzero exit raises an exception.
    finally:
        # Checks again because an error may have happened while the child was still running.
        if process.is_alive():
            # `terminate()` stops a stuck child so it cannot remain running after the lab fails.
            process.terminate()
            # Waits for termination to complete before closing the process handle.
            process.join()
        # Releases the parent's OS handle to the child after the child has exited.
        process.close()

    # Creates a titled table so the result distinguishes each worker's list from the parent's list.
    table = Table(title="One append, two kinds of worker")
    # The first column identifies which kind of worker performed the append.
    table.add_column("Who adds the order?")
    # `justify="right"` aligns counts by their last digit for easier comparison.
    table.add_column("Original list before", justify="right")
    # This column shows the worker's own count, proving its append ran in either case.
    table.add_column("Worker's list after append", justify="right")
    # This column tests the core question: did the original process's list change?
    table.add_column("Original list after", justify="right")
    # `add_row` inserts the thread measurements in the same order as the four columns above.
    table.add_row(
        # Labels which worker produced this row's measurements.
        "Thread in the same process",
        # `len` counts the original starting list's one item.
        str(len(starting_orders)),
        # Converts the thread's reported integer to text because table cells display text.
        str(thread_worker_count),
        # Counts the list object also used by the thread; the append should be visible here.
        str(len(thread_orders)),
    )  # Closes the call after supplying one cell for each table column.
    # Adds the process measurements separately so they can be compared with the thread row.
    table.add_row(
        # Identifies this worker as a separate process started with spawn.
        "Separate process (spawn)",
        # Shows that the parent's list began with the same one-item state.
        str(len(starting_orders)),
        # Shows the child reported two items in its own reconstructed list.
        str(process_worker_count),
        # Counts the parent's list; it remains 1 because the child's append changed a different list.
        str(len(parent_orders)),
    )  # Closes the call after supplying one cell for each table column.

    # Creates Rich's output object so both the table and styled text print consistently.
    console = Console()
    # `print` sends the aligned table to the terminal for the learner to inspect.
    console.print(table)
    # Prints the takeaway after the evidence so the output connects result to concept.
    console.print(
        # Rich's `[bold yellow]...[/bold yellow]` tags style the heading; they are not printed as raw tags.
        "[bold yellow]Key Architect Insight:[/bold yellow] Both workers appended successfully. "
        # Adjacent string literals join together, continuing one sentence without a long source line.
        "The thread changed the same list the original thread reads; the spawned process "
        # Completes the sentence with the separate-process result.
        "changed its own copy, so the original list stayed at one order."
    )  # Closes the print call and writes the complete joined message.


# Python sets `__name__` to `"__main__"` for direct runs; a spawned child imports the file under another name.
if __name__ == "__main__":
    # The guard prevents the child from recursively launching the experiments when spawn imports this module.
    main()
