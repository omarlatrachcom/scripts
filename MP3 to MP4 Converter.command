#!/bin/zsh

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
exec python3 "${0:A:h}/mp3_to_mp4_gui_mac.py"
