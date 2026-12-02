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
