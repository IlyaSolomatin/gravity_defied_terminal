#!/usr/bin/env python3
"""Gravity Defied — Terminal Edition.

A motorcycle trials game rendered in Unicode Braille pseudographics.
"""

import curses
import locale
import atexit
from game import Game
from input_handler import InputHandler


def main(stdscr):
    locale.setlocale(locale.LC_ALL, '')

    input_handler = InputHandler()
    input_handler.enable()
    atexit.register(input_handler.disable)  # safety net for abnormal exit

    try:
        game = Game(stdscr, input_handler)
        game.run()
    finally:
        input_handler.disable()
        atexit.unregister(input_handler.disable)


if __name__ == '__main__':
    curses.wrapper(main)
