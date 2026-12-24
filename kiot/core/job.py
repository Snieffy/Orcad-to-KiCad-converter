# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/core/job.py -- How a conversion is stopped from a question it asks

A conversion asks the window (from its own thread) when a drawing doesn't fit its frame and when
libraries hold different symbols of one name. An answer can end the run: these are raised from
the question and caught by the window.
"""


class Cancelled(Exception):
    """The user cancelled the conversion; nothing more is written."""


class UseOvl(Exception):
    """The user chose an ORCADSDT.OVL from the pop-up: the conversion is to start again with
    it. args[0]: its path."""
