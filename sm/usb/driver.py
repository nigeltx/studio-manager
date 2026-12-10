"""One lock for the whole Windows MIDI stack (1.18.7).

Nigel's app froze solid, repeatedly, and the stack capture of 2 Dec 2026 named the cause exactly: one thread
was sending to the Deluge (link.MidiTransport.send) while another was opening a second instrument's input
port (winmm_in.WinMMIn.__init__). Windows serialises opening a MIDI port against I/O on
any port — the whole stack sits behind one driver — so the two blocked each other.

Two devices, one driver. The app's own device handover (MainWindow.take_device / give_device) stops two
sections using the SAME device, and that is not enough: the Deluge, the Take 5 and the Sub 37 are different
devices on one Windows MIDI stack and
were allowed to be opened and written at the same moment.

It froze the WINDOW too, not just those threads, because python-rtmidi's send_message does not release the
interpreter's global lock — a send is not expected to block — so a stalled send stops every Python thread in
the app, the log included. That is why six builds produced an empty log and only faulthandler could speak.

So: opening a port, closing a port and sending a message all take this lock, and only one of them happens at
a time. A send is a few bytes and an open is rare, so in normal use it is an uncontended mutex and costs
nothing. The input worker's buffer recycling (winmm_in._work) deliberately does NOT take it: the driver needs
those buffers back in order to finish an open, so making it wait behind an open would be the same deadlock
turned around.
"""
from __future__ import annotations

import threading

# Re-entrant, because MidiTransport.__init__ holds it while WinMMIn opens the input port underneath.
PORTS = threading.RLock()
