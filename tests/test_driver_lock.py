"""One lock for the whole MIDI stack (1.18.7).

From the stack capture of 2 Dec 2026, which named the freeze exactly: one thread inside
MidiTransport.send to the Deluge, another inside WinMMIn.__init__ opening the Syntakt's input port. Windows
serialises opening a port against I/O on any port, so they blocked each other — and because python-rtmidi's
send_message does not release the interpreter's global lock, a stalled send stopped every thread in the app,
which is why nothing could be logged.
"""
from __future__ import annotations

import threading
import time

from sm.usb import driver


def test_the_lock_is_reentrant():
    """MidiTransport.__init__ holds it while WinMMIn opens the input port underneath, so it must be."""
    with driver.PORTS:
        with driver.PORTS:
            pass


def test_opening_a_port_and_sending_cannot_overlap():
    """The exact collision from the capture: a port being opened while another port is being written."""
    order = []
    opening = threading.Event()

    def open_a_port():
        with driver.PORTS:
            opening.set()
            order.append("open started")
            time.sleep(0.25)             # as if the driver were being slow about it
            order.append("open done")

    def send_a_message():
        opening.wait(1.0)
        time.sleep(0.02)                 # make sure the opener really has it
        with driver.PORTS:
            order.append("send")

    t1 = threading.Thread(target=open_a_port)
    t2 = threading.Thread(target=send_a_message)
    t1.start(); t2.start()
    t1.join(3); t2.join(3)
    assert order == ["open started", "open done", "send"], f"the send ran inside the open: {order}"


def test_every_place_that_touches_a_port_takes_it():
    """A single unlocked call site is enough to bring the freeze back, so this reads the source."""
    import inspect

    from sm.patches.midi import hub
    from sm.usb import link

    for fn, what in ((link.MidiTransport.send, "the Deluge/Syntakt send"),
                     (link.MidiTransport.close, "closing a port"),
                     (link.MidiTransport.__init__, "opening a port"),
                     (link.deluge_port_pairs, "listing the ports"),
                     (hub.Device.send, "the Patches send"),
                     (hub.Device.close, "the Patches close"),
                     (hub.Device.__init__, "the Patches open"),
                     (hub.list_ports, "the Patches port list")):
        assert "driver.PORTS" in inspect.getsource(fn), f"{what} is not behind the MIDI lock"


def test_the_input_worker_is_deliberately_not_behind_it():
    """Recycling input buffers must NOT wait on the lock: the driver needs those buffers back to finish an
    open, so putting it behind an open would be the same deadlock the other way round."""
    import inspect

    from sm.usb import winmm_in
    assert "driver.PORTS" not in inspect.getsource(winmm_in.WinMMIn._work)


# ---------------------------------------------------------------- 1.24.1: what the app says when it can't connect
#
# Nigel, 3 December 2026, with a screenshot: *The Deluge didn't answer on USB. The Deluge needs Community
# Firmware 1.3 or later.* His Deluge had been serving files all week, so the message sent him looking at the
# one thing that was certainly fine. The old wording blamed firmware whenever `problems` was empty — and empty
# means the ports were found, opened, and never answered, which is an instrument that is off or asleep far more
# often than it is a firmware version. The log, meanwhile, said nothing at all on failure.
def test_the_failure_message_does_not_lead_with_firmware():
    import inspect

    from sm.usb import link
    src = inspect.getsource(link.connect)
    i = src.index("hint = (")
    tail = src[i:]
    assert "switched off, asleep" in tail, "it should name the likely causes first"
    j = tail.index("Community Firmware")
    k = tail.index("switched off, asleep")
    assert k < j, "firmware must come after the likely causes, not instead of them"
    assert "never read also needs" in tail, "firmware belongs as the never-worked case"


def test_the_failure_path_writes_down_what_it_saw():
    """The port bug of 1.18.1 took six releases to find because a failed connect left no record. It logs the
    pairs it tried and every MIDI port name the PC is showing."""
    import inspect

    from sm.usb import link
    src = inspect.getsource(link.connect)
    assert "all_port_names()" in src
    assert src.count("log.warning") >= 3, "the pairs tried, the inputs seen, and the outputs seen"
    assert "Tried %d pair(s)" in src


def test_listing_the_ports_never_raises():
    """It runs inside the failure path, so it must not turn a bad connection into a crash — including on a
    machine with no MIDI system at all, which is what the build runs on."""
    from sm.usb import link
    ins, outs = link.all_port_names()
    assert isinstance(ins, list) and isinstance(outs, list)


def test_listing_the_ports_goes_through_the_lock():
    """It enumerates, and enumerating is driver work like any other (1.18.7)."""
    import inspect

    from sm.usb import link
    assert "driver.PORTS" in inspect.getsource(link.all_port_names)
