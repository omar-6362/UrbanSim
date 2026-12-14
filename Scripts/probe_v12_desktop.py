"""Measure a native target-size Step or a time-bounded 12-month Start."""

from argparse import ArgumentParser
from time import monotonic

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication
from urbansim_app.main_window import MainWindow

parser = ArgumentParser(description=__doc__)
parser.add_argument("--run-budget", type=float, default=0,
                    help="Seconds allowed for Start before cooperative Cancel. Default: Step once.")
args = parser.parse_args()
if not 0 <= args.run_budget < float("inf"):
    parser.error("--run-budget must be finite and non-negative")

app = QApplication([])
window = MainWindow()
window.show()
ticks = []
timer = QTimer(interval=50)
timer.timeout.connect(lambda: ticks.append(monotonic()))
timer.start()

def wait(predicate, limit=120, *, abort_on_failure=True, require=True):
    end = monotonic() + limit
    loop = QEventLoop()
    poll = QTimer(interval=25)
    def tick():
        if predicate() or monotonic() >= end or (abort_on_failure and window._simulation_status == "failed"):
            loop.quit()
    poll.timeout.connect(tick)
    poll.start()
    if not predicate():
        loop.exec()
    poll.stop()
    if require:
        assert predicate(), window._simulation_status
    return predicate()


def check_close(snapshot):
    assert snapshot.ledger_reconciled and snapshot.inventory_reconciled
    assert snapshot.failed_events == snapshot.rejected_events == 0
    assert snapshot.population == 10000
    assert len(snapshot.households) == 2500 and len(snapshot.firms) == 500

try:
    workspace = window.map_widget
    wait(lambda: workspace.page_status in {"Passed", "Failed", "Unavailable"})
    assert workspace.page_status == "Passed", workspace.map_error
    rendered = []
    def sample():
        workspace.web_view.page().runJavaScript(
            "Boolean(window.UrbanSimMap?.metrics()?.loaded && window.UrbanSimMap.metrics().bridgeReady)",
            rendered.append)
    sample_timer = QTimer(interval=250)
    sample_timer.timeout.connect(sample)
    sample_timer.start()
    wait(lambda: any(rendered), 60)
    sample_timer.stop()
    print("Native map rendered with WebChannel ready", flush=True)

    panel = window.configuration_panel
    for widget, value in ((panel.population, 10000), (panel.firm_count, 500),
                          (panel.positions, 20), (panel.months, 12)):
        widget.setValue(value)
    start = monotonic()
    panel.initialize_button.click()
    wait(window.step_button.isEnabled)
    print(f"Initialization: {monotonic() - start:.3f}s", flush=True)
    start = monotonic()
    if args.run_budget:
        deadline = start + args.run_budget
        window.play_button.click()
        completed = 0
        previous = start
        while completed < 12:
            received = wait(lambda: len(window._simulation_history) > completed,
                            max(0, deadline - monotonic()), require=False)
            if not received:
                break
            snapshot = window._simulation_history[completed]
            check_close(snapshot)
            completed += 1
            observed = monotonic()
            print(f"Month {completed}/12 reconciled: {observed - previous:.3f}s since prior publication, "
                  f"{observed - start:.3f}s from Start", flush=True)
            previous = observed
        if window._simulation_status == "failed":
            raise RuntimeError(window.simulation_status.toolTip())
        if completed < 12:
            window.reset_button.click()
            wait(lambda: window._simulation_status == "cancelled", 60)
        else:
            wait(lambda: window._simulation_status == "completed")
        assert len(window._simulation_history) == completed
        print(f"Final status={window._simulation_status}, published={completed}/12, "
              f"elapsed from Start={monotonic() - start:.3f}s", flush=True)
    else:
        window.step_button.click()
        wait(lambda: window._simulation_status == "paused" and window.progress.value() == 1, 480)
        elapsed = monotonic() - start
        snapshot = window._simulation_history[0]
        check_close(snapshot)
        print(f"Published one reconciled month in {elapsed:.3f}s, people={snapshot.population}, "
              f"households={len(snapshot.households)}, firms={len(snapshot.firms)}", flush=True)
        window._navigation_buttons["Agents and households"].click()
        person = snapshot.individuals[-1].individual_id
        start = monotonic()
        window.dashboard.entity_filter.setText(str(person))
        assert window.dashboard.people_table.rowCount() == 1
        filtered = monotonic() - start
        window.dashboard.people_table.selectRow(0)
        wait(lambda: "Latest month close" in window.dashboard.person_detail.text(), 15)
        print(f"UUID filter {filtered * 1000:.2f}ms; filter and detail {(monotonic() - start) * 1000:.2f}ms", flush=True)
    print(f"GUI heartbeats={len(ticks)}, max gap={max(b-a for a,b in zip(ticks,ticks[1:])):.3f}s", flush=True)
finally:
    window.close()
    wait(lambda: not window._workers_running(), 60, abort_on_failure=False)
